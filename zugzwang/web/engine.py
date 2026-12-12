"""WEB-0 B3 (WEB.md W5), WEB-0b X3: the part of `chess.engine.SimpleEngine` the core uses, over Stockfish 18 lite in the same worker.

The worker's JavaScript drives the engine synchronously (`desktop/web/engine/liteDrive.js`): `run(command)` returns every line
the engine printed while the command ran, a whole search included. This adapter speaks UCI to it exactly as python-chess 1.11.2's
`UciProtocol` would over a pipe (the same `setoption`, `ucinewgame`, `position` and `go` lines, in the same order, and the
info lines parsed by python-chess's own parser), so the core's searches are the desktop's searches with another engine.

`run` is any callable taking one command and returning its lines (a JavaScript function through Pyodide, or a Python stub in
tests)."""
from __future__ import annotations

from typing import Callable, Iterable

import chess
import chess.engine
from chess.engine import INFO_ALL, Info, InfoDict, Limit, Option, PlayResult

#: Stored as the run's `engine_name` (WEB.md W1; never standard: `db.model.LITE_ENGINE_PREFIX`)
ENGINE_NAME = "Stockfish lite"
#: WEB-0b X3: a run of the website's full engine (Stockfish.js's full Stockfish 18, any layout). Never standard either
#: (`db.model.WEB_FULL_ENGINE_NAME`): whether it may count as the app's run is WEB-1's decision.
from zugzwang.core.db.model import WEB_FULL_ENGINE_NAME as FULL_ENGINE_NAME  # noqa: E402  ("Stockfish web")
#: WEB-0b X3: the engines the web can run, by the switch's name: the build's files (desktop/web/public/engine/) and the name
#: its runs are stored with.
BUILDS = {
    "lite": {"files": "stockfish-18-lite-single", "engine_name": ENGINE_NAME},
    "full": {"files": "stockfish-18-single", "engine_name": FULL_ENGINE_NAME},
    "full-mt": {"files": "stockfish-18", "engine_name": FULL_ENGINE_NAME},
}


#: WEB-1 B4 (WEB.md Y5): the full single-threaded build's .wasm, as WEB-0b measured it (review/scratch/web0b/engine.md; equal to
#: the desktop's labels on every ply at the app's options). Only this file's runs may be stored as the app's own.
FULL_SHA256 = "f611ac05ddb248fe975a4f180ac9fec7f7fb650f8f17f5fe4230fcc0fe6419c7"


def app_engine_name() -> str:
    """WEB-1 B4 (D2): the name a web run with the app's engine and options is stored with: the desktop's own, so it is
    standard exactly as a desktop run is (`db.model.standard_run_sql`: depth 14)."""
    return "Stockfish"


def engine_name(kind: str) -> str:
    """The `engine_name` a web run of the engine *kind* ("lite", "full", "full-mt") is stored with."""
    return BUILDS[kind]["engine_name"]


def position_command(board: chess.Board) -> str:
    """The `position` line python-chess 1.11.2's UciProtocol sends for *board* (its root and move stack)."""
    builder = ["position"]
    safe_history = all(board.move_stack)
    root = board.root() if safe_history else board
    fen = root.fen(shredder=board.chess960, en_passant="fen")
    if fen == chess.STARTING_FEN:
        builder.append("startpos")
    else:
        builder += ["fen", fen]
    if safe_history and board.move_stack:
        builder.append("moves")
        builder.extend(m.uci() for m in board.move_stack)
    return " ".join(builder)


def parse_search(lines: list[str], board: chess.Board, info: Info = INFO_ALL):
    """A finished search's lines → (infos by MultiPV index, the info stream, the best move), as UciProtocol parses them."""
    infos: list[InfoDict] = []
    stream: list[InfoDict] = []
    best: PlayResult | None = None
    for line in lines:
        tok, _, rest = line.partition(" ")
        if tok == "info":
            d = chess.engine._parse_uci_info(rest, board, info)
            stream.append(d)
            k = d.get("multipv", 1)
            while len(infos) < k:
                infos.append({})
            infos[k - 1].update(d)
        elif tok == "bestmove":
            best = chess.engine._parse_uci_bestmove(board, rest)
    if best is None:
        raise chess.engine.EngineError("the web engine ended a search without bestmove")
    return infos or [{}], stream, best


def _parsed_or_error(lines: list[str], board: chess.Board, info: Info):
    """WEB-1 B1: a finished search's parse, or the exception parsing it raised (kept, so a retried call fails as the first did)."""
    try:
        return parse_search(lines, board, info)
    except Exception as exc:          # noqa: BLE001 — handed back to the caller, which raises it
        return exc


def _lines(out) -> list[str]:
    if out is None:
        return []
    if isinstance(out, str):
        return out.splitlines()
    try:
        out = out.to_py()           # a JavaScript array through Pyodide
    except AttributeError:
        pass
    return [str(x) for x in out]


class LiteEngine:
    """`SimpleEngine`'s surface for the core: `analyse`, `analysis` (a finished stream), `play`, `configure`, `ping`, `quit`,
    `id`, `options`, `config`."""

    def __init__(self, run: Callable[[str], object], bridge=None) -> None:
        self._run = run
        # WEB-1 B1 (WEB.md Y2): *bridge* is the engine worker's (`start(json)`, `poll(ms)`, `abort()`: core.worker.js).
        # With it, and while `pending_ok` is set (a review job's step), a search's `go` is started on the engine worker and
        # `analysis.SearchPending` raised; the same call again returns it once it has finished (kept in `_done` until
        # `settled()`). Every other command, and every search outside a job's step, runs synchronously as before.
        self._bridge = bridge
        self.pending_ok = False
        self.poll_ms = 20
        self._inflight: tuple | None = None        # (key, board) of the search running on the engine worker
        self._done: dict[tuple, tuple] = {}        # key → parsed search, until settled()
        self.id: dict[str, str] = {}
        self.options: dict[str, Option] = {}
        self.config: dict[str, object] = {}
        self.first_game = True
        self.game: object = None
        self.board = chess.Board()
        self.returncode = None
        self.commands: list[str] = []          # every line sent, for tests and the timing page
        for line in self._send("uci"):
            tok = line.split(" ", 2)
            if tok[0] == "id" and len(tok) == 3:
                self.id[tok[1]] = tok[2]
            elif tok[0] == "option":
                opt = chess.engine._parse_uci_option(line[len("option "):]) if hasattr(chess.engine, "_parse_uci_option") \
                    else self._parse_option(line)
                self.options[opt.name] = opt
        self._send("isready")

    @staticmethod
    def _parse_option(line: str) -> Option:
        # python-chess's own parsing of an option line (UciProtocol._option), used when the helper is not public
        parts = line.split()
        name_i, type_i = parts.index("name"), parts.index("type")
        name = " ".join(parts[name_i + 1:type_i])
        rest = parts[type_i + 1:]
        typ = rest[0]
        default = mn = mx = None
        var: list[str] = []
        i = 1
        while i < len(rest):
            if rest[i] == "default":
                j = i + 1
                vals = []
                while j < len(rest) and rest[j] not in ("min", "max", "var"):
                    vals.append(rest[j])
                    j += 1
                default = " ".join(vals)
                i = j
            elif rest[i] in ("min", "max"):
                if rest[i] == "min":
                    mn = int(rest[i + 1])
                else:
                    mx = int(rest[i + 1])
                i += 2
            elif rest[i] == "var":
                var.append(rest[i + 1])
                i += 2
            else:
                i += 1
        if typ == "check":
            dv: object = default == "true"
        elif typ == "spin" and default is not None:
            dv = int(default)
        else:
            dv = default
        return Option(name, typ, dv, mn, mx, var)

    # ── protocol ──────────────────────────────────────────────────────────────────────────────────────────────────────

    def _send(self, line: str) -> list[str]:
        if self._inflight is not None:
            self._finish_inflight()
        self.commands.append(line)
        return _lines(self._run(line))

    # ── WEB-1 B1: searches started on the engine worker ────────────────────────────────────────────────────────────────

    def _poll(self, ms: int):
        """The running search's lines, or None while it runs (waiting at most *ms*). A failed search's error is raised (the
        exchange is over: `_inflight` cleared by the caller)."""
        out = self._bridge.poll(int(ms))
        if out is None or (isinstance(out, str) and out == "") or str(out) == "":
            return None
        import json
        got = json.loads(str(out))
        return [str(x) for x in got[0][0]]

    def _finish_inflight(self) -> None:
        """A synchronous command while a search runs: the search is waited for and kept, so its job finds it."""
        key, board = self._inflight
        try:
            while True:
                lines = self._poll(1000)
                if lines is not None:
                    break
        except Exception as exc:          # noqa: BLE001 — the search failed on the engine worker: kept as its answer
            self._inflight = None
            self._done[key] = exc
            return
        self._inflight = None
        self._done[key] = _parsed_or_error(lines, board, INFO_ALL)

    def settled(self) -> None:
        """The call that asked for the kept searches has returned (analysis._settled): they are forgotten."""
        self._done.clear()

    def abort_pending(self) -> None:
        """A review dropped (cancelled or replaced): the running search's answer is never read (the engine worker finishes it
        before the next command) and the kept ones are forgotten."""
        if self._inflight is not None and self._bridge is not None:
            self._bridge.abort()
        self._inflight = None
        self._done.clear()

    def _setoption(self, name: str, value) -> None:
        try:
            value = self.options[name].parse(value)
        except KeyError:
            raise chess.engine.EngineError(f"engine does not support option {name}")
        if value is None or value != self.config.get(name):
            builder = ["setoption name", name]
            if value is False:
                builder.append("value false")
            elif value is True:
                builder.append("value true")
            elif value is not None:
                builder.append("value")
                builder.append(str(value))
            self._send(" ".join(builder))
            self.config[name] = value

    def configure(self, options: dict) -> None:
        for name, value in options.items():
            if name.lower() in ("uci_chess960", "uci_variant", "multipv", "ponder"):
                raise chess.engine.EngineError(f"cannot set {name} which is automatically managed")
            self._setoption(name, value)

    def _position(self, board: chess.Board) -> None:
        if "UCI_Chess960" in self.options:
            self._setoption("UCI_Chess960", board.chess960)
        self._send(position_command(board))
        self.board = board.copy(stack=False)

    @staticmethod
    def _go(limit: Limit | None, root_moves: Iterable[chess.Move] | None) -> str:
        b = ["go"]
        if limit is None:
            raise chess.engine.EngineError("an infinite search cannot run synchronously; give a limit")
        if limit.depth is not None:
            b += ["depth", str(max(1, int(limit.depth)))]
        if limit.nodes is not None:
            b += ["nodes", str(max(1, int(limit.nodes)))]
        if limit.mate is not None:
            b += ["mate", str(max(1, int(limit.mate)))]
        if limit.time is not None:
            b += ["movetime", str(max(1, round(limit.time * 1000)))]
        if root_moves is not None:
            b.append("searchmoves")
            moves = [m.uci() for m in root_moves]
            b.extend(moves or ["0000"])
        return " ".join(b)

    def _search(self, board, limit, *, multipv, game, info, root_moves, options):
        go = self._go(limit, root_moves)
        key = (position_command(board), go, multipv, tuple(sorted((options or {}).items())))
        if key in self._done or (self._inflight is not None and self._inflight[0] == key):
            if key not in self._done:
                try:
                    lines = self._poll(self.poll_ms if self.pending_ok else 10 ** 9)
                except Exception as exc:  # noqa: BLE001 — the search failed on the engine worker: it fails here as it would have
                    self._inflight = None
                    self._done[key] = exc
                    lines = None
                if key not in self._done:
                    if lines is None:
                        from zugzwang.core.analysis import SearchPending
                        raise SearchPending()
                    self._inflight = None
                    self._done[key] = _parsed_or_error(lines, board.copy(stack=False), info)
            # the call again, as the first time: its game is now the engine's game (a new object each retry, as each call
            # was), so the next search sends ucinewgame exactly when it would have
            self.first_game = False
            self.game = game
            self.board = board.copy(stack=False)
            got = self._done[key]
            if isinstance(got, BaseException):
                raise got               # a failed search fails the same way each time it is asked for, and is sent once
            return got
        if "Ponder" in self.options:
            self._setoption("Ponder", False)
        if "MultiPV" in self.options or (multipv and multipv > 1):
            self._setoption("MultiPV", 1 if multipv is None else multipv)
        self.configure(dict(options or {}))
        if self.first_game or self.game != game:
            self.first_game = False
            self.game = game
            self._send("ucinewgame")
            self._send("isready")
        self._position(board)
        if self._bridge is not None and self.pending_ok:
            from zugzwang.core.analysis import SearchPending
            import json
            self.commands.append(go)
            self._bridge.start(json.dumps([[go]]))
            self._inflight = (key, self.board.copy(stack=False))
            raise SearchPending()
        return parse_search(self._send(go), self.board, info)

    # ── SimpleEngine's surface ─────────────────────────────────────────────────────────────────────────────────────────

    def analyse(self, board: chess.Board, limit: Limit, *, multipv: int | None = None, game: object = None,
                info: Info = INFO_ALL, root_moves: Iterable[chess.Move] | None = None, options: dict | None = None):
        infos, _, _ = self._search(board, limit, multipv=multipv, game=game, info=info, root_moves=root_moves,
                                   options=options)
        return infos[0] if multipv is None else infos[:multipv]

    def analysis(self, board: chess.Board, limit: Limit | None = None, *, multipv: int | None = None, game: object = None,
                 info: Info = INFO_ALL, root_moves: Iterable[chess.Move] | None = None, options: dict | None = None):
        infos, stream, best = self._search(board, limit, multipv=multipv, game=game, info=info, root_moves=root_moves,
                                           options=options)
        return FinishedAnalysis(infos, stream, best)

    def play(self, board: chess.Board, limit: Limit, *, game: object = None, info: Info = chess.engine.INFO_NONE,
             root_moves: Iterable[chess.Move] | None = None, options: dict | None = None, **_ignored) -> PlayResult:
        infos, _, best = self._search(board, limit, multipv=None, game=game, info=info, root_moves=root_moves,
                                      options=options)
        best.info = infos[0]
        return best

    def ping(self) -> None:
        self._send("isready")

    def quit(self) -> None:
        self.returncode = 0

    def close(self) -> None:
        self.quit()

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.quit()


class FinishedAnalysis:
    """`chess.engine.SimpleAnalysisResult`'s surface over a search that has already ended (the web runs it synchronously)."""

    def __init__(self, infos: list[InfoDict], stream: list[InfoDict], best: PlayResult) -> None:
        self.multipv = infos
        self._stream = stream
        self._best = best

    @property
    def info(self) -> InfoDict:
        return self.multipv[0]

    def wait(self) -> chess.engine.BestMove:
        return chess.engine.BestMove(self._best.move, self._best.ponder)

    def stop(self) -> None:
        pass

    def would_block(self) -> bool:
        return False

    def empty(self) -> bool:
        return True

    def get(self) -> InfoDict:
        raise chess.engine.AnalysisComplete()

    def next(self) -> InfoDict | None:
        return None

    def __iter__(self):
        return iter(list(self._stream))

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass

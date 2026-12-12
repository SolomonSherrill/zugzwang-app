"""WEB-0b X5 (b): a review's plies shared between several single-threaded engines, each in its own worker.

The core reviews a game on one engine, one search after another (`analysis.analyze_game_plies`), its hash carried through the
game from one `ucinewgame`. To spread that over N engines without changing the core:

1. `plan` lists the main loop's searches exactly as `analyze_game_plies` will ask them: per ply the position before the move
   (the depth, MultiPV 3) and after it (depth − 4, at least 10, MultiPV 1), then the final position (the depth, MultiPV 3)
   when it has a legal move;
2. `split` cuts that list into N contiguous ranges of plies; engine k searches its range in game order, from `ucinewgame`
   (`chunk_commands`: the very lines `LiteEngine` would send);
3. `analyze_game_plies` then runs unchanged on a `TableEngine`, which answers each of those searches from the table and sends
   any other (the deep checks at `BRILLIANT_VERIFY_DEPTH`, M1's proof) to engine 1, live.

So the labels are the core's own; what differs from one engine is only that each range after the first starts with an empty
hash where one engine would have carried the game's (measured: review/scratch/web0b/). Running the ranges is the caller's:
`run_chunks(list of command lists) -> list of (list of line lists)`, in parallel: the browser's engine workers
(desktop/web/engine/engineHost.js), or engine processes in threads (tools/web0b/labels_run.py)."""
from __future__ import annotations

import io
import sys
from collections import defaultdict, deque
from typing import Callable, Iterator

import chess
import chess.engine
import chess.pgn

from zugzwang import config as C
from zugzwang.web.engine import parse_search, position_command


class Job:
    __slots__ = ("board", "depth", "multipv", "ply")

    def __init__(self, board: chess.Board, depth: int, multipv: int, ply: int) -> None:
        self.board, self.depth, self.multipv, self.ply = board, depth, multipv, ply

    def key(self) -> tuple:
        return (position_command(self.board), self.depth, self.multipv)


def plan(pgn: str, depth: int) -> list[Job]:
    """The main loop's searches, in `analyze_game_plies`'s order (an unreadable game or an illegal start: none, so no engine
    searches it and the core reports it, as with one engine)."""
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        return []
    board = game.board()
    from zugzwang.core.positions import IllegalPosition, require_legal
    try:
        require_legal(board, "the game's starting position")
    except IllegalPosition:
        return []                     # nothing searched: the core refuses the game itself, with its own message
    jobs: list[Job] = []
    for ply, move in enumerate(game.mainline_moves()):
        jobs.append(Job(board.copy(), depth, C.ANALYSIS_MULTIPV, ply))
        board.push(move)
        jobs.append(Job(board.copy(), max(depth - 4, 10), 1, ply))
    if jobs and any(board.legal_moves):
        jobs.append(Job(board.copy(), depth, C.ANALYSIS_MULTIPV, len(jobs) // 2))
    return jobs


def split(jobs: list[Job], n: int) -> list[list[Job]]:
    """N contiguous ranges of plies, as even as the plies allow (a ply's two searches stay together)."""
    plies = (jobs[-1].ply + 1) if jobs else 0
    n = max(1, min(n, plies or 1))
    bounds = [round(i * plies / n) for i in range(n + 1)]
    out: list[list[Job]] = [[] for _ in range(n)]
    k = 0
    for j in jobs:
        while k < n - 1 and j.ply >= bounds[k + 1]:
            k += 1
        out[k].append(j)
    return [c for c in out if c]


def chunk_commands(chunk: list[Job], options: dict | None = None) -> list[str]:
    """One engine's range: its options when given (the engines start at Stockfish's defaults, which are the app's: Threads 1,
    Hash 16), a new game, then each search as `LiteEngine` sends it (MultiPV set when it changes)."""
    cmds = [f"setoption name {k} value {v}" for k, v in (options or {}).items()]
    cmds += ["ucinewgame", "isready"]
    mpv = None
    for j in chunk:
        if j.multipv != mpv:
            cmds.append(f"setoption name MultiPV value {j.multipv}")
            mpv = j.multipv
        cmds.append(position_command(j.board))
        cmds.append(f"go depth {j.depth}")
    return cmds


class TableEngine:
    """`LiteEngine`'s surface over a table of finished searches; anything else goes to *live* (engine 1)."""

    def __init__(self, live, table: dict[tuple, deque]) -> None:
        self._live = live
        self._table = table
        self.hits = 0
        self.live_searches = 0

    def analyse(self, board, limit, *, multipv=None, game=None, info=chess.engine.INFO_ALL, root_moves=None, options=None):
        if root_moves is None and not options and limit.depth is not None and limit.nodes is None and limit.time is None \
                and limit.mate is None:
            q = self._table.get((position_command(board), int(limit.depth), multipv or 1))
            if q:
                self.hits += 1
                infos = q.popleft()
                return infos[0] if multipv is None else infos[:multipv]
        self.live_searches += 1
        return self._live.analyse(board, limit, multipv=multipv, game=game, info=info, root_moves=root_moves,
                                  options=options)

    def __getattr__(self, name):
        return getattr(self._live, name)


def table_from(chunks: list[list[Job]], outputs: list[list[list[str]]]) -> dict[tuple, deque]:
    """Each chunk's command outputs (one list of lines per command) → the table, keyed as `TableEngine` asks."""
    table: dict[tuple, deque] = defaultdict(deque)
    for chunk, outs in zip(chunks, outputs):
        go_outs = [o for o in outs if any(line.startswith("bestmove") for line in o)]
        if len(go_outs) != len(chunk):
            raise chess.engine.EngineError(f"an engine answered {len(go_outs)} of {len(chunk)} searches")
        for j, lines in zip(chunk, go_outs):
            infos, _, _ = parse_search(lines, j.board)
            table[j.key()].append(infos)
    return table


class SharedReview:
    """One game reviewed with its plies shared between *n* engines, in steps (the web's runner calls `step`).

    The ranges are started at once (`start(command lists)`, the caller's, returns at once) and run on their engines while
    `poll(ms)` waits at most *ms* for them ("" or None: not yet; else every range's outputs, as JSON or a list), so the worker answers requests between steps; once all are done the core's
    own generator runs over the table, one ply event per step."""

    def __init__(self, live, pgn: str, depth: int, n: int, *, start: Callable[[list[list[str]]], None],
                 poll: Callable[[int], object], openings=None, ratings=None, poll_ms: int = 100,
                 options: dict | None = None) -> None:
        from zugzwang.core.analysis import analyze_game_plies
        self._live = live
        self._chunks = split(plan(pgn, depth), n)
        self._start, self._poll, self._poll_ms = start, poll, poll_ms
        self._make = lambda eng: analyze_game_plies(eng, pgn, depth, openings=openings, ratings=ratings)
        self._gen: Iterator[tuple] | None = None
        self.engine: TableEngine | None = None
        self.started = False
        self.engines = len(self._chunks)
        self._options = options

    def __iter__(self):
        return self

    def __next__(self) -> tuple:
        if self._gen is None:
            if not self._chunks:
                self._gen = self._make(self._live)
                return next(self._gen)
            if not self.started:
                self._start([chunk_commands(c, self._options) for c in self._chunks])
                self.started = True
                return ("searching", 0, len(self._chunks))
            try:
                res = self._poll(self._poll_ms)
                if res is None or (isinstance(res, str) and not res):      # not finished yet ("" from the worker's bridge)
                    return ("searching", 0, len(self._chunks))
                import json
                raw = json.loads(res) if isinstance(res, str) else _py(res)
                if isinstance(raw, dict) and raw.get("error"):
                    raise chess.engine.EngineError(raw["error"])
                outputs = [list(map(list, o)) for o in raw]
                self.engine = TableEngine(self._live, table_from(self._chunks, outputs))
                self._gen = self._make(self.engine)
            finally:
                if self._gen is not None or sys.exc_info()[0] is not None:
                    # engine 1 searched a range (finished, or failed partway): its options as the range left them are not
                    # known, so its next live search starts a new game and sends MultiPV again
                    _forget(self._live)
        return next(self._gen)


def _forget(live) -> None:
    """Engine 1 ran a range outside its adapter: its adapter sends `ucinewgame` and MultiPV again at its next search."""
    inner = getattr(live, "_e", live)                    # web_entry's step meter wraps the adapter
    inner.game = None
    inner.first_game = True
    inner.config.pop("MultiPV", None)


def _py(x):
    try:
        return x.to_py()
    except AttributeError:
        return x


def review_shared(live, pgn: str, depth: int, run_chunks: Callable[[list[list[str]]], list[list[list[str]]]],
                  n: int, *, openings=None, ratings=None) -> Iterator[tuple]:
    """The whole review at once (Node and tests): the ranges run by *run_chunks*, then the core's generator over the table."""
    from zugzwang.core.analysis import analyze_game_plies
    chunks = split(plan(pgn, depth), n)
    if not chunks:
        yield from analyze_game_plies(live, pgn, depth, openings=openings, ratings=ratings)
        return
    outputs = run_chunks([chunk_commands(c) for c in chunks])
    eng = TableEngine(live, table_from(chunks, outputs))
    _forget(live)
    yield from analyze_game_plies(eng, pgn, depth, openings=openings, ratings=ratings)

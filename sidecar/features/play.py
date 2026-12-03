"""Play against Stockfish: the game engine's thread, the session's moves, draws, resignations and the clock's flag.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import queue
import threading
import time

import chess.pgn

import zugzwang.config as C
from zugzwang.config import DRAW_FAVOUR_CP, DRAW_FROM_MOVE, ENGINE_MOVE_TIME_MS, SKILL_DEFAULT, skill_to_elo
from zugzwang.core.engine_locator import popen_engine
from zugzwang.core.engine_supervisor import bury, ENGINE_GONE
from zugzwang.core.game import GameEnd, GameSession

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


def draw_decision(fullmove: int, last_eval: tuple[str, int | None, int | None] | None,
                  opponent: str = "Stockfish") -> str | None:
    """None to accept a draw offer, else the exact message to show (COACH.md ruling 8). *last_eval* is the
    engine's evaluation from its last move's search, from its own side; with none, the offer is declined. The
    engine favours the position when it sees a mate for itself or more than DRAW_FAVOUR_CP centipawns."""
    if fullmove < DRAW_FROM_MOVE:
        return "Draw offers open after move 30."
    declined = f"{opponent} declined the draw."
    if last_eval is None:
        return declined
    _fen, cp, mate = last_eval
    if mate is not None:
        return declined if mate > 0 else None
    if cp is None or cp > DRAW_FAVOUR_CP:
        return declined
    return None


class EngineWorker:
    """StockfishWorker's contract on a plain thread: one engine, one job queue,
    a generation counter instead of the _skip flag."""

    def __init__(self) -> None:
        self._jobs: queue.Queue = queue.Queue()
        self._engine: chess.engine.SimpleEngine | None = None
        self._path: str | None = None
        self._configured_skill: int | None = None
        # The engine's own evaluation from its last move's search, from its side: (fen searched, cp, mate).
        # A draw offer reads it (COACH.md ruling 8); nothing shows it.
        self.last_eval: tuple[str, int | None, int | None] | None = None
        self._generation = 0
        self._gen_lock = threading.Lock()
        self.ready = threading.Event()
        self.error: str | None = None
        threading.Thread(target=self._run, name="engine", daemon=True).start()

    def start(self, path: str) -> None:
        """Queue an engine (re)start. Clears the previous outcome first: on a
        second attempt — the user locating a binary after a failed boot — a
        stale `ready`/`error` would be read as the new result."""
        self.ready.clear()
        self.error = None
        self._jobs.put(("init", path))

    def request_move(self, fen: str, skill: int, on_move) -> None:
        with self._gen_lock:
            self._generation += 1
            gen = self._generation
        self._jobs.put(("move", (fen, skill, gen, on_move)))

    def request_custom(self, fn, on_result) -> None:
        """COACH-3: run *fn(engine)* on this thread (Spar's coach, Play's Humanlike: Maia, then the engine's checks)
        and pass what it returns to *on_result*, unless a newer request or a cancel came first. *fn* may configure the
        engine; the next Play move re-applies its own level."""
        with self._gen_lock:
            self._generation += 1
            gen = self._generation
        self._jobs.put(("custom", (fn, gen, on_result)))

    def cancel(self) -> None:
        """Discard any in-flight or queued search result."""
        with self._gen_lock:
            self._generation += 1

    def shutdown(self) -> None:
        self.cancel()
        self._jobs.put(("quit", None))

    # ── worker thread ─────────────────────────────────────────────────────────

    def _run(self) -> None:
        while True:
            kind, payload = self._jobs.get()
            if kind == "quit":
                self._quit_engine()
                return
            if kind == "init":
                self._init_engine(payload)
            elif kind == "move":
                self._search(*payload)
            elif kind == "custom":
                self._custom(*payload)

    def _init_engine(self, path: str) -> None:
        self._quit_engine()          # a re-init would otherwise orphan the old process
        self._configured_skill = None
        self._path = path
        try:
            self._engine = popen_engine(path)
            logger.info("Stockfish ready: %s", path)
        except Exception as exc:
            logger.error("Stockfish init failed: %s", exc)
            self.error = str(exc)
        self.ready.set()

    def _configure(self, skill: int) -> None:
        if self._engine is None or skill == self._configured_skill:
            return
        # `Skill Level` is deliberately not sent: the engine ignores it whenever
        # UCI_LimitStrength is on, and at the top level we want full strength.
        elo = skill_to_elo(skill)
        opts: dict = (
            {"UCI_LimitStrength": True, "UCI_Elo": elo}
            if elo is not None
            else {"UCI_LimitStrength": False}
        )
        try:
            self._engine.configure(opts)
            self._configured_skill = skill
        except Exception as exc:
            logger.warning("configure error: %s", exc)

    def _search(self, fen: str, skill: int, gen: int, on_move) -> None:
        """Play one move. If the engine dies — before this, a silent `return` that left
        the Play screen waiting forever (VAL-DEATH) — restart it, re-apply the skill
        level and retry once; failing that, say so with `engine_error`."""
        board = chess.Board(fen)
        limit = chess.engine.Limit(time=ENGINE_MOVE_TIME_MS / 1000)
        for attempt in (1, 2):
            if self._engine is None:
                self._fail(gen, self.error or "The engine is not running.")
                return
            self._configure(skill)
            try:
                result = self._engine.play(board, limit, info=chess.engine.INFO_SCORE)
                break
            except ENGINE_GONE as exc:
                code = bury(self._engine)
                self._engine = None
                logger.error("live engine died (exit code %s) on %s: %s", code, fen, exc)
                if attempt == 2 or not self._restart():
                    self._fail(gen, "The engine stopped unexpectedly and could not be "
                                    "restarted, so it has not moved. Start a new game to "
                                    "try again.")
                    return
            except Exception as exc:
                logger.error("play error: %s", exc)
                common._emit("engine_error", {"message": str(exc)})
                return
        score = result.info.get("score") if result.info else None
        if score is not None:
            pov = score.pov(board.turn)
            self.last_eval = (fen, pov.score(), pov.mate())
        with self._gen_lock:
            stale = gen != self._generation
        if not stale and result.move is not None:
            on_move(result.move)

    def _custom(self, fn, gen: int, on_result) -> None:
        for attempt in (1, 2):
            if self._engine is None:
                self._fail(gen, self.error or "The engine is not running.")
                return
            self._configured_skill = None
            try:
                result = fn(self._engine)
                break
            except ENGINE_GONE as exc:
                code = bury(self._engine)
                self._engine = None
                logger.error("live engine died (exit code %s) in the coach's move: %s", code, exc)
                if attempt == 2 or not self._restart():
                    self._fail(gen, "The engine stopped unexpectedly and could not be restarted, so it has not "
                                    "moved. Start a new game to try again.")
                    return
            except Exception as exc:
                logger.exception("the coach's move failed")
                common._emit("engine_error", {"message": str(exc)})
                return
        with self._gen_lock:
            stale = gen != self._generation
        if not stale:
            on_result(result)

    def _restart(self) -> bool:
        """Reopen the engine on the path it was started with; the skill level is
        re-applied by the next `_configure`."""
        self._configured_skill = None
        if self._path is None:
            return False
        try:
            self._engine = popen_engine(self._path)
            logger.info("live engine restarted: %s", self._path)
            return True
        except Exception as exc:
            logger.error("live engine restart failed: %s", exc)
            self.error = str(exc)
            return False

    def _fail(self, gen: int, message: str) -> None:
        with self._gen_lock:
            stale = gen != self._generation
        if not stale:
            common._emit("engine_error", {"message": message})

    def _quit_engine(self) -> None:
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None


class PlayMixin:
    """Play against Stockfish: Server's methods for it, mixed into sidecar/main.py's Server."""

    def rpc_new_game(self, color: str = "white", skill: int = SKILL_DEFAULT,
                     fen: str | None = None, time_control: str | None = None) -> dict:
        """*time_control*: the clock the app runs, as a PGN TimeControl ("600+0"); written
        into the saved game's headers so it files under its speed. The clocks run in the
        frontend (it flags, see rpc_flag); the clock after each move is saved as [%clk]
        (UI-BUILD-3 F): the user's as the frontend sends it with the move (rpc_user_move), the
        engine's measured here (_apply_engine_move)."""
        self._engine.cancel()
        self._spar = None
        player_color = chess.WHITE if color == "white" else chess.BLACK
        self._skill = skill
        self._session = GameSession(
            player_color, skill, openings=self._openings, starting_fen=fen,
            time_control=time_control,
        )
        self._session.set_opening_listener(
            lambda eco, name: common._emit("opening", {"eco": eco, "name": name})
        )
        engine_to_move = not self._session.is_player_turn()
        if engine_to_move:
            self._request_engine_move()
        return {"fen": self._session.board.fen(), "engineToMove": engine_to_move}

    def rpc_user_move(self, uci: str, clock_ms: float | None = None) -> dict:
        """*clock_ms*: the user's clock after this move, increment included, as the frontend
        shows it (UI-BUILD-3 F). Optional: an older frontend sends none, and the game then
        saves no clocks (GameSession.has_clocks)."""
        session = self._require_session()
        move = chess.Move.from_uci(uci)
        if move not in session.board.legal_moves:
            return {"ok": False, "fen": session.board.fen()}
        san = session.board.san(move)
        clock = (clock_ms / 1000.0 if isinstance(clock_ms, (int, float))
                 and not isinstance(clock_ms, bool) else None)
        end = session.push(move, clock)
        sp = self._spar
        if sp is not None and sp.pending is not None and sp.pending.reply is None:
            sp.pending.reply = uci            # the moment's reply: judged when the coach's next search comes back
        if sp is not None and sp.pending_blunder is not None and sp.pending_blunder.reply is None:
            sp.pending_blunder.reply = uci    # FIX-1 C1: did he take the coach's own blunder? judged the same way
        if end is None:
            self._request_engine_move()
        return {"ok": True, "san": san, "fen": session.board.fen(),
                "end": self._finish(end)}

    def rpc_resign(self) -> dict:
        session = self._require_session()
        self._engine.cancel()
        return {"end": self._finish(session.resign())}

    def rpc_draw(self) -> dict:
        """The user offers a draw (COACH.md ruling 8, DESIGN.md "Owner rulings, 2026-11-23"): accepted only
        from move 30 on and only when the engine's own evaluation does not favour it; otherwise the game goes
        on and the answer carries the message to show, which never states or implies an evaluation."""
        session = self._require_session()
        last = getattr(self._engine, "last_eval", None)
        if last is not None:              # only an evaluation of this game's own positions counts
            b = session.board.root()
            seen = {b.fen()}
            for mv in session.board.move_stack:
                b.push(mv)
                seen.add(b.fen())
            if last[0] not in seen:
                last = None
        from zugzwang.core import spar_game as SG
        verdict = draw_decision(session.board.fullmove_number, last,
                                SG.DRAW_NAMES[self._spar.opponent] if self._spar is not None else "Stockfish")
        if verdict is not None:
            return {"end": None, "declined": verdict}
        self._engine.cancel()
        return {"end": self._finish(session.draw_agreed())}

    def rpc_flag(self, loser: str) -> dict:
        """A clock hit zero. The frontend owns clock timing (as the Qt UI did);
        the sidecar finalizes and saves the result."""
        session = self._require_session()
        self._engine.cancel()
        result = "0-1" if loser == "white" else "1-0"
        end = session._finalize("timeout", result)
        return {"end": self._finish(end)}

    def rpc_abandon(self) -> dict:
        session = self._require_session()
        self._engine.cancel()
        return {"end": self._finish(session.abandon())}

    def rpc_get_state(self) -> dict:
        session = self._session
        if session is None:
            return {"active": False}
        return {
            "active": not session.over,
            "fen": session.board.fen(),
            "playerColor": "white" if session.player_color == chess.WHITE else "black",
            "skill": session.skill_level,
        }

    # ── engine reply flow ─────────────────────────────────────────────────────

    def _request_engine_move(self) -> None:
        if self._spar is not None:
            self._spar_request()
            return
        fen = self._session.board.fen()
        # The engine's thinking time is measured here, from the request to the move's arrival
        # on this thread (UI-BUILD-3 F); the frontend shows the clock it gets back.
        self._engine_asked_at = time.monotonic()
        # callback runs on the engine thread → marshal back to the app thread
        self._engine.request_move(
            fen, self._skill,
            lambda move: self.post_call(lambda: self._apply_engine_move(move)),
        )

    def _apply_engine_move(self, move: chess.Move) -> None:
        session = self._session
        if session is None or session.over or move not in session.board.legal_moves:
            return
        san = session.board.san(move)
        asked = getattr(self, "_engine_asked_at", None)
        clock = (session.clock_after(session.board.turn, time.monotonic() - asked)
                 if asked is not None else None)
        end = session.push(move, clock)
        common._emit("engine_move", {
            "uci": move.uci(), "san": san, "fen": session.board.fen(),
            "end": self._finish(end),
            # The engine's clock after this move, increment included; null when untimed.
            "clockMs": round(clock * 1000) if clock is not None else None,
        })

    # ── game end / persistence ────────────────────────────────────────────────

    def _finish(self, end: GameEnd | None) -> dict | None:
        """Save the finished game (same fields the PyQt app writes, plus the
        opening, which the schema already has columns for) and describe it."""
        if end is None:
            return None
        session = self._session
        opening = session.opening
        game_id = self._db.save_game(
            played_at=session.started_at,
            player_color="white" if session.player_color == chess.WHITE else "black",
            skill_level=session.skill_level,
            result=end.result,
            termination=end.termination,
            move_count=session.ply_count(),
            pgn=session.to_pgn(),
            final_fen=session.board.fen(),
            opening_eco=opening[0] if opening else None,
            opening_name=opening[1] if opening else None,
            # COACH-3: a Spar game files under "Coach" (out of Insights, ruling 2); a Humanlike game is a game played
            # here like one against Stockfish
            source=C.SPAR_SOURCE if self._spar is not None and self._spar.opponent == "coach" else "local",
        )
        out = {"result": end.result, "termination": end.termination, "gameId": game_id}
        if self._spar is not None:
            try:
                out["spar"] = self._spar_finish(game_id, end)
            except Exception:
                logger.exception("the opponent's record was not saved")
        return out

    def _require_session(self) -> GameSession:
        if self._session is None:
            raise RuntimeError("no active game")
        return self._session

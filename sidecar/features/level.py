"""LEVEL-1 C (COACH.md "LEVEL-1"): difficulty at his level. Maia-3 23M's probabilities for his moves, filled in the
background (after a game's analysis, at start for the runs that have none, after the model's download), only with the
model installed; Review's card on his misses and the report's moments read them (`core/level.py` says them).

Part of the sidecar: sidecar/main.py mixes LevelMixin into its Server.
"""
from __future__ import annotations

import io
import logging
import re
import statistics
import time
from datetime import datetime, timezone

import chess
import chess.pgn

from zugzwang.core import level as level_core
from zugzwang.core.db.model import standard_run_sql
from zugzwang.core.game_report import parse_time_control, time_spent

from features import common

logger = logging.getLogger("__main__")

DEFERRED: frozenset[str] = frozenset()

_FEN = re.compile(r'^\[FEN "([^"]+)"\]', re.M)
_TC = re.compile(r'^\[TimeControl "([^"]*)"\]', re.M)

#: runs read per turn of the dispatch loop when they need no prediction (no rating, no plies of his)
_SKIP_BATCH = 50


def ready() -> bool:
    """Maia on in this build, able to run here, and the 23M model installed: else none of LEVEL-1 shows."""
    try:
        from zugzwang import maia
        from zugzwang.maia import models
        return (maia.enabled() and bool(maia.availability()["available"])
                and models.installed(models.spec(level_core.MODEL)))
    except Exception:
        return False


def findable_losses(db, games: list, now: datetime | None = None) -> tuple[list, bool]:
    """P6 (B3): Focus's games with each missed moment's loss weighed by Maia's p(best) at his level, once every game in
    Focus's window that has a missed moment has its Maia rows (a ply with none counts p 0, as B3 measured); else the
    games as they are (CF1) and False. Read-only."""
    from zugzwang.core import coach as coach_core
    if not games or not ready():
        return games, False
    ps = db.maia_p_best([g.run_id for g in games if g.run_id is not None])
    start = coach_core.window_start(now or datetime.now(timezone.utc))
    for g in games:
        if not coach_core._in_window(g.played_at, start):
            continue
        if any(mo.outcome == "missed" for mo in g.moments) and g.run_id not in ps:
            return games, False
    out = []
    for g in games:
        p = ps.get(g.run_id, {})
        out.append(coach_core.GameMoments(**{**g.__dict__,
                                             "losses": {ply: loss * p.get(ply, 0.0) for ply, loss in g.losses.items()}}))
    return out, True


def fill_plan(inp: dict) -> dict | None:
    """One run's prediction: the moves, the start, his plies, the ratings; None where Maia gets nothing to read
    (no rating, his colour unknown, the run not the game's moves from its start, no move of his)."""
    if inp is None or inp["colour"] not in ("white", "black"):
        return None
    elos = level_core.ratings(inp["source"], inp["speed"], inp["pgn"])
    plies = inp["plies"]
    if elos is None or not plies or [p for p, _, _ in plies] != list(range(len(plies))):
        return None
    m = _FEN.search(inp["pgn"] or "")
    start = m.group(1) if m else None
    try:
        board = chess.Board(start) if start else chess.Board()
    except ValueError:
        return None
    first = board.turn
    me = chess.WHITE if inp["colour"] == "white" else chess.BLACK
    mine = [(p, u, b) for p, u, b in plies if ((p % 2 == 0) == (first == me))]
    if not mine:
        return None
    his, opp = (elos[0], elos[1]) if me == chess.WHITE else (elos[1], elos[0])
    return {"start": start, "moves": [u for _, u, _ in plies], "mine": mine, "white": elos[0], "black": elos[1],
            "elo": his, "opp": opp}


def rows_from(plan: dict, res: list[dict]) -> list[dict]:
    out = []
    for (ply, played, best), r in zip(plan["mine"], res):
        probs = dict((u, p) for u, p in r["moves"])
        out.append({"ply": ply, "p_best": probs.get(best) if best else None, "p_played": probs.get(played),
                    "top": [[u, round(float(p), 5)] for u, p in r["moves"][:level_core.TOP]]})
    return out


class LevelMixin:
    """The background fill and the lines it feeds. App thread, except the predictions (Maia's thread)."""

    _level_busy = False

    _level_again = False

    _level_stat: dict | None = None

    def _level_ready(self) -> bool:
        return ready()

    def _start_level_fill(self) -> None:
        if self._db is None or not self._level_ready():
            return
        if self._level_busy:
            self._level_again = True
            return
        todo = self._db.runs_without_maia(level_core.MODEL)
        if not todo:
            return
        self._level_busy = True
        self._level_stat = {"runs": 0, "positions": 0, "seconds": 0.0, "per": [], "t0": time.monotonic(), "todo": len(todo)}
        logger.info("level fill: %d runs", len(todo))
        self._level_next(todo)

    def _level_end(self) -> None:
        st = self._level_stat or {}
        per = st.get("per") or []
        logger.info("level fill done: %d runs, %d positions, %.1f s predicting, %.1f s in all; per position median %s ms",
                    st.get("runs", 0), st.get("positions", 0), st.get("seconds", 0.0),
                    time.monotonic() - st.get("t0", time.monotonic()),
                    f"{statistics.median(per) * 1000:.2f}" if per else "-")
        self._level_busy = False
        # Focus reads the rows (P6): rebuilt once the fill has written any
        if st.get("runs") and getattr(self, "_coach", None) is not None:
            try:
                self._coach.rebuild(pending=0)
            except Exception:
                logger.exception("level fill: the coach overview not rebuilt")
        if self._level_again:
            self._level_again = False
            self._start_level_fill()

    def _level_next(self, todo: list[int]) -> None:
        if self._db is None:
            self._level_busy = False
            return
        skipped = 0
        while todo:
            run_id = todo.pop(0)
            try:
                inp = self._db.maia_fill_input(run_id)
                plan = fill_plan(inp) if inp is not None else None
            except Exception:
                logger.exception("level fill: run %s not read", run_id)
                plan = None
            if plan is None:
                if inp is not None:
                    self._db.save_maia_run(run_id, level_core.MODEL, None, None, [], None)
                skipped += 1
                if skipped >= _SKIP_BATCH:
                    self.post_call(lambda: self._level_next(todo))
                    return
                continue
            t0 = time.monotonic()

            def done(res, run_id=run_id, plan=plan, t0=t0):
                dt = time.monotonic() - t0
                self.post_call(lambda: self._level_got(todo, run_id, plan, res, dt))

            def failed(exc, run_id=run_id):
                self.post_call(lambda: self._level_failed(todo, run_id, exc))

            try:
                self._maia_runtime().predict(model=level_core.MODEL, start_fen=plan["start"], moves=plan["moves"],
                                             plies=[p for p, _, _ in plan["mine"]], white_elo=plan["white"],
                                             black_elo=plan["black"], top=None, on_done=done, on_error=failed)
            except Exception as exc:
                self._level_failed(todo, run_id, exc)
            return
        self._level_end()

    def _level_got(self, todo: list[int], run_id: int, plan: dict, res: list[dict], dt: float) -> None:
        try:
            rows = rows_from(plan, res)
            self._db.save_maia_run(run_id, level_core.MODEL, plan["elo"], plan["opp"], rows, round(dt, 3))
            st = self._level_stat
            if st is not None:
                st["runs"] += 1
                st["positions"] += len(rows)
                st["seconds"] += dt
                if rows:
                    st["per"].append(dt / len(rows))
                if st["runs"] % 100 == 0:
                    logger.info("level fill: %d of %d runs", st["runs"], st["todo"])
        except Exception:
            logger.exception("level fill: run %s not written", run_id)
        common._emit("level_progress", {"left": len(todo)})
        self._level_next(todo)

    def _level_failed(self, todo: list[int], run_id: int, exc: Exception) -> None:
        logger.warning("level fill: run %s: %s", run_id, exc)
        try:
            self._db.save_maia_run(run_id, level_core.MODEL, None, None, [], None)
        except Exception:
            logger.exception("level fill: run %s not marked", run_id)
        self._level_next(todo)

    # ── what the card and the report say ───────────────────────────────────────

    def _level_rows(self, game_id: int, run_id: int) -> tuple[dict[int, dict], dict[int, str | None]]:
        """Maia's rows for the run shown, or the game's standard run's (with its best moves: a row read for another run
        says p(best) only where the best move is the same, or in Maia's top moves)."""
        rows = self._db.maia_moves(run_id)
        if rows:
            return rows, {}
        got = self._db._conn.execute(
            f"SELECT max(r.id) FROM analysis_runs r WHERE r.game_id = ? AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}",
            (game_id,)).fetchone()
        if not got or got[0] is None or got[0] == run_id:
            return {}, {}
        std = int(got[0])
        best = {int(p): b for p, b in self._db._conn.execute("SELECT ply, best_uci FROM move_analyses WHERE run_id = ?", (std,))}
        return self._db.maia_moves(std), best

    @staticmethod
    def _p_of(row: dict, best: str, std_best: str | None) -> float | None:
        if std_best is None or std_best == best:
            if row.get("p_best") is not None:
                return float(row["p_best"])
        for u, p in row.get("top") or []:
            if u == best:
                return float(p)
        return None

    def _level_for(self, game_id: int, run_id: int, ply: int, fen: str, played: str | None, best: str | None,
                   cls: str | None, mine: bool, rows=None, practised=None) -> dict | None:
        """The level lines for one move of his that missed a better one, or None (not his, not a miss, no row, no model)."""
        if not mine or cls not in level_core.MISS_CLASSES or not best or best == played or not self._level_ready():
            return None
        rows_, std_best = rows if rows is not None else self._level_rows(game_id, run_id)
        row = rows_.get(ply)
        if row is None:
            return None
        p = self._p_of(row, best, std_best.get(ply) if std_best else None)
        if p is None:
            return None
        try:
            board = chess.Board(fen)
            best_san = board.san(chess.Move.from_uci(best))
            others = []
            for u, q in row.get("top") or []:
                if u != best:
                    others.append((board.san(chess.Move.from_uci(u)), float(q)))
        except (ValueError, AssertionError):
            return None
        if practised is None:
            practised = self._level_practised(game_id)
        out = level_core.lines(best_san, p, others, practised=any(pl == ply for pl, _ in practised))
        out["p"] = round(p, 4)
        return out

    def _level_practised(self, game_id: int) -> set:
        try:
            rec = self._db.get_game(game_id)
            key = str(rec.external_id) if rec is not None and rec.external_id else f"local-{game_id}"
            return self._db.practice_keys_for_game(key)
        except Exception:
            return set()

    def _level_time(self, pgn: str | None, ply: int) -> str | None:
        """The card's time line from the PGN's clocks, or None (no clocks, a daily game)."""
        try:
            tc = _TC.search(pgn or "")
            parsed = parse_time_control(tc.group(1) if tc else None)
            if parsed is None:
                return None
            game = chess.pgn.read_game(io.StringIO(pgn))
            nodes = list(game.mainline()) if game is not None else []
            clocks = [n.clock() for n in nodes]
            if ply >= len(clocks) or clocks[ply] is None:
                return None
            spent = time_spent(clocks, parsed[0], parsed[1], white_first=game.board().turn == chess.WHITE)
            return level_core.time_line(spent[ply], round(clocks[ply]))
        except Exception:
            return None

    def rpc_level_status(self) -> dict:
        """LEVEL-1 C: whether the level lines can show (Maia on, able to run, the model installed) and the fill's state."""
        ready = self._level_ready()
        out = {"ready": ready, "busy": self._level_busy}
        if self._db is not None:
            out.update(self._db.maia_counts())
        return out

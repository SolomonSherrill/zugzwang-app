"""LEVEL-1 C: Maia's probabilities per move of his, per run (schema v35: `maia_runs`, `maia_moves`).

Part of Database (zugzwang/core/database.py). Written by the sidecar's background fill (`features/level.py`) after a game's
analysis and for the runs that have none, only with the model installed; read by Review's card, the report, Focus and Practice.
"""

import json
from datetime import datetime, timezone

from zugzwang.core import real_guard
from zugzwang.core.db.model import standard_run_sql


class LevelMixin:
    def runs_without_maia(self, model: str, limit: int | None = None) -> list[int]:
        """Each game's standard run (the coach's) with his colour known and no Maia rows for *model*, newest game first."""
        q = f"""SELECT r.id FROM games g JOIN analysis_runs r ON r.id = (
                    SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                    AND {standard_run_sql('r2')})
                WHERE g.player_color IN ('white', 'black') AND {self.mine_sql()}
                  AND NOT EXISTS (SELECT 1 FROM maia_runs m WHERE m.run_id = r.id AND m.model = ?)
                ORDER BY g.played_at DESC, g.id DESC"""
        rows = self._conn.execute(q + (f" LIMIT {int(limit)}" if limit else ""), (model,)).fetchall()
        return [int(r[0]) for r in rows]

    def maia_fill_input(self, run_id: int) -> dict | None:
        """What the fill needs for one run: the game (source, speed, colour, PGN) and the run's plies (ply, played, best)."""
        row = self._conn.execute(
            "SELECT g.id, g.source, g.speed, g.player_color, g.pgn FROM analysis_runs r JOIN games g ON g.id = r.game_id"
            " WHERE r.id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        plies = self._conn.execute("SELECT ply, played_uci, best_uci FROM move_analyses WHERE run_id = ? ORDER BY ply",
                                   (run_id,)).fetchall()
        return {"game_id": row[0], "source": row[1], "speed": row[2], "colour": row[3], "pgn": row[4],
                "plies": [(int(p), u, b) for p, u, b in plies]}

    def save_maia_run(self, run_id: int, model: str, elo: int | None, opp_elo: int | None, rows: list[dict],
                      seconds: float | None) -> None:
        """One run's rows (each {ply, p_best, p_played, top}), and the run marked done (also with no rows: no rating)."""
        # ACC-FIX C2: probabilities in 0-1, the seconds not negative (core/real_guard.py), refused before anything is written
        for r in rows:
            real_guard.check("probability", r["p_best"], "Maia's p(best move)")
            real_guard.check("probability", r["p_played"], "Maia's p(his move)")
        real_guard.check("seconds", seconds, "a Maia read's seconds")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM maia_moves WHERE run_id = ?", (run_id,))
            self._conn.executemany(
                "INSERT INTO maia_moves (run_id, ply, p_best, p_played, top_json) VALUES (?, ?, ?, ?, ?)",
                [(run_id, r["ply"], r["p_best"], r["p_played"], json.dumps(r["top"], separators=(",", ":")))
                 for r in rows])
            self._conn.execute(
                "INSERT OR REPLACE INTO maia_runs (run_id, model, elo, opp_elo, moves, seconds, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)", (run_id, model, elo, opp_elo, len(rows), seconds, now))

    def maia_moves(self, run_id: int) -> dict[int, dict]:
        """{ply: {"p_best", "p_played", "top": [[uci, p], ...]}} for one run (empty: none stored)."""
        return {int(p): {"p_best": pb, "p_played": pp, "top": json.loads(t)}
                for p, pb, pp, t in self._conn.execute(
                    "SELECT ply, p_best, p_played, top_json FROM maia_moves WHERE run_id = ?", (run_id,))}

    def maia_run_done(self, run_id: int) -> bool:
        return self._conn.execute("SELECT 1 FROM maia_runs WHERE run_id = ?", (run_id,)).fetchone() is not None

    def maia_p_best(self, run_ids: list[int]) -> dict[int, dict[int, float]]:
        """{run id: {ply: p(best)}} for the runs that have rows; a run absent here has none (not yet filled)."""
        out: dict[int, dict[int, float]] = {}
        ids = list(run_ids)
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            qs = ",".join("?" * len(part))
            for rid in self._conn.execute(f"SELECT run_id FROM maia_runs WHERE run_id IN ({qs})", part):
                out.setdefault(int(rid[0]), {})
            for rid, ply, pb in self._conn.execute(
                    f"SELECT run_id, ply, p_best FROM maia_moves WHERE run_id IN ({qs}) AND p_best IS NOT NULL", part):
                out.setdefault(int(rid), {})[int(ply)] = float(pb)
        return out

    def maia_findable_keys(self, threshold: float) -> set[tuple[int, int]]:
        """(game id, ply) of his moves whose better move Maia gives at least *threshold* at his level (P6)."""
        return {(int(g), int(p)) for g, p in self._conn.execute(
            "SELECT r.game_id, m.ply FROM maia_moves m JOIN analysis_runs r ON r.id = m.run_id WHERE m.p_best >= ?",
            (threshold,))}

    def maia_counts(self) -> dict:
        """The fill's state: runs done, moves stored, the stored rows' size."""
        runs, moves = self._conn.execute("SELECT (SELECT count(*) FROM maia_runs), (SELECT count(*) FROM maia_moves)").fetchone()
        return {"runs": int(runs), "moves": int(moves)}

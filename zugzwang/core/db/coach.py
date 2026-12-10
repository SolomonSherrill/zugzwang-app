"""The coach's moments per run (COACH-1).

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import hashlib
import json
from datetime import datetime, timezone
from zugzwang.core.db.model import standard_run_sql


class CoachMixin:
    # ── the coach's moments (COACH-1 C) ───────────────────────────────────────

    def runs_without_coach_moments(self, coach_version: int, themes_version: int, *,
                                   inputs: bool = True) -> list[int]:
        """Complete standard runs of the user's games with no current coach_moments row, newest first
        (the games the user looks at first). With *inputs* (FIX-B11 B, W32) also a run whose current row's
        fingerprint (`inputs_fp`) is not its rows' fingerprint now (`coach_input_fingerprints`): a book or classifier
        relabel that changed what the coach reads. That compare reads every such run's plies (about 2 s for 3,725
        runs), so the sidecar calls this off the app thread."""
        rows = self._conn.execute(
            f"""SELECT r.id, c.inputs_fp, c.coach_version = ? AND c.themes_version = ?
                FROM analysis_runs r JOIN games g ON g.id = r.game_id
                LEFT JOIN coach_moments c ON c.run_id = r.id
                WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}
                  AND g.player_color IN ('white', 'black') AND {self.mine_sql()}
                ORDER BY g.played_at DESC, r.id DESC""", (coach_version, themes_version)).fetchall()
        current = {r[0]: r[1] for r in rows if r[2]}
        now = self.coach_input_fingerprints(list(current)) if inputs and current else {}
        return [r[0] for r in rows
                if r[0] not in current or (inputs and (current[r[0]] is None or now.get(r[0]) != current[r[0]]))]

    #: FIX-B11 B: every column of a run's plies that `coach.moments_for_run` reads (through `load_move_analyses`):
    #: the ply, its board and move, the best move and its line, the scores before and after, the book flag, the stored
    #: lines. The label is not read (a relabel that changes only labels leaves the moments as they are).
    COACH_INPUT_COLUMNS = ("ply", "fen_before", "played_uci", "best_uci", "pv_uci", "score_before_cp",
                           "score_before_mate", "score_after_cp", "score_after_mate", "is_book", "lines_json")

    def coach_input_fingerprints(self, run_ids: list[int]) -> dict[int, str]:
        """FIX-B11 B (W32): per complete run, a SHA-256 over everything the coach's moments are computed from: the user's
        colour, the run's final lines and, per ply in order, `COACH_INPUT_COLUMNS` (`best_uci` '' read as NULL and the book
        flag as 0/1, as `load_move_analyses` reads them). Equal fingerprints: `moments_for_run` sees equal inputs."""
        out: dict[int, str] = {}
        cols = ", ".join("m." + c for c in self.COACH_INPUT_COLUMNS)
        for i in range(0, len(run_ids), 500):
            chunk = run_ids[i:i + 500]
            qs = ",".join("?" * len(chunk))
            heads = {r[0]: (r[1], r[2]) for r in self._conn.execute(
                f"""SELECT r.id, g.player_color, r.final_lines_json FROM analysis_runs r JOIN games g ON g.id = r.game_id
                    WHERE r.completed_at IS NOT NULL AND r.id IN ({qs})""", chunk)}
            hashes = {rid: hashlib.sha256(json.dumps(list(h), separators=(",", ":")).encode())
                      for rid, h in heads.items()}
            for r in self._conn.execute(f"SELECT m.run_id, {cols} FROM move_analyses m WHERE m.run_id IN ({qs})"
                                        " ORDER BY m.run_id, m.ply", chunk):
                h = hashes.get(r[0])
                if h is None:
                    continue
                row = list(r[1:])
                row[3] = row[3] or None
                row[9] = int(bool(row[9]))
                h.update(json.dumps(row, separators=(",", ":")).encode())
            out.update({rid: h.hexdigest() for rid, h in hashes.items()})
        return out

    def save_coach_moments(self, rows: list[tuple]) -> int:
        """(run_id, coach_version, themes_version, moments_json[, null_json[, inputs_fp]]) rows computed on another thread;
        a run no longer complete is skipped. null_json: the null-move searches' results (TIMELINE-1, owner decision 1);
        inputs_fp: the fingerprint of the rows they were computed from (FIX-B11 B)."""
        n = 0
        now = datetime.now(timezone.utc).isoformat()
        for row in rows:
            run_id, cv, tv, js = row[:4]
            nj = row[4] if len(row) > 4 else None
            fp = row[5] if len(row) > 5 else None
            if self._conn.execute("SELECT 1 FROM analysis_runs WHERE id = ? AND completed_at IS NOT NULL",
                                  (run_id,)).fetchone() is None:
                continue
            self._conn.execute(
                "INSERT OR REPLACE INTO coach_moments (run_id, coach_version, themes_version, moments_json,"
                " computed_at, null_json, inputs_fp) VALUES (?, ?, ?, ?, ?, ?, ?)", (run_id, cv, tv, js, now, nj, fp))
            n += 1
        self._conn.commit()
        return n

    def coach_rows(self, coach_version: int, themes_version: int) -> list[tuple]:
        """(game id, source, external id, played_at, player colour, pgn headers' players, run id,
        moments_json) for every game of his (UX-2 C: `games.mine`; a game turned off keeps its moments, hidden) whose
        standard run has current moments."""
        return [tuple(r) for r in self._conn.execute(
            f"""SELECT g.id, g.source, g.external_id, g.played_at, g.player_color, g.pgn, r.id,
                       c.moments_json
                FROM coach_moments c JOIN analysis_runs r ON r.id = c.run_id JOIN games g ON g.id = r.game_id
                WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}
                  AND c.coach_version = ? AND c.themes_version = ? AND {self.mine_sql()}
                  AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id
                              AND r2.completed_at IS NOT NULL AND {standard_run_sql('r2')})""",
            (coach_version, themes_version))]

    def coach_run_inputs(self, run_id: int) -> tuple[str, str | None] | None:
        """(the user's colour, the run's final lines) for a complete run, or None."""
        r = self._conn.execute(
            "SELECT g.player_color, r.final_lines_json FROM analysis_runs r JOIN games g ON g.id = r.game_id"
            " WHERE r.id = ? AND r.completed_at IS NOT NULL", (run_id,)).fetchone()
        return (r[0], r[1]) if r else None

    def coach_moments_for_run(self, run_id: int, coach_version: int, themes_version: int) -> str | None:
        r = self._conn.execute(
            "SELECT moments_json FROM coach_moments WHERE run_id = ? AND coach_version = ? AND themes_version = ?",
            (run_id, coach_version, themes_version)).fetchone()
        return r[0] if r else None

    def coach_stored_nulls(self, run_id: int) -> tuple[str | None, str | None]:
        """(null_json, inputs_fp) of the run's stored coach row, whatever its version (FIX-1 B: a version bump reuses the
        null searches of a run whose inputs are unchanged); (None, None) when it has none."""
        r = self._conn.execute("SELECT null_json, inputs_fp FROM coach_moments WHERE run_id = ?", (run_id,)).fetchone()
        return (r[0], r[1]) if r else (None, None)

"""The tactical timeline's cache (TIMELINE-1) and the rows it reads.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

from datetime import datetime, timezone
from zugzwang.core.db.model import standard_run_sql


class TimelineMixin:
    # ── the tactical event record (TIMELINE-1 B; core/timeline.py) ────────────

    def runs_without_timeline(self, timeline_version: int, coach_version: int, themes_version: int) -> list[int]:
        """Complete standard runs with current coach moments whose record is missing, of another version, or older
        than the coach row it would read; newest first."""
        return [r[0] for r in self._conn.execute(
            f"""SELECT r.id FROM analysis_runs r JOIN games g ON g.id = r.game_id
                JOIN coach_moments c ON c.run_id = r.id
                WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}
                  AND c.coach_version = ? AND c.themes_version = ?
                  AND NOT EXISTS (SELECT 1 FROM timeline_runs t WHERE t.run_id = r.id
                                  AND t.timeline_version = ? AND t.coach_version = c.coach_version
                                  AND t.themes_version = c.themes_version
                                  AND t.coach_computed_at = c.computed_at)
                ORDER BY g.played_at DESC, r.id DESC""",
            (coach_version, themes_version, timeline_version))]

    def timeline_inputs(self, run_id: int) -> tuple | None:
        """(depth, final lines JSON, moments JSON, null JSON, coach version, themes version, coach computed_at) for
        a complete run with coach moments, or None."""
        r = self._conn.execute(
            "SELECT r.depth, r.final_lines_json, c.moments_json, c.null_json, c.coach_version, c.themes_version,"
            " c.computed_at FROM analysis_runs r JOIN coach_moments c ON c.run_id = r.id"
            " WHERE r.id = ? AND r.completed_at IS NOT NULL", (run_id,)).fetchone()
        return tuple(r) if r else None

    def save_timeline(self, rows: list[tuple]) -> int:
        """(run_id, timeline_version, coach_version, themes_version, coach_computed_at, ideas, events) rows computed
        on another thread, ideas and events as core/timeline.py's row tuples; each run's old record is replaced. A
        run no longer complete is skipped."""
        from zugzwang.core import real_guard
        n = 0
        now = datetime.now(timezone.utc).isoformat()
        for _run, _tv, _cv, _thv, _cat, ideas, _events in rows:      # ACC-FIX C2: every idea's material checked before anything is written
            for i in ideas:
                real_guard.check("material", i[6], "a tactical idea's material")
        for run_id, tv, cv, thv, cat, ideas, events in rows:
            if self._conn.execute("SELECT 1 FROM analysis_runs WHERE id = ? AND completed_at IS NOT NULL",
                                  (run_id,)).fetchone() is None:
                continue
            for t in ("timeline_events", "timeline_ideas", "timeline_runs"):
                self._conn.execute(f"DELETE FROM {t} WHERE run_id = ?", (run_id,))
            self._conn.executemany(
                "INSERT INTO timeline_ideas (run_id, idea_key, side, themes_json, targets_json, exec_square,"
                " exec_piece, value, mate, line, follow_up, fen, source_json) VALUES"
                " (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [(run_id, *i) for i in ideas])
            self._conn.executemany(
                "INSERT INTO timeline_events (run_id, seq, idea_key, kind, ply, side, actor, completes, certainty,"
                " detector_version, preconditions_json, evidence_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(run_id, k, *e) for k, e in enumerate(events)])
            self._conn.execute(
                "INSERT INTO timeline_runs (run_id, timeline_version, coach_version, themes_version,"
                " coach_computed_at, ideas, events, computed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, tv, cv, thv, cat, len(ideas), len(events), now))
            n += 1
        self._conn.commit()
        return n

    def timeline_for_run(self, run_id: int) -> tuple[list[tuple], list[tuple]] | None:
        """The stored record of a run: (idea rows, event rows) in core/timeline.py's row order, or None."""
        if self._conn.execute("SELECT 1 FROM timeline_runs WHERE run_id = ?", (run_id,)).fetchone() is None:
            return None
        ideas = [tuple(r) for r in self._conn.execute(
            "SELECT idea_key, side, themes_json, targets_json, exec_square, exec_piece, value, mate, line, follow_up,"
            " fen, source_json FROM timeline_ideas WHERE run_id = ? ORDER BY rowid", (run_id,))]
        events = [tuple(r) for r in self._conn.execute(
            "SELECT idea_key, kind, ply, side, actor, completes, certainty, detector_version, preconditions_json,"
            " evidence_json FROM timeline_events WHERE run_id = ? ORDER BY seq", (run_id,))]
        return ideas, events

    def run_fens(self, run_id: int) -> dict[int, str]:
        return {r[0]: r[1] for r in self._conn.execute(
            "SELECT ply, fen_before FROM move_analyses WHERE run_id = ?", (run_id,))}

    def run_losses(self, run_id: int) -> dict[int, float]:
        """ply -> the move's win-probability loss for its mover (classification.wpl over the stored scores);
        the cost Focus sums (COACH-2 ruling CF1). A ply with no scores is left out."""
        from zugzwang.core.classification import wpl
        out = {}
        for ply, sb, sbm, sa, sam in self._conn.execute(
                "SELECT ply, score_before_cp, score_before_mate, score_after_cp, score_after_mate"
                " FROM move_analyses WHERE run_id = ?", (run_id,)):
            if (sb is None and sbm is None) or (sa is None and sam is None):
                continue
            out[ply] = wpl(sb, sbm, sa, sam)
        return out

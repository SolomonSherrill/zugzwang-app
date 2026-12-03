"""The stored records kept up in the background: pattern facts, the brilliant backfill, the coach's moments and the
tactical timeline, refilled for the runs that lack them.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading

from zugzwang.core import coach as coach_core, timeline as timeline_core
from zugzwang.core.database import Database
from zugzwang.core.explain import RULE_VERSION
from zugzwang.core.patterns import FACTS_VERSION, write_facts_for_run
from zugzwang.core.themes import THEMES_VERSION

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


def _stamp_brilliant(db: Database, run_id: int) -> None:
    """BOARD-2 E1: a run analysed with BR-F's searches and M1's proofs inside its loop is stamped done for the brilliant
    catch-up (`brilliant_backfill.stamp_if_complete`), so no brilliant job follows it. Never fails the run."""
    try:
        from zugzwang.core import brilliant_backfill as BB
        BB.stamp_if_complete(db, run_id)
    except Exception:
        logger.exception("brilliant stamp for run %s not written", run_id)


def _write_pattern_facts(db: Database, run_id: int) -> None:
    """R6 (PATTERNS.md §6a): store a just-completed run's pattern facts. An addition to the
    run, never a condition of it: a failure is logged and the run stands (the backfill tool
    fills what is missing)."""
    try:
        write_facts_for_run(db, run_id)
    except Exception:
        logger.exception("pattern facts for run %s not written", run_id)


class RecordsMixin:
    """The stored records kept up in the background: Server's methods for it, mixed into sidecar/main.py's Server."""

    def _start_facts_refill(self) -> None:
        """R6-REFILL (PATTERNS.md §6c; the orchestrator's process decision, 2026-11-14):
        refill every complete run with no counting `pattern_facts` row — none at this
        `FACTS_VERSION`, or one computed at another classifier version (a relabel, here or
        by hand) or another `RULE_VERSION` (a rule change, PATTERNS.md §6e) — on the analysis thread, in the dev run and the packaged app alike. App
        thread."""
        if self._db is None or self._db_path is None or self._facts_refill_running:
            return
        try:
            todo = self._db.runs_without_pattern_facts(FACTS_VERSION, rule_version=RULE_VERSION)
        except Exception:
            logger.exception("pattern facts refill: listing runs failed")
            return
        if not todo:
            return
        self._facts_refill_running = True
        logger.info("pattern facts refill: %d runs (facts version %d)", len(todo),
                    FACTS_VERSION)
        written = {"n": 0}

        def on_rows(rows: list) -> None:
            try:
                written["n"] += self._db.save_current_pattern_facts(rows)
            except Exception:
                logger.exception("pattern facts refill: write failed")

        def on_done(stats: dict) -> None:
            self._facts_refill_running = False
            stats["written"] = written["n"]
            logger.info("pattern facts refill done: %s", stats)
            common._emit("pattern_facts_refilled", stats)
            if self._facts_dirty:
                self._refill_dirty_facts()

        self._analysis.refill_facts(self._db_path, todo, on_rows, on_done)

    def _start_brilliant_backfill(self) -> None:
        """BRIL-3 C (owner, 2026-11-27; BRILLIANT.md "BRIL-3"): BR-F's depth-22 search for every candidate of a complete
        run at this classifier version that has none stored (and BR-H's capture searches, ANALYSIS-2 E), the run relabelled, and M1's proof for its brilliant
        plies (core/brilliant_backfill.py), on the analysis thread in small batches, waiting while Play, Review or
        Puzzles is open (EngineBudget's interactive screens). Dev and beta alike. A run at an older classifier version
        waits for its relabel. Asked again while running: once more when it ends. App thread."""
        from zugzwang.core import brilliant_backfill as BB
        if self._db is None or self._db_path is None:
            return
        if self._brilliant_running:
            self._brilliant_again = True
            return
        todo = BB.runs_to_backfill(self._db._conn)
        if not todo:
            return
        self._brilliant_running = True
        logger.info("brilliant backfill: %d runs (key %s)", len(todo), BB.backfill_key())
        self._brilliant_reading = {"done": 0, "total": len(todo)}
        common._emit("brilliant_progress", dict(self._brilliant_reading))
        changed = {"labels": 0, "runs": 0}

        def on_result(res, done: int) -> None:
            try:
                n = BB.apply(self._db._conn, res)
            except Exception:
                logger.exception("brilliant backfill: write failed for run %s", res.run_id)
                n = 0
            if n:
                changed["labels"] += n
                changed["runs"] += 1
                self._facts_dirty.add(res.run_id)       # its labels changed: its pattern facts are stale
            self._brilliant_reading = {"done": min(done, len(todo)), "total": len(todo)}
            # BOARD-2 E1: progress after every run (it was every 25, so a slow stretch read as a hang)
            common._emit("brilliant_progress", dict(self._brilliant_reading))

        def on_pause(paused: bool) -> None:
            # BOARD-2 E1: "Brilliant checks paused while Review is open": the screen holding the engines
            if self._brilliant_reading is None:
                return
            r = {k: v for k, v in self._brilliant_reading.items() if k != "paused"}
            if paused:
                r["paused"] = self._budget.screen_name()
            if r == self._brilliant_reading:
                return
            self._brilliant_reading = r
            common._emit("brilliant_progress", dict(r))

        def on_done(stats: dict) -> None:
            self._brilliant_running = False
            self._brilliant_reading = None
            stats.update(labelsChanged=changed["labels"], runsChanged=changed["runs"])
            logger.info("brilliant backfill done: %s", stats)
            common._emit("brilliant_progress", {"done": len(todo), "total": len(todo), "finished": True,
                                         "labelsChanged": changed["labels"]})
            if self._facts_dirty:
                self._refill_dirty_facts()
            if self._brilliant_again:
                self._brilliant_again = False
                self._start_brilliant_backfill()

        self._analysis.refill_brilliant(self._db_path, todo, on_result, on_done,
                                        interactive=self._budget._interactive, on_pause=on_pause)

    def _start_coach_refill(self) -> None:
        """COACH-1 C: compute the coach's moments for every standard run of the user's that has none at
        this version, on the analysis thread in small batches (a game analysis waits one batch at most),
        then rebuild the overview. Asked again while running: once more when it ends. App thread.

        FIX-B11 B (W32): the runs to compute include those whose rows changed since their moments were computed (the
        fingerprint, `Database.runs_without_coach_moments`); that compare reads every run's plies (about 2 s), so it runs
        on a thread of its own with a read-only connection and hands the list back here (`_coach_scanned`)."""
        if self._db is None or self._db_path is None:
            return
        if self._coach_refill_running:
            self._coach_again = True
            return
        self._coach_refill_running = True
        db_path = self._db_path

        def scan() -> None:
            todo = None
            try:
                ro = Database(db_path, read_only=True)
                try:
                    todo = ro.runs_without_coach_moments(coach_core.COACH_VERSION, THEMES_VERSION)
                finally:
                    ro.close()
            except Exception:
                logger.exception("coach refill: the scan for stale moments failed")
            self.post_call(lambda: self._coach_scanned(todo))

        self._coach_scan_thread = threading.Thread(target=scan, name="coach-scan", daemon=True)
        self._coach_scan_thread.start()

    def _coach_scanned(self, todo: list[int] | None) -> None:
        """The scan's list (`_start_coach_refill`), on the app thread: the refill of those runs. A failed scan falls back
        to the runs with no current row."""
        if self._db is None:
            self._coach_refill_running = False
            return
        if todo is None:
            todo = self._db.runs_without_coach_moments(coach_core.COACH_VERSION, THEMES_VERSION, inputs=False)
        if self._coach is not None:
            self._coach.rebuild(pending=len(todo))
        if not todo:
            self._coach_refill_running = False
            if self._coach_again:
                self._coach_again = False
                self._start_coach_refill()
                return
            self._start_timeline_refill()             # TIMELINE-1 B: the record follows the moments
            return
        logger.info("coach refill: %d runs", len(todo))
        written = {"n": 0}
        self._coach_reading = {"done": 0, "total": len(todo)}
        common._emit("coach_progress", dict(self._coach_reading))

        def on_rows(rows: list) -> None:
            try:
                written["n"] += self._db.save_coach_moments(rows)
            except Exception:
                logger.exception("coach refill: write failed")
            self._coach_reading = {"done": min(len(todo), written["n"]), "total": len(todo)}
            common._emit("coach_progress", dict(self._coach_reading))
            # the overview follows the refill every 100 runs, so a long first refill shows progress
            if self._coach is not None and written["n"] % 100 < len(rows):
                self._coach.rebuild(pending=max(0, len(todo) - written["n"]))

        def on_done(stats: dict) -> None:
            self._coach_refill_running = False
            self._coach_reading = None
            common._emit("coach_progress", {"done": len(todo), "total": len(todo), "finished": True})
            stats["written"] = written["n"]
            logger.info("coach refill done: %s", stats)
            if self._coach_again:
                self._coach_again = False
                self._start_coach_refill()
            elif self._coach is not None:
                self._coach.rebuild(pending=0)
            if not self._coach_refill_running:
                self._start_timeline_refill()         # TIMELINE-1 B: the record follows the moments

        self._analysis.refill_coach(self._db_path, todo, on_rows, on_done)

    # ── TIMELINE-1 B: the tactical event record (core/timeline.py, core/timeline_refill.py; TIMELINE.md) ──
    # No engine and no screen: computed after the coach's moments, for every run whose record is missing or stale, on
    # its own thread with a read-only connection; each batch is written here, on the app thread.
    _timeline = None

    _timeline_busy = False

    _timeline_again = False

    def _start_timeline_refill(self) -> None:
        from zugzwang.core.timeline_refill import TimelineRefill
        if self._db is None or self._db_path is None:
            return
        if self._timeline_busy:
            self._timeline_again = True
            return
        todo = self._db.runs_without_timeline(timeline_core.TIMELINE_VERSION, coach_core.COACH_VERSION,
                                              THEMES_VERSION)
        if not todo:
            return
        if self._timeline is None:
            self._timeline = TimelineRefill(self._db_path, self.post_call, self._save_timeline_rows,
                                            self._timeline_done)
        self._timeline_busy = True
        logger.info("timeline refill: %d runs", len(todo))
        self._timeline.request(todo)

    def _save_timeline_rows(self, rows: list) -> None:
        try:
            self._db.save_timeline(rows)
        except Exception:
            logger.exception("timeline refill: write failed")

    def _timeline_done(self, stats: dict) -> None:
        self._timeline_busy = False
        logger.info("timeline refill done: %s", stats)
        if self._timeline_again:
            self._timeline_again = False
            self._start_timeline_refill()

    def _refill_dirty_facts(self) -> None:
        """Delete the facts of runs a book switch relabelled and refill them. App thread."""
        ids = sorted(self._facts_dirty)
        if self._facts_refill_running or not ids or self._db is None:
            return
        self._facts_dirty.clear()
        self._db._conn.executemany("DELETE FROM pattern_facts WHERE run_id=?",
                                   [(i,) for i in ids])
        self._db._conn.commit()
        self._start_facts_refill()

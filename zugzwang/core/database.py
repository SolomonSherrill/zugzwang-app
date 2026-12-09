"""
SQLite persistence layer. All public methods are called from the main thread.
Schema is created on first use; future migrations are additive (new tables/columns only).
"""

import json
import logging
import sqlite3
import urllib.parse
from contextlib import contextmanager
from pathlib import Path

from zugzwang.config import DB_PATH
from zugzwang.core.db.model import (  # noqa: F401  (re-exported: the module's names before CLEAN-1 D)
    AnalysisRun,
    AttributionPending,
    GameRecord,
    IncompleteRun,
    InsightsFilter,
    MoveAnalysis,
    PuzzleRecord,
    RunAudit,
    RunInfo,
    RunSummary,
    _EVENT_RE,
    _RATED_RE,
    _TIME_CONTROL_RE,
    _exact_plies,
    _rated_int,
    _schedule_of,
    pgn_ply_count,
    puzzles_path,
    rated_from_pgn,
    run_slot,
    speed_from_pgn,
    speed_from_time_control,
    standard_run_sql,
    trainer_mastered,
)
from zugzwang.core.db.schema import PUZZLE_COLUMNS, PUZZLE_DDL, SCHEMA_VERSION, _SCHEMA  # noqa: F401  (re-exported)
from zugzwang.core.db.migrations import MigrationsMixin
from zugzwang.core.db.games import GamesMixin
from zugzwang.core.db.attribution import AttributionMixin
from zugzwang.core.db.runs import RunsMixin
from zugzwang.core.db.insights import InsightsMixin
from zugzwang.core.db.patterns import PatternsMixin
from zugzwang.core.db.coach import CoachMixin
from zugzwang.core.db.timeline import TimelineMixin
from zugzwang.core.db.practice import PracticeMixin
from zugzwang.core.db.opponents import OpponentsMixin
from zugzwang.core.db.friends import FriendsMixin
from zugzwang.core.db.puzzles import PuzzlesMixin
from zugzwang.core.db.repertoire import RepertoireMixin
from zugzwang.core.db.trainer import TrainerMixin
from zugzwang.core.db.line_checks import LineChecksMixin
from zugzwang.core.db.level import LevelMixin

logger = logging.getLogger(__name__)


# CLEAN-1 D: Database is its connection (below) plus one mixin per area (zugzwang/core/db/); the migrations are
# db/migrations.py, run in order by _apply_schema. Every public method is where it was: Database.<name>.
class Database(
    MigrationsMixin,
    GamesMixin,
    AttributionMixin,
    RunsMixin,
    InsightsMixin,
    PatternsMixin,
    CoachMixin,
    TimelineMixin,
    PracticeMixin,
    OpponentsMixin,
    FriendsMixin,
    PuzzlesMixin,
    RepertoireMixin,
    LevelMixin,
    TrainerMixin,
    LineChecksMixin,
):
    def __init__(self, path: Path = DB_PATH, *, read_only: bool = False) -> None:
        """read_only=True opens a second connection for a reader on another
        thread, via a `mode=ro` URI so the worker structurally cannot write.

        sqlite3 connections are single-thread (check_same_thread=True), so a
        worker cannot borrow the app thread's. It also must not run the
        migrations — that would be a concurrent write against the connection the
        app thread is using — and mode=ro enforces that rather than trusting it.

        The cost of that is an ordering requirement: a read-only connection can
        only read a database some read-write connection has already migrated.
        Open one against a database still on an older schema and queries naming
        a newer column fail with `no such column`, not with a missing value.
        """
        self.read_only = read_only
        if read_only:
            uri = f"file:{urllib.parse.quote(str(path))}?mode=ro"
            # isolation_level=None: no implicit transaction management, so an
            # explicit BEGIN in snapshot() means exactly what it says.
            self._conn = sqlite3.connect(
                uri, uri=True, check_same_thread=True, isolation_level=None,
            )
            self._conn.row_factory = sqlite3.Row
            self._set_busy_timeout()
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = Path(path)
        self._conn = sqlite3.connect(str(path), check_same_thread=True)
        self._conn.row_factory = sqlite3.Row
        self._set_busy_timeout()
        self._attach_puzzles()
        self._apply_schema()
        self._vacuum_after_move()

    # ── the puzzle file (COACH-1 F) ───────────────────────────────────────────

    def _attach_puzzles(self) -> None:
        """Attach the puzzle file as `pz` (created on first open) with its tables. A read-only
        connection does not attach it: no reader on another thread reads puzzles, and a handle
        left open there would stop an update from replacing the file on Windows."""
        self._conn.execute("ATTACH DATABASE ? AS pz", (str(puzzles_path(self.path)),))
        self._conn.execute("PRAGMA pz.journal_mode = WAL")
        self._conn.executescript(PUZZLE_DDL.format(schema="pz."))
        self._conn.commit()

    def replace_puzzles_file(self, new_file: Path) -> None:
        """Swap in a puzzle file an import built (puzzle_core.import_puzzle_stream): detach the old
        one, move the new one over it, attach again. On this connection's thread, between requests."""
        from zugzwang.core.puzzle_core import install_puzzles_file
        self._conn.commit()
        self._conn.execute("DETACH DATABASE pz")
        try:
            install_puzzles_file(Path(new_file), puzzles_path(self.path))
        finally:
            self._attach_puzzles()

    def _main_has_puzzles(self) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='puzzles'").fetchone() is not None

    def _vacuum_after_move(self) -> None:
        """Give the moved set's pages back to the disk: VACUUM the main database once, after the
        move committed (VACUUM cannot run inside a transaction)."""
        if not getattr(self, "_vacuum_pending", False):
            return
        import time as _time
        self._vacuum_pending = False
        t0 = _time.monotonic()
        self._conn.commit()
        # The copy went through the puzzle file's write-ahead log (about the set's size); give it back
        # now rather than when the app closes.
        self._conn.execute("PRAGMA pz.wal_checkpoint(TRUNCATE)")
        self._conn.execute("VACUUM main")
        row = self._conn.execute("SELECT value FROM meta WHERE key = 'puzzles_moved'").fetchone()
        info = json.loads(row[0]) if row else {}
        info.update({"vacuum_s": round(_time.monotonic() - t0, 1),
                     "main_bytes_after": self.path.stat().st_size})
        self._conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('puzzles_moved', ?)",
                           (json.dumps(info),))
        self._conn.commit()
        logger.info("puzzles moved to their own file: %s", info)

    def _set_busy_timeout(self) -> None:
        # 5 000 ms is what these connections already had: sqlite3.connect's
        # `timeout=5.0` default is sqlite3_busy_timeout. Setting it here does not
        # change the value, it changes where the value comes from — a deliberate
        # choice rather than a stdlib default that a later `timeout=` argument or
        # a different sqlite3 build could remove without anyone noticing.
        self._conn.execute("PRAGMA busy_timeout = 5000")

    @contextmanager
    def snapshot(self):
        """Hold one read transaction for the block.

        Without this, each SELECT is its own implicit transaction, so a long
        multi-query aggregate can mix rows from before and after a concurrent
        write and report totals that never existed at any single instant.
        """
        self._conn.execute("BEGIN")
        try:
            yield self
        finally:
            self._conn.execute("ROLLBACK")  # read-only: nothing to commit

    def interrupt(self) -> None:
        """Abort whatever this connection is running. Safe to call from another
        thread — it is how shutdown reclaims a worker mid-query."""
        self._conn.interrupt()

    def close(self) -> None:
        self._conn.close()

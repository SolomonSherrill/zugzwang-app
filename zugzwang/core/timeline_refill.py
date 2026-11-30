"""The tactical event record's background refill (TIMELINE-1 B; TIMELINE.md "Storage and refill").

The record uses no engine, so it runs on its own daemon thread with a read-only connection, a batch of runs at a time,
and hands each batch's rows to *post* (the sidecar's post_call: the app thread owns the writing connection and calls
Database.save_timeline). Asked again while it runs, it takes the new list after the current one; nothing it does waits
on the app thread, so the app never waits on it.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from pathlib import Path
from typing import Callable

from zugzwang.core import timeline as TL
from zugzwang.core.database import Database

logger = logging.getLogger(__name__)

#: Runs per batch: one batch's rows are written in one call on the app thread.
BATCH = 20
#: A pause between runs, so the dispatch thread gets the interpreter often while a long first refill runs.
YIELD_S = 0.002


class TimelineRefill:
    def __init__(self, db_path: Path, post: Callable[[Callable[[], None]], None],
                 on_rows: Callable[[list], None], on_done: Callable[[dict], None] | None = None) -> None:
        self._db_path = db_path
        self._post = post
        self._on_rows = on_rows
        self._on_done = on_done
        self._jobs: queue.Queue = queue.Queue()
        self._stopping = False
        self.running = False
        self._thread = threading.Thread(target=self._run, name="timeline", daemon=True)
        self._thread.start()

    def request(self, run_ids: list[int]) -> None:
        """Compute the record for these runs (newest first), in the background."""
        if run_ids:
            self._jobs.put(list(run_ids))

    def shutdown(self) -> None:
        self._stopping = True
        self._jobs.put(None)

    def _run(self) -> None:
        db: Database | None = None
        while True:
            todo = self._jobs.get()
            if todo is None or self._stopping:
                if db is not None:
                    db.close()
                return
            self.running = True
            stats = {"runs": len(todo), "computed": 0, "failed": 0, "t0": time.monotonic()}
            try:
                if db is None:
                    db = Database(self._db_path, read_only=True)
                for k in range(0, len(todo), BATCH):
                    if self._stopping:
                        break
                    rows = []
                    for run_id in todo[k:k + BATCH]:
                        try:
                            row = TL.row_for_run(db, run_id)
                        except Exception:
                            logger.exception("timeline for run %s not computed", run_id)
                            stats["failed"] += 1
                            continue
                        if row is not None:
                            rows.append(row)
                        time.sleep(YIELD_S)
                    stats["computed"] += len(rows)
                    if rows:
                        self._post(lambda r=rows: self._on_rows(r))
            except Exception:
                logger.exception("timeline refill failed")
            finally:
                self.running = False
            stats["seconds"] = round(time.monotonic() - stats.pop("t0"), 1)
            if self._on_done is not None:
                self._post(lambda st=dict(stats): self._on_done(st))

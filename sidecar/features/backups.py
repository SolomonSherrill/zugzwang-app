"""FIX-1 E4: the app's own backups (core/backups.py): what Settings shows, "Back up now", the backup before an update
installs, Restore, and the weekly backup a little after each start.

Part of the sidecar: sidecar/main.py dispatches to it.
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

from zugzwang.core import backups as B

from features import common

logger = logging.getLogger("__main__")

#: backing up reads the whole database: a thread of its own, then the reply
DEFERRED: frozenset[str] = frozenset({"backup_now", "backup_restore"})

#: the weekly check runs this long after the start, off the start's own work
WEEKLY_AFTER_S = 20.0


class BackupsMixin:
    """Server's methods for the app's backups, mixed into sidecar/main.py's Server."""

    _backup_lock = threading.Lock()

    def _backup_db(self) -> Path:
        return Path(self._db_path) if self._db_path else Path(os.environ.get("ZUGZWANG_DB", ""))

    def rpc_backup_status(self) -> dict:
        """The newest backup, every backup to restore from (newest first), how many of its own the app keeps, and the
        last restore's outcome."""
        return B.status(self._backup_db())

    def _in_thread(self, req_id, work) -> None:
        def run() -> None:
            try:
                with self._backup_lock:
                    out = work()
                common._reply(req_id, out)
            except Exception as exc:
                logger.exception("backup failed")
                common._reply_error(req_id, str(exc))
        threading.Thread(target=run, name="backup", daemon=True).start()

    def rpc_backup_now(self, req_id, kind: str = "manual") -> None:
        """Deferred: a verified backup now: "manual" (Back up now) or "update" (before an update installs)."""
        if kind not in ("manual", "update"):
            common._reply_error(req_id, f"unknown backup kind: {kind}")
            return
        db = self._backup_db()
        self._in_thread(req_id, lambda: {"backup": B.back_up(db, kind).as_dict(), **B.status(db)})

    def rpc_backup_restore(self, req_id, file: str) -> None:
        """Deferred: back up the current database, check the chosen backup, and name it for the next start. The app then
        restarts the backend (sidecar.stop, then a reload), whose start puts it in the database's place."""
        db = self._backup_db()
        self._in_thread(req_id, lambda: {"before": B.request_restore(db, file).as_dict(), "restart": True})

    def _start_weekly_backup(self) -> None:
        """A weekly backup when the app's newest is a week old or there is none, WEEKLY_AFTER_S after the start, on its
        own thread (the backup API reads a consistent snapshot beside the app's connection)."""
        db = self._backup_db()

        def run() -> None:
            try:
                with self._backup_lock:
                    if B.weekly_due(db):
                        b = B.back_up(db, "weekly")
                        logger.info("weekly backup: %s (%d bytes)", b.path.name, b.bytes)
            except Exception:
                logger.exception("weekly backup failed")   # never a reason to stop the app
        t = threading.Timer(WEEKLY_AFTER_S, run)
        t.daemon = True
        t.start()

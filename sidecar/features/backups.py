"""FIX-1 E4: the app's own backups (core/backups.py): what Settings shows, "Back up now", the backup before an update
installs, Restore, and the weekly backup a little after each start.

Part of the sidecar: sidecar/main.py dispatches to it.
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
import threading
from pathlib import Path

from zugzwang.core import backups as B
from zugzwang.core import library

from features import common

logger = logging.getLogger("__main__")

#: backing up reads the whole database: a thread of its own, then the reply
DEFERRED: frozenset[str] = frozenset({"backup_now", "backup_restore", "library_import"})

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
                common._reply_exception(req_id, exc)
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

    # ── WEB-1 D (WEB.md Y8): Import a library ────────────────────────────────────────────────────────────────

    def rpc_library_import(self, req_id, path: str) -> None:
        """Deferred: merge another Zugzwang library (a website's download, another computer's database or a backup) into this
        one: its games, its standard reviews and its Practice (`core/library.py`). This database is backed up first (kind
        "import"), and the chosen file is copied (never opened in place); the merge runs on this thread, where SQLite lives."""
        db = self._backup_db()
        src = Path(path)

        def prepare() -> None:
            try:
                if not src.is_file():
                    raise library.LibraryError("That file is not there any more.")
                try:
                    if db.exists() and src.resolve() == db.resolve():
                        raise library.LibraryError("That is the library this app is using.")
                except OSError:
                    pass
                tmp = Path(tempfile.mkdtemp(prefix="library-", dir=str(db.parent)))
                copy = tmp / "library.db"
                shutil.copyfile(src, copy)
                wal = src.with_name(src.name + "-wal")           # a live database's last writes
                if wal.is_file():
                    shutil.copyfile(wal, copy.with_name(copy.name + "-wal"))
                with self._backup_lock:
                    if db.exists():
                        B.back_up(db, "import")
            except Exception as exc:
                logger.exception("library import: not started")
                common._reply_exception(req_id, exc)
                return
            self.post_call(lambda: self._library_merge(req_id, copy, tmp))
        threading.Thread(target=prepare, name="library-import", daemon=True).start()

    def _library_merge(self, req_id, path, cleanup=None) -> None:
        try:
            out = library.import_library(self._db, str(path))
            out["sentence"] = library.summary(out)
            common._reply(req_id, out)
        except Exception as exc:
            logger.exception("library import failed")
            common._reply_exception(req_id, exc)
            return
        finally:
            if cleanup is not None:
                shutil.rmtree(cleanup, ignore_errors=True)
        self._after_library_import(out)

    def _after_library_import(self, out: dict) -> None:
        """What a sync's new games start: the refills (pattern facts, the coach's moments and overview) for the runs that came
        in, and an event the screens refresh on."""
        common._emit("library_imported", {k: v for k, v in out.items() if k != "sentence"})
        if out.get("reviews"):
            for start in ("_start_facts_refill", "_start_coach_refill"):
                try:
                    getattr(self, start)()
                except Exception:
                    logger.exception("%s after a library import not started", start)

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

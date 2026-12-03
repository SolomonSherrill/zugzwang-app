"""Insights: the aggregate over your games, built off the dispatch thread.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import queue
import sqlite3
import threading
from pathlib import Path

from zugzwang.core.database import Database
from zugzwang.core.insights import build_insights
from zugzwang.core.insights_cache import InsightsCache

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED = frozenset({'insights'})


class InsightsRunner:
    """Builds the Insights aggregate off the dispatch thread.

    build_insights() scans every analysed ply and takes ~11 s on a real
    database. Run inline it blocks the single request loop, so the whole app —
    board, navigation, every other RPC — stops responding for the duration.

    Replies are written straight from this thread; _send holds the stdout lock,
    so frames never interleave. The DB connection is opened here rather than
    shared: sqlite3 connections are check_same_thread=True.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._jobs: queue.Queue = queue.Queue()
        self._db: Database | None = None
        self._cache = InsightsCache.beside(db_path)
        self._generation = 0
        self._gen_lock = threading.Lock()
        self._stopping = False
        self.closed = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="insights", daemon=True,
        )
        self._thread.start()

    def submit(self, req_id, params: dict) -> None:
        with self._gen_lock:
            self._generation += 1
            gen = self._generation
        self._jobs.put((req_id, params, gen))

    def shutdown(self, timeout: float = 1.0) -> None:
        """Stop the worker and close its connection.

        The join timeout is what actually bounds exit: profiling shows the build
        is mostly Python rather than SQLite, so interrupt() usually
        lands between queries and does nothing. It is still worth calling for the
        case where we are inside a long scan. Past the timeout we give up and let
        the daemon thread die with the process — the connection is read-only, so
        abandoning it cannot lose or corrupt anything.
        """
        if self.closed.is_set():
            return
        self._stopping = True
        self._jobs.put((None, None, 0))
        db = self._db
        if db is not None:
            try:
                db.interrupt()
            except sqlite3.ProgrammingError:
                pass  # the worker closed it between the read and the call
        self._thread.join(timeout)

    def _stale(self, gen: int) -> bool:
        with self._gen_lock:
            return gen != self._generation

    def _run(self) -> None:
        try:
            while True:
                req_id, params, gen = self._jobs.get()
                if params is None:
                    return
                if self._stale(gen):
                    # A newer request landed while this one sat in the queue.
                    # Skip the build — but still reply, or the frontend's pending
                    # promise never settles.
                    common._reply(req_id, {"superseded": True})
                    continue
                self._build(req_id, params)
        finally:
            if self._db is not None:
                self._db.close()
                self._db = None
            self.closed.set()

    def _build(self, req_id, params: dict) -> None:
        try:
            if self._db is None:
                self._db = Database(self._db_path, read_only=True)
            db = self._db
            with db.snapshot():
                # FIX-B8 D (note 11): the payload is kept under a key of everything that changes it
                # (core/insights_cache.py), so opening Insights again, or after a restart, does not rebuild it.
                result = self._cache.get_or_build(db, params, lambda: build_insights(db, **params))
        except Exception as exc:
            if self._stopping:
                return  # interrupted by shutdown; nobody is listening
            logger.exception("insights build failed")
            common._reply_error(req_id, str(exc))
            return
        common._reply(req_id, result)


class InsightsMixin:
    """Insights: Server's methods for it, mixed into sidecar/main.py's Server."""

    # ── insights ──────────────────────────────────────────────────────────────

    def rpc_insights(
        self,
        req_id,
        color: str = "all",
        speeds: list[str] | None = None,
        since: str | None = None,
        rated: str = "all",
        include_local: bool = False,
        view: str = "full",
    ) -> None:
        """Deferred: hands off to InsightsRunner, which replies when done. *view* "v2" is the
        redesigned screen's payload (core/insights_v2.py, UI-BUILD-2 C)."""
        self._insights.submit(
            req_id,
            {
                "color": color,
                "speeds": speeds,
                "since": since,
                "rated": rated,
                "include_local": include_local,
                "view": "v2" if view == "v2" else "full",
            },
        )

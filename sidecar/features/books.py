"""Opening books and the relabel on update: the books' state, a switch (and the once-per-install switch to the
default), and what follows a relabel.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from pathlib import Path

import zugzwang.config as C
from zugzwang.core.openings import OpeningsBook

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


class RelabelRunner:
    """Relabel on update (BETA item 5): on open, runs an older classifier labelled are
    relabelled from their stored rows (`core/relabel.py`) on this thread, after a verified
    backup, with `relabel_progress` / `relabel_done` / `relabel_error` events. Its own
    connection, one transaction per run, so the app stays usable while it works.

    Only in the packaged app, or with `ZUGZWANG_AUTO_RELABEL=1`: the owner's database is
    relabelled by hand with the stage-6 tool and its approval checks, so a dev run only
    reports stale runs (state `manual`) and changes nothing."""

    def __init__(self, on_done=None) -> None:
        self._on_done = on_done  # called (on this thread) once a relabel has finished
        self.state = "idle"     # idle | manual | running | done | error
        self.done = 0
        self.total = 0
        self.result: dict | None = None
        self.error: str | None = None
        self._cancel = False
        self._thread: threading.Thread | None = None

    @staticmethod
    def enabled() -> bool:
        return C.FROZEN or os.environ.get("ZUGZWANG_AUTO_RELABEL") == "1"

    def check(self, db_path: Path) -> None:
        from zugzwang.core import relabel
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            stale = relabel.stale_run_ids(con)
        finally:
            con.close()
        if not stale:
            return
        self.total = len(stale)
        if not self.enabled():
            self.state = "manual"
            logger.warning("%d complete runs carry an older classifier version; relabel "
                           "them with review/baselines/cls_v3_relabel.py (auto-relabel is "
                           "for the packaged app)", len(stale))
            return
        self.state = "running"
        common._emit("relabel_progress", {"done": 0, "total": self.total, "phase": "backup"})
        self._thread = threading.Thread(target=self._run, args=(db_path,),
                                        name="relabel", daemon=True)
        self._thread.start()

    def _run(self, db_path: Path) -> None:
        from zugzwang.core import relabel
        t0 = time.monotonic()

        def progress(i: int, n: int) -> None:
            self.done, self.total = i, n
            if i == n or i % 10 == 0:
                common._emit("relabel_progress", {"done": i, "total": n, "phase": "relabel"})

        try:
            out = relabel.relabel_stale(db_path, progress=progress,
                                        cancelled=lambda: self._cancel)
        except Exception as exc:
            logger.exception("relabel on update failed")
            self.state, self.error = "error", str(exc)
            common._emit("relabel_error", {"message": str(exc)})
            return
        out["seconds"] = round(time.monotonic() - t0, 1)
        self.result = out
        self.state = "done" if out["integrity"] == "ok" and not out["unstamped"] else "error"
        if self.state == "error":
            self.error = (f"relabel incomplete: integrity {out['integrity']}, "
                          f"{out['unstamped']} runs left")
        logger.info("relabel on update: %s", out)
        common._emit("relabel_done" if self.state == "done" else "relabel_error",
              {**out, "message": self.error})
        if self._on_done is not None:
            self._on_done()     # R6-REFILL: the relabel made the runs' facts stale

    def status(self) -> dict:
        return {"state": self.state, "done": self.done, "total": self.total,
                "result": self.result, "error": self.error}

    def shutdown(self) -> None:
        self._cancel = True
        if self._thread is not None:
            self._thread.join(timeout=10)


class BookRunner:
    """BOOK-DL (owner ruling D, 2026-11-19): one opening-book job at a time on its own thread —
    download and verify (`books.download`), a verified backup, the book recorded as in use, the
    book relabel from stored rows (`books.relabel_for_book`, W20's rule, no engine) — with
    `book_progress` events ({id, phase: download | backup | relabel, done, total}), then
    `book_done` or `book_error`. A failed or cancelled download leaves the book in use; a
    failed backup writes nothing. The book is recorded with `relabelled: false` before the
    relabel and true after, so an interrupted switch resumes on the next open (`resume`)."""

    def __init__(self, post_call) -> None:
        self._post = post_call
        self._cancel = False
        self._thread: threading.Thread | None = None
        self.job: dict | None = None        # {"id", "phase", "done", "total"}
        self.last: dict | None = None       # the last job's outcome

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def relabelling(self) -> bool:
        return self.running() and bool(self.job) and self.job["phase"] in ("backup", "relabel")

    def start(self, book_id: str, db_path: Path, on_switched) -> None:
        from zugzwang.core import books
        books.spec(book_id)                 # unknown id: raise before any thread
        if self.running():
            raise RuntimeError("An opening book is already being installed.")
        self._cancel = False
        self.job = {"id": book_id, "phase": "download", "done": 0, "total": 0}
        self._thread = threading.Thread(target=self._run, args=(book_id, db_path, on_switched),
                                        name="book", daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._cancel = True

    def _phase(self, phase: str, done: int, total: int) -> None:
        assert self.job is not None
        self.job.update(phase=phase, done=done, total=total)
        common._emit("book_progress", dict(self.job))

    def _run(self, book_id: str, db_path: Path, on_switched) -> None:
        from zugzwang.core import books, relabel
        t0 = time.monotonic()
        b = books.spec(book_id)
        last_pct = {"v": -1}

        def dl_progress(got: int, total: int) -> None:
            pct = got * 100 // total
            if pct != last_pct["v"]:
                last_pct["v"] = pct
                self._phase("download", got, total)

        try:
            path = books.download(b, progress=dl_progress, cancelled=lambda: self._cancel)
            self._phase("backup", 0, 1)
            backup = relabel.backup_database(db_path, db_path.parent / "backups",
                                             f"pre-book-{b.id}")
            logger.info("opening book %s: backup %s", b.id, backup)
            books.set_active(b.id, relabelled=False)
            out = books.relabel_for_book(
                db_path, path, write=True,
                progress=lambda i, n: (i == n or i % 25 == 0) and self._phase("relabel", i, n))
            books.set_active(b.id, relabelled=True)
        except Exception as exc:
            logger.exception("opening book %s failed", book_id)
            self.last = {"id": book_id, "ok": False, "message": str(exc)}
            self.job = None
            common._emit("book_error", {"id": book_id, "message": str(exc)})
            return
        out.update(id=b.id, ok=True, backup=str(backup),
                   seconds=round(time.monotonic() - t0, 1))
        logger.info("opening book %s in use: %s", b.id,
                    {k: v for k, v in out.items() if k != "relabelledRuns"})
        self.last = {k: v for k, v in out.items() if k != "relabelledRuns"}
        self.job = None
        self._post(lambda: on_switched(out))

    def status(self) -> dict:
        from zugzwang.core import books
        st = books.active_state()
        return {
            "books": [{"id": b.id, "label": b.label, "minGames": b.min_games, "bytes": b.bytes,
                       "sha256": b.sha256, "url": b.url, "default": b.default,
                       "trainer": b.trainer, "note": b.note,
                       "installed": books.installed(b),
                       "active": bool(st and st["id"] == b.id)} for b in books.MANIFEST],
            "active": st["id"] if st else None,
            # the book the opening trainer reads (OPEN-1): the book in use, or, when that is the
            # elite book, the trainer book that was in use before it
            "trainerId": (t.id if (t := books.trainer_spec()) else None),
            "defaultId": books.DEFAULT_ID,
            "job": dict(self.job) if self.job else None,
            "last": self.last,
        }

    def shutdown(self) -> None:
        self._cancel = True


class BooksMixin:
    """Opening books and the relabel on update: Server's methods for it, mixed into sidecar/main.py's Server."""

    #: BOOK1 (FIX-B10): the once-per-install switch to the default book, asked for by the webview
    #: (`book_default`) and started when nothing it would race is running; class defaults as well, for a
    #: Server built without __init__ (the tests' object.__new__)
    _default_wanted = False

    _default_timer: threading.Timer | None = None

    #: BOOK2 (FIX-B10): a book switch to resume, waiting for the relabel on update to finish
    _book_resume_pending = False

    #: seconds between tries of a default switch that had to wait (a sync, an analysis, a relabel)
    DEFAULT_RETRY_S = 15.0

    def _after_relabel(self) -> None:
        """A relabel on open finished (RelabelRunner, posted here): the pattern facts it made stale, then the brilliant
        backfill of the runs now at this classifier version; then a book switch that waited for it (BOOK2: a
        resume, or the default switch). App thread."""
        try:
            self._resume_book_switch()
            self._try_default_switch()
        except Exception:
            logger.exception("opening book switch after the relabel not started")
        self._start_facts_refill()
        try:
            self._start_coach_refill()            # FIX-B11 B (W32): the runs whose coach inputs the relabel changed
        except Exception:
            logger.exception("coach refill not started")
        try:
            self._start_brilliant_backfill()
        except Exception:
            logger.exception("brilliant backfill not started")

    def _book_switched(self, out: dict) -> None:
        """A book switch finished (BookRunner, posted to the app thread): load the new book,
        drop the trainer's coverage index (it is per book; the lobby rebuilds it), and refill
        the pattern facts of every run whose labels changed."""
        old, old_trainer = self._openings, self._trainer_openings
        old_trainer_path = self._trainer_path
        self._openings = OpeningsBook()
        self._load_trainer_book()
        for o in {id(x): x for x in (old, old_trainer) if x is not None}.values():
            o.close()
        # The coverage index is per trainer book: dropped only when the trainer's book changed
        # (switching to the elite book leaves the trainer's lines as they were, OPEN-1).
        if self._db is not None and self._trainer_path != old_trainer_path:
            self._db._conn.execute("DELETE FROM opening_book_coverage")
            self._db._conn.commit()
        self._facts_dirty.update(out.get("relabelledRuns", []))
        self._refill_dirty_facts()
        try:
            self._start_coach_refill()            # FIX-B11 B (W32): the runs whose book flags the relabel changed
        except Exception:
            logger.exception("coach refill not started")
        common._emit("book_done", {k: v for k, v in out.items() if k != "relabelledRuns"})

    def _refuse_during_book_relabel(self) -> None:
        books_runner = getattr(self, "_books", None)    # absent on a bare Server (tests)
        if books_runner is not None and books_runner.relabelling():
            raise RuntimeError("The opening book is being switched; analysis can start when "
                               "it has finished.")

    def _resume_book_switch(self) -> None:
        """BOOK-DL: resume a book switch the app closed during (`active.json` `relabelled: false`), unless the
        relabel on update is running: then `_after_relabel` calls this again (BOOK2). App thread."""
        if not self._book_resume_pending:
            return
        from zugzwang.core import books
        if self._relabel.state == "running" or self._books.running():
            return
        self._book_resume_pending = False
        st = books.active_state()
        if st and not st.get("relabelled", True):
            logger.info("opening book %s: resuming its relabel", st["id"])
            self._books.start(st["id"], self._db_path, self._switch_done_callback(st["id"]))

    def _switch_done_callback(self, book_id: str):
        """What a finished switch to *book_id* calls: the default's also records it as done (BOOK1)."""
        from zugzwang.core import books
        if book_id != books.DEFAULT_ID:
            return self._book_switched

        def done(out: dict) -> None:
            books.mark_default_switched()
            self._book_switched(out)
        return done

    def _book_switch_blocked(self) -> str | None:
        """Why an automatic book switch must wait, or None (BOOK1, BOOK2): another book job, the relabel on
        update, a sync, or a game analysis (a run analysed during the relabel would keep the old book's
        flags). App thread."""
        if self._books.running():
            return "book"
        if self._relabel.state == "running":
            return "relabel"
        if self._sync.running() or self._analysis.games_pending:
            return "analysis"
        return None

    def rpc_book_default(self) -> dict:
        """BOOK1 (FIX-B10, owner 2026-11-28): put this install on the default book (the elite book) once,
        through the switch as built (download, a verified backup, the relabel); asked for by the webview
        at every start. Waits, retrying every `DEFAULT_RETRY_S`, while a relabel, a sync or an analysis
        runs. Done once: a book picked in Settings afterwards stays."""
        from zugzwang.core import books
        if not books.default_switch_needed():
            return {"started": False, "done": True, "id": books.DEFAULT_ID}
        self._default_wanted = True
        return self._try_default_switch()

    def _try_default_switch(self) -> dict:
        """App thread: start the default switch if it is wanted and nothing blocks it, else try later."""
        from zugzwang.core import books
        if not self._default_wanted:
            return {"started": False}
        if not books.default_switch_needed():
            self._default_wanted = False
            return {"started": False, "done": True, "id": books.DEFAULT_ID}
        why = self._book_switch_blocked()
        if why is None:
            self._default_wanted = False
            logger.info("opening book: switching this install to the default, %s", books.DEFAULT_ID)
            self._books.start(books.DEFAULT_ID, self._db_path, self._switch_done_callback(books.DEFAULT_ID))
            return {"started": True, "id": books.DEFAULT_ID}
        t = self._default_timer
        if t is None or not t.is_alive():
            t = threading.Timer(self.DEFAULT_RETRY_S, lambda: self.post_call(self._try_default_switch))
            t.daemon = True
            t.start()
            self._default_timer = t
        return {"started": False, "waiting": why, "id": books.DEFAULT_ID}

    # ── opening books (BOOK-DL) ──────────────────────────────────────────────

    def rpc_books_status(self) -> dict:
        """The three books, which are downloaded, which is in use, and any job in flight."""
        return self._books.status()

    def rpc_book_use(self, id: str) -> dict:
        """Download (if needed), verify and switch to book *id*: a verified backup, then the
        book relabel. Only on the user's click; refused while games are being analysed."""
        from zugzwang.core import books
        st = books.active_state()
        if st and st["id"] == id and st.get("relabelled", True):
            return {"started": False, "active": id}
        if self._sync.running() or self._analysis.games_pending:
            raise RuntimeError("Games are being analysed; switch the book when that has finished.")
        if self._relabel.state == "running":
            raise RuntimeError("Labels are being updated; switch the book when that has finished.")
        if self._trainer_book.running() and self._trainer_book.job and self._trainer_book.job["id"] == id:
            raise RuntimeError("This book is being downloaded for the opening trainer; use it when that "
                               "has finished.")
        self._books.start(id, self._db_path, self._switch_done_callback(id))
        return {"started": True, "id": id}

    def rpc_book_cancel(self) -> dict:
        """Cancels a download (the book in use stays). A relabel, once started, runs to the end."""
        if self._books.job and self._books.job["phase"] == "download":
            self._books.cancel()
            return {"cancelled": True}
        return {"cancelled": False}

    def rpc_relabel_status(self) -> dict:
        """Relabel on update (BETA item 5): idle | manual | running | done | error."""
        return self._relabel.status()

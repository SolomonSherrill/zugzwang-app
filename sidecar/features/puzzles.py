"""Puzzles: the Lichess file's import and update, the rating, the next puzzles, attempts, sessions, the summary and the
leaderboard.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import zugzwang.config as C
from zugzwang.core import home_summary as HS, puzzle_summary as PS
from zugzwang.core.puzzle_core import (
    alternate_final_mates, download_lichess_puzzles, glicko2_update, import_puzzles_file, lichess_file_info,
    PuzzleFileError,
)

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED = frozenset({'puzzle_check_update'})


class PuzzleImportRunner:
    """A puzzle import on a plain thread, with its own SQLite connection: a download from Lichess
    (FIX-B6 B, PZ1) or a file the user picked (.csv or Lichess's .zst). Progress events go straight
    to stdout; the end is marshalled to the app thread. The new set is swapped in only at the end,
    so a cancelled or failed import leaves the previous one usable."""

    def __init__(self, post_call, install=None) -> None:
        self._post = post_call
        # Moves the finished puzzle file over the set in use (COACH-1 F); the app's does it on the
        # app thread, where the connection that attaches the file lives. None: moved directly.
        self._install = install
        self._cancel = False
        self._thread: threading.Thread | None = None
        self.kind: str | None = None
        # COACH-2 D (the sync's race, ruling CB2, found here too): the end is announced (done posted, or
        # cancelled / error emitted) while the thread still lives; running() is false from then on, so the
        # lobby's status check on puzzle_import_done never reads importing: true. Every run has an id.
        self.run_id = 0
        self._ended_run = 0
        self.last_progress: dict | None = None

    def running(self) -> bool:
        return (self._thread is not None and self._thread.is_alive()
                and self._ended_run != self.run_id)

    def _over(self) -> None:
        self._ended_run = self.run_id

    def start(self, csv_path: Path, db_path: Path, on_done) -> None:
        self._start("file", lambda cancelled: import_puzzles_file(
            csv_path, db_path, cancelled, install=self._install), on_done)

    def start_download(self, db_path: Path, on_done, url: str | None = None, open_fn=None) -> None:
        self._start("lichess", lambda cancelled: download_lichess_puzzles(
            db_path, cancelled, open_fn=open_fn, url=url, install=self._install), on_done)

    def _start(self, kind: str, events, on_done) -> None:
        if self.running():
            raise RuntimeError("A puzzle import is already running.")
        self._cancel = False
        self.kind = kind
        self.run_id += 1
        self.last_progress = None
        self._thread = threading.Thread(
            target=self._run, args=(kind, events, on_done), name="puzzle-import", daemon=True,
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel = True

    def _run(self, kind: str, events, on_done) -> None:
        last = 0.0
        try:
            for event in events(lambda: self._cancel):
                what = event[0]
                if what == "progress":
                    now = time.monotonic()
                    if now - last >= 0.25:  # at most four a second: a batch can take 10 ms
                        last = now
                        self.last_progress = {"kind": kind, "bytes": event[1], "totalBytes": event[2],
                                              "imported": event[3], "run": self.run_id}
                        common._emit("puzzle_import_progress", dict(self.last_progress))
                elif what == "finishing":
                    common._emit("puzzle_import_finishing", {"kind": kind, "imported": event[1]})
                elif what == "done":
                    self._over()
                    self._post(lambda stats=event[1]: on_done(stats))
                elif what == "cancelled":
                    self._over()
                    common._emit("puzzle_import_cancelled", {"kind": kind, "run": self.run_id})
                elif what == "error":
                    self._over()
                    common._emit("puzzle_import_error", {"kind": kind, "message": event[1], "run": self.run_id})
        except PuzzleFileError as exc:
            self._over()
            common._emit("puzzle_import_error", {"kind": kind, "message": str(exc), "run": self.run_id})
        except Exception as exc:
            logger.exception("puzzle import failed")
            reason = getattr(exc, "reason", None) or exc
            what = "The download stopped" if kind == "lichess" else "The import stopped"
            self._over()
            common._emit("puzzle_import_error", {"kind": kind, "message": f"{what}: {reason}.", "run": self.run_id})
        finally:
            self._over()


class PuzzlesMixin:
    """Puzzles: Server's methods for it, mixed into sidecar/main.py's Server."""

    def _install_puzzles_file(self, new_file: Path, _target: Path) -> None:
        """An import's last step, from its thread (COACH-1 F): the app thread's connection detaches
        the puzzle file, the new one replaces it, and it is attached again; the import waits."""
        done = threading.Event()
        failed: list[BaseException] = []

        def run() -> None:
            try:
                self._db.replace_puzzles_file(new_file)
            except BaseException as exc:  # noqa: BLE001 — handed back to the import's thread
                failed.append(exc)
            finally:
                done.set()

        self.post_call(run)
        if not done.wait(600):
            raise RuntimeError("The app did not swap the new puzzle set in.")
        if failed:
            raise failed[0]

    # ── puzzles ───────────────────────────────────────────────────────────────

    def rpc_puzzle_status(self) -> dict:
        """The lobby's state, and the copy you have (FIX-B6 B): its count from the import, its
        date from Lichess's file (the Last-Modified it was served with); a file import has no
        publication date, only the day it was imported."""
        rating, rd, _vol = self._db.get_puzzle_rating()
        conn = self._db._conn
        count_row = conn.execute("SELECT count(*) FROM puzzles").fetchone()
        meta = dict(conn.execute(
            "SELECT key, value FROM meta WHERE key IN ('puzzles_source', 'puzzles_source_date',"
            " 'puzzles_imported_at', 'puzzles_source_bytes')").fetchall())
        return {
            "imported": self._db.puzzles_imported(),
            "count": count_row[0] if count_row else 0,
            "importing": self._importer.running(),
            "importKind": self._importer.kind if self._importer.running() else None,
            "importRun": self._importer.run_id,
            "source": meta.get("puzzles_source") or None,
            "sourceDate": meta.get("puzzles_source_date") or None,
            "importedAt": meta.get("puzzles_imported_at") or None,
            "rating": rating,
            "rd": rd,
            "csvPath": str(C.PUZZLE_CSV_PATH),
            "csvExists": C.PUZZLE_CSV_PATH.exists(),
        }

    def rpc_import_puzzles(self, csv_path: str | None = None) -> dict:
        """Import a puzzle file the user picked, for offline use: the CSV, or Lichess's .zst as
        downloaded (decompressed as it is read). Checked here, on the request, so a missing file
        is an answer to the click rather than an error event later."""
        path = Path(csv_path).expanduser() if csv_path else C.PUZZLE_CSV_PATH
        if not path.exists():
            raise RuntimeError(f"No such file: {path}")
        self._importer.start(path, self._db_path, self._on_import_done)
        return {"started": True}

    def rpc_download_puzzles(self) -> dict:
        """Download Lichess's puzzle file and import it as it arrives (FIX-B6 B, PZ1)."""
        self._importer.start_download(self._db_path, self._on_import_done)
        return {"started": True}

    def rpc_puzzle_check_update(self, req_id) -> None:
        """"Check for new puzzles": what Lichess serves now (a HEAD request), against the copy you
        have. Deferred (a thread), so the dispatch loop never waits on the network. Replies
        {date, bytes, newer}: newer is true when the copy came from a file, or Lichess's file is
        not the one imported (its ETag or date differs)."""
        conn = self._db._conn
        meta = dict(conn.execute(
            "SELECT key, value FROM meta WHERE key IN ('puzzles_source', 'puzzles_source_date',"
            " 'puzzles_source_etag')").fetchall())

        def run() -> None:
            try:
                info = lichess_file_info()
            except Exception as exc:
                logger.warning("puzzle update check failed: %s", exc)
                common._reply_error(req_id, f"Lichess could not be reached: {getattr(exc, 'reason', None) or exc}.")
                return
            have_etag = meta.get("puzzles_source_etag") or ""
            have_date = meta.get("puzzles_source_date") or ""
            newer = (meta.get("puzzles_source") != "lichess"
                     or (bool(info["etag"]) and info["etag"] != have_etag)
                     or (bool(info["date"]) and info["date"] > have_date))
            common._reply(req_id, {"date": info["date"] or None, "bytes": info["bytes"], "newer": newer})

        threading.Thread(target=run, name="puzzle-check", daemon=True).start()

    def rpc_cancel_puzzle_import(self) -> dict:
        self._importer.cancel()
        return {"ok": True}

    def _on_import_done(self, stats: dict) -> None:
        """App thread: the import wrote its meta inside the swap; tell the webview."""
        logger.info("puzzle import done: %s", stats)
        common._emit("puzzle_import_done", {"count": stats["count"], "added": stats["added"],
                                     "removed": stats["removed"],
                                     "removedAttempted": stats["removed_attempted"],
                                     "run": self._importer.run_id})

    def rpc_get_puzzle_rating(self) -> dict:
        rating, rd, volatility = self._db.get_puzzle_rating()
        return {"rating": rating, "rd": rd, "volatility": volatility}

    def rpc_next_puzzles(self, target_rating: float, rating_range: int,
                         themes: list[str] | None = None, limit: int = 10) -> dict:
        records = self._db.select_puzzles(
            user_rating=target_rating,
            rating_range=rating_range,
            themes=themes if themes else None,
            limit=limit,
        )
        return {"puzzles": [
            {
                "id": p.id,
                "fen": p.fen,
                "movesUci": p.moves_uci,
                "rating": p.rating,
                "ratingDeviation": p.rating_deviation,
                "themes": p.themes,
                # Precomputed here, not in Svelte: deciding what mates is chess
                # knowledge, and the replay it needs is cheap at fetch time (one
                # pass over a handful of puzzles) where the frontend would need a
                # full move generator to answer the same question per move.
                "finalMates": alternate_final_mates(p.fen, p.moves_uci),
            }
            for p in records
        ]}

    def rpc_rate_puzzle(self, puzzle_rating: int, puzzle_rd: int, outcome: float) -> dict:
        """Apply the Glicko-2 update for one puzzle result (the rating math
        stays in the Python core)."""
        r, rd, v = self._db.get_puzzle_rating()
        nr, nrd, nv = glicko2_update(r, rd, v, puzzle_rating, puzzle_rd, outcome)
        self._db.save_puzzle_rating(nr, nrd, nv)
        return {"before": r, "rating": nr, "rd": nrd}

    def rpc_save_puzzle_attempt(self, *, puzzle_id: str, session_id: int | None,
                                mode: str, solved: bool, failed: bool,
                                used_hint: bool, gave_up: bool,
                                solve_time_s: float | None,
                                rating_before: float | None,
                                rating_after: float | None) -> dict:
        attempt_id = self._db.save_puzzle_attempt(
            puzzle_id=puzzle_id, session_id=session_id, mode=mode,
            solved=solved, failed=failed, used_hint=used_hint, gave_up=gave_up,
            solve_time_s=solve_time_s,
            rating_before=rating_before, rating_after=rating_after,
        )
        return {"attemptId": attempt_id}

    def rpc_start_puzzle_session(self, mode: str, time_limit_s: int | None = None) -> dict:
        return {"sessionId": self._db.save_puzzle_session(mode=mode, time_limit_s=time_limit_s)}

    def rpc_update_puzzle_session(self, session_id: int, score: int,
                                  peak_rating: int | None = None) -> dict:
        self._db.update_puzzle_session(session_id, score=score, peak_rating=peak_rating)
        return {"ok": True}

    def rpc_puzzle_summary(self, now: str | None = None) -> dict:
        """Read-only figures for the redesigned Puzzles lobby (UI-BUILD-2 E2;
        core/puzzle_summary.py): the rating row (Home's), solved of tries, Rush and Survival
        bests, recent sessions. *now* (ISO) is for tests; the app sends none."""
        t = HS.parse_time(now) if now else None
        when = t or datetime.now(timezone.utc)
        conn = self._db._conn
        attempts = conn.execute(
            """SELECT id, session_id, mode, attempted_at, solved, failed, rating_before,
                      rating_after FROM puzzle_attempts""").fetchall()
        sessions = conn.execute(
            """SELECT id, mode, started_at, ended_at, time_limit_s, score
               FROM puzzle_sessions""").fetchall()
        cur = conn.execute("SELECT rating FROM puzzle_rating WHERE id = 1").fetchone()
        return PS.summarize([tuple(a) for a in attempts], [tuple(s) for s in sessions],
                            float(cur[0]) if cur else None, when)

    def rpc_count_theme_puzzles(self, themes: list[str], rating_range: int) -> dict:
        rating, _rd, _v = self._db.get_puzzle_rating()
        return {"count": self._db.count_puzzles_for_themes(themes, rating, rating_range)}

    def rpc_puzzle_leaderboard(self, mode: str, time_limit_s: int | None = None,
                               limit: int = 10) -> dict:
        entries, new_rank = self._db.get_leaderboard(mode, time_limit_s, limit)
        return {
            "entries": [{"score": s, "date": d} for s, d in entries],
            "newRank": new_rank,
        }

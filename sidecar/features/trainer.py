"""The opening trainer: its book, the lobby, an opening's lines and progress, the schedule and the review queue, book
moves and replies, the engine's check of a line and the background check.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import chess.pgn

import zugzwang.config as C
from zugzwang.core.engine_locator import find_stockfish
from zugzwang.core.openings import OpeningsBook
from zugzwang.core.trainer import (
    accepted_book_moves, has_coverage, top_book_reply, uniform_random_reply, weighted_random_reply,
)

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


class CoverageRunner:
    """The lobby's _CoverageWorker on a plain thread: probes the Polyglot book
    for every ECO entry × color and writes results on its own connection."""

    def __init__(self, post_call) -> None:
        self._post = post_call
        self._cancel = False
        self._thread: threading.Thread | None = None

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, entries: list, db_path: Path, book_path: Path, on_done) -> None:
        if self.running():
            return
        self._cancel = False
        self._thread = threading.Thread(
            target=self._run, args=(entries, db_path, book_path, on_done),
            name="coverage", daemon=True,
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel = True

    def _run(self, entries: list, db_path: Path, book_path: Path, on_done) -> None:
        import sqlite3

        import chess.polyglot

        try:
            conn = sqlite3.connect(str(db_path))
            reader = chess.polyglot.open_reader(str(book_path))
            batch: list[tuple] = []
            total = len(entries) * 2
            done = 0
            for eco, name, fen, _pgn in entries:
                if self._cancel:
                    break
                try:
                    board = chess.Board(fen)
                except Exception:
                    done += 2
                    continue
                for color_str, chess_color in (("white", chess.WHITE), ("black", chess.BLACK)):
                    batch.append((eco, name, color_str, int(has_coverage(reader, board, chess_color))))
                    done += 1
                if len(batch) >= 200:
                    conn.executemany(
                        "INSERT OR REPLACE INTO opening_book_coverage"
                        " (eco, name, color, has_moves) VALUES (?,?,?,?)",
                        batch,
                    )
                    conn.commit()
                    batch = []
                    common._emit("trainer_index_progress", {"done": done, "total": total})
            if batch and not self._cancel:
                conn.executemany(
                    "INSERT OR REPLACE INTO opening_book_coverage"
                    " (eco, name, color, has_moves) VALUES (?,?,?,?)",
                    batch,
                )
                conn.commit()
            reader.close()
            conn.close()
            if not self._cancel:
                self._post(on_done)
        except Exception as exc:
            logger.exception("coverage indexing failed")
            common._emit("trainer_index_error", {"message": str(exc)})


class TrainerBookRunner:
    """BOOK1 (FIX-B10, owner 2026-11-28): the opening trainer's book (the Standard book,
    `books.TRAINER_DEFAULT_ID`) downloaded the first time the trainer opens without one, on its own
    thread, with `trainer_book_progress` events ({id, done, total}), then `trainer_book_done` ({id})
    once the app thread has loaded it, or `trainer_book_error` ({id, message}), or `trainer_book_cancelled` ({id})
    after `cancel` (CHECK-1 C: Openings' Cancel). Download and verify
    only (`books.download`): Review's book and every label stay as they are."""

    def __init__(self, post_call) -> None:
        self._post = post_call
        self._stop = threading.Event()      # the current job's cancel (each job has its own)
        self._thread: threading.Thread | None = None
        self.job: dict | None = None        # {"id", "done", "total"}

    def running(self) -> bool:
        """A download under way and not cancelled. A cancelled one whose thread is still opening its connection
        (it sees the cancel only between chunks) does not count: a new start begins its own job beside it."""
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def start(self, book_id: str, on_done) -> None:
        from zugzwang.core import books
        books.spec(book_id)
        if self.running():
            return
        stop = self._stop = threading.Event()
        self.job = {"id": book_id, "done": 0, "total": 0}
        self._thread = threading.Thread(target=self._run, args=(book_id, on_done, stop),
                                        name="trainer-book", daemon=True)
        self._thread.start()

    def _run(self, book_id: str, on_done, stop: threading.Event) -> None:
        from zugzwang.core import books
        b = books.spec(book_id)
        last = {"pct": -1}

        def progress(got: int, total: int) -> None:
            pct = got * 100 // total
            if pct != last["pct"] and not stop.is_set():
                last["pct"] = pct
                self.job = {"id": b.id, "done": got, "total": total}
                common._emit("trainer_book_progress", dict(self.job))

        try:
            books.download(b, progress=progress, cancelled=stop.is_set)
        except books.Cancelled:
            logger.info("the opening trainer's book %s: download stopped after its cancel", book_id)
            return
        except Exception as exc:
            if stop.is_set():       # cancelled while connecting: the cancel was said already, the failure is not news
                logger.info("the opening trainer's book %s: cancelled, then failed: %s", book_id, exc)
                return
            logger.exception("the opening trainer's book %s failed", book_id)
            self.job = None
            common._emit("trainer_book_error", {"id": book_id, "message": str(exc)})
            return
        logger.info("the opening trainer's book %s installed", b.id)
        if not stop.is_set():
            self.job = None
        self._post(lambda: on_done(b.id))   # verified and in place, even when a cancel came after its last chunk

    def cancel(self) -> bool:
        """CHECK-1 C: Openings' Cancel. Says so at once (`trainer_book_cancelled`), whatever the download is doing: one
        still opening its connection sees the cancel only when it gets a chunk, and then stops without a word."""
        if not self.running():
            return False
        self._stop.set()
        bid = (self.job or {}).get("id")
        self.job = None
        logger.info("the opening trainer's book %s: download cancelled", bid)
        common._emit("trainer_book_cancelled", {"id": bid})
        return True

    def shutdown(self) -> None:
        self._stop.set()


class TrainerMixin:
    """The opening trainer: Server's methods for it, mixed into sidecar/main.py's Server."""

    def rpc_trainer_book_install(self) -> dict:
        """BOOK1 (FIX-B10): the opening trainer's first open with no trainer book downloads the Standard book
        (`books.TRAINER_DEFAULT_ID`), with `trainer_book_progress` events; Review's book is not touched."""
        from zugzwang.core import books
        t = books.trainer_spec()
        if t is not None:
            if books.book_path(t) != self._trainer_path:     # installed some other way: load it now
                self._trainer_book_installed(t.id)
            return {"started": False, "installed": True}
        tid = books.TRAINER_DEFAULT_ID
        job = self._books.job
        if self._books.running() and job and job["id"] == tid:
            raise RuntimeError("The Standard book is being downloaded in Settings; the trainer opens "
                               "when it has finished.")
        self._trainer_book.start(tid, self._trainer_book_installed)
        return {"started": True, "id": tid}

    def rpc_trainer_book_cancel(self) -> dict:
        """CHECK-1 C: stops the trainer's book download (Openings' Cancel); `trainer_book_cancelled` ({id}) follows,
        and nothing is installed. {"cancelled": False} when none is running."""
        return {"cancelled": self._trainer_book.cancel()}

    def _trainer_book_installed(self, book_id: str) -> None:
        """The trainer's book landed (TrainerBookRunner, posted here): load it, drop the coverage index if
        the trainer's book changed (the lobby rebuilds it). App thread."""
        old, old_path = getattr(self, "_trainer_openings", None), self._trainer_path
        self._load_trainer_book()
        if old is not None and old is not self._openings and old is not self._trainer_openings:
            old.close()
        if self._db is not None and self._trainer_path != old_path:
            self._db._conn.execute("DELETE FROM opening_book_coverage")
            self._db._conn.commit()
        common._emit("trainer_book_done", {"id": book_id})

    _trainer_path: Path | None = None

    @property
    def _trainer_ob(self) -> OpeningsBook | None:
        """The trainer's book, or `_openings` where none was loaded apart (a bare Server in tests)."""
        t = getattr(self, "_trainer_openings", None)
        return t if t is not None else getattr(self, "_openings", None)

    def _load_trainer_book(self) -> None:
        """The trainer's book (OPEN-1, `books.trainer_spec`): shares `_openings` when it is the
        book in use, else its own reader. With no trainer book installed the trainer has no book, even
        while Review reads the elite book (CHECK-1 C: it shared Review's elite reader, so Openings said
        a book was there, never offered the Standard book's download, and its index then failed with
        "Settings → Opening book")."""
        from zugzwang.core import books
        path = books.trainer_book_path()
        self._trainer_path = path
        review = getattr(self, "_openings", None)
        if path is not None and path == books.active_book_path():
            self._trainer_openings = review
        elif path is None and getattr(review, "has_book", False):
            self._trainer_openings = OpeningsBook(active=False)
        elif path is None:
            self._trainer_openings = review         # no book anywhere: Review's reader has none either
        else:
            self._trainer_openings = OpeningsBook(book_path=path)

    # ── opening trainer ───────────────────────────────────────────────────────

    def _line_progress(self, eco: str, name: str) -> dict:
        """Per-line mastery display values (max over colors, as the PyQt panel
        shows) plus the mastered flag (any single color meets both thresholds)."""
        best_dl = 0
        best_acc: float | None = None
        mastered = False
        # Ruling 18 (2026-11-20): the trainer's words are per colour, from what is recorded.
        by_color: dict[str, dict] = {}
        for color in ("white", "black"):
            prog = self._db.get_trainer_progress(eco, name, color)
            by_color[color] = {
                "attempts": int((prog or {}).get("attempts") or 0),
                "completions": int((prog or {}).get("completions") or 0),
                "distinctLines": int((prog or {}).get("distinct_lines") or 0),
                "bestAccuracy": (prog or {}).get("best_accuracy"),
                "mastered": bool(prog) and (
                    int(prog.get("distinct_lines") or 0) >= C.TRAINER_MASTERY_DISTINCT_LINES
                    and prog.get("best_accuracy") is not None
                    and prog["best_accuracy"] >= C.TRAINER_MASTERY_MIN_ACCURACY),
            }
            if not prog:
                continue
            dl = prog.get("distinct_lines", 0) or 0
            acc = prog.get("best_accuracy")
            best_dl = max(best_dl, dl)
            if acc is not None and (best_acc is None or acc > best_acc):
                best_acc = acc
            if (dl >= C.TRAINER_MASTERY_DISTINCT_LINES
                    and acc is not None and acc >= C.TRAINER_MASTERY_MIN_ACCURACY):
                mastered = True
        return {"distinctLines": best_dl, "bestAccuracy": best_acc, "mastered": mastered,
                "byColor": by_color}

    def _family_progress(
        self, pairs: set[tuple[str, str]], progress: dict
    ) -> tuple[int, int]:
        """(drilled, mastered) over a family's (eco, name) line pairs."""
        drilled = mastered = 0
        for eco, name in pairs:
            done = False
            done_master = False
            for color in ("white", "black"):
                prog = progress.get((eco, name, color))
                if not prog:
                    continue
                if (prog.get("completions", 0) or 0) >= 1:
                    done = True
                dl = prog.get("distinct_lines", 0) or 0
                acc = prog.get("best_accuracy")
                if (dl >= C.TRAINER_MASTERY_DISTINCT_LINES
                        and acc is not None and acc >= C.TRAINER_MASTERY_MIN_ACCURACY):
                    done_master = True
            drilled += int(done)
            mastered += int(done_master)
        return drilled, mastered

    # ── OPEN-2: the review schedule (core/open_schedule.py; DESIGN.md "OPEN-2") ──────────────────────────────

    def _schedule_view(self, s, today) -> dict:
        """One line and colour's schedule as the screens read it: the shown state (new, learning, due, learned), the due
        date and interval, and the days until it is due (0 or less: due)."""
        from zugzwang.core import open_schedule as OS
        if s is None:
            return {"state": "new", "dueOn": None, "intervalDays": None, "dueInDays": None}
        return {"state": OS.shown_state(s, today), "dueOn": s.due_on.isoformat(), "intervalDays": s.interval_days,
                "dueInDays": (s.due_on - today).days}

    def _line_schedule(self, eco: str, name: str, today) -> dict:
        return {c: self._schedule_view(self._db.get_line_schedule(eco, name, c), today) for c in ("white", "black")}

    def _due_queue(self, today) -> list[dict]:
        """Review's queue (DESIGN.md "OPEN-2", the rule's "Review's queue"): every line and colour due today or earlier
        whose line is in the trainer's family list, the oldest due date first, then the one run longest ago (never run
        first), then ECO, name, colour. Home's count and the lobby's are this list's length."""
        index = self._trainer_ob.family_index() if self._trainer_ob else []
        # TRAINER-2: a name is in the family whose names hold it; the line Review plays is its extended line
        where: dict[tuple[str, str], object] = {}
        for fi in index:
            for eco, name, _fen, _pgn in fi.names:
                where.setdefault((eco, name), fi)
        # OPEN-6 (decided, for the owner to confirm): the lines of an opening removed from the repertoire keep their
        # schedule but are not counted or queued (Home's card, Due today, Review) until it is saved again
        removed = self._rp_removed()
        due = [(k, row) for k, row in self._db.all_line_schedules().items()
               if row["schedule"].due_on <= today and (k[0], k[1]) in where
               and (where[(k[0], k[1])].name, k[2]) not in removed]
        built: dict[tuple[str, str], dict] = {}
        for (eco, name, color), _row in due:
            fi = where[(eco, name)]
            if (fi.name, color) not in built:
                built[(fi.name, color)] = {L.key: L for L in self._t2_build(fi, color)[0]}
        out = []
        for (eco, name, color), row in self._db.all_line_schedules().items():
            s = row["schedule"]
            if s.due_on > today or (eco, name) not in where:
                continue
            fi = where[(eco, name)]
            if (fi.name, color) in removed:
                continue
            L = built.get((fi.name, color), {}).get((eco, name))
            if L is None:
                continue                    # merged into another line's row by the build above
            out.append({"family": fi.name, "eco": eco, "name": name, "color": color, "fen": L.fen,
                        "uci": list(L.uci),
                        "dueOn": s.due_on.isoformat(), "state": "due", "intervalDays": s.interval_days,
                        "lastRunAt": row["last_run_at"]})
        out.sort(key=lambda q: (q["dueOn"], q["lastRunAt"] or "", q["eco"], q["name"], q["color"]))
        return out

    def rpc_trainer_due(self) -> dict:
        """OPEN-2: the lines due for review (Home's card, the lobby's Review, Review's queue)."""
        today = common._today()
        queue = self._due_queue(today)
        return {"today": today.isoformat(), "count": len(queue), "queue": queue}

    def rpc_trainer_run(self, *, eco: str, name: str, color: str, mode: str, moves: int, errors: int, hints: int,
                        ended: str, accept: str | None = None, replies: str | None = None) -> dict:
        """OPEN-2: a finished run (Learn after its second pass; Test or Review at the line's or the book's end): the
        schedule moved by its rule and the run logged. Returns the line's schedule (both colours) and the logged run."""
        if color not in ("white", "black"):
            raise ValueError(f"unknown colour: {color!r}")
        today = common._today()
        _after, run = self._db.record_trainer_run(
            eco=eco, name=name, color=color, mode=mode, today=today, moves=int(moves), errors=int(errors),
            hints=int(hints), ended=ended, accept=accept, replies=replies)
        return {"schedule": self._line_schedule(eco, name, today), "run": run, "today": today.isoformat()}

    def rpc_trainer_lobby(self) -> dict:
        from zugzwang.core import books
        index = self._trainer_ob.family_index() if self._trainer_ob else []
        progress = self._db.get_all_trainer_progress()
        # OPEN-2: each family's due and learned counts (a line and colour each), and the review queue's length
        from zugzwang.core import open_schedule as OS
        today = common._today()
        schedules = self._db.all_line_schedules()
        t2 = self._t2_lobby(index, today) if index else {"families": {}, "linesIndexed": True}
        families = []
        for fi in index:
            pairs = {(eco, name) for eco, name, _fen, _pgn in getattr(fi, "names", fi.lines)}   # TRAINER-2: every name
            drilled, mastered = self._family_progress(pairs, progress)
            states = [OS.shown_state(row["schedule"], today) for (e, n, _c), row in schedules.items() if (e, n) in pairs]
            families.append({
                "name": fi.name,
                "ecoLo": fi.eco_lo,
                "ecoHi": fi.eco_hi,
                "firstMove": fi.first_move,
                "popularity": fi.total_weight,
                "lineCount": fi.line_count,
                "threshold": fi.threshold,
                "available": fi.available,
                "sampleMoves": fi.sample_moves,
                "sharedMoves": fi.shared_moves,
                "drilled": drilled,
                "mastered": mastered,
                "due": states.count("due"),
                "learned": states.count("learned"),
                "learning": states.count("learning"),
                # TRAINER-2: the colour shown, the distinct extended lines (None until the lines' index has it) and,
                # for an opening with schedule rows, its coverage and counts in that colour
                "color": t2["families"][fi.name]["color"],
                "distinctLines": t2["families"][fi.name]["lineCount"],
                "progress": t2["families"][fi.name]["progress"],
            })
        return {
            "today": today.isoformat(),
            "due": len(self._due_queue(today)) if index else 0,
            "indexed": self._db.coverage_indexed(),
            "indexing": self._coverage.running(),
            # Reported so the lobby can explain an untrainable list instead of
            # showing every family gated as "limited coverage" with no reason.
            # Read off the loaded reader, not inferred from the line counts —
            # a book that is present but thin is a different fact from no book.
            "bookAvailable": self._trainer_ob.has_book if self._trainer_ob else False,
            "bookPath": str(books.trainer_book_path() or books.books_dir()),
            "bookId": (books.trainer_spec().id if books.trainer_spec() else None),
            # BOOK1 (FIX-B10): the book the trainer downloads on its first open without one, and that download
            "trainerBook": {"id": (tb := books.spec(books.TRAINER_DEFAULT_ID)).id, "label": tb.label,
                            "bytes": tb.bytes},
            "trainerBookJob": (dict(self._trainer_book.job)
                               if getattr(self, "_trainer_book", None) and self._trainer_book.job else None),
            "families": families,
            "linesIndexed": t2["linesIndexed"],
        }

    def rpc_trainer_index_coverage(self) -> dict:
        if self._trainer_ob is None or not self._trainer_ob.entries():
            raise RuntimeError("ECO data not loaded — cannot index coverage")
        from zugzwang.core import books
        path = books.trainer_book_path()
        if path is None:
            raise RuntimeError("No opening book installed (Settings → Opening book)")
        self._coverage.start(
            self._trainer_ob.entries(), self._db_path, path,
            lambda: common._emit("trainer_index_done", {}),
        )
        return {"started": True}

    def rpc_book_moves(self, fen: str, threshold: float = C.TRAINER_WEIGHT_THRESHOLD) -> dict:
        board = chess.Board(fen)
        reader = self._trainer_ob.reader if self._trainer_ob else None
        return {"accepted": [m.uci() for m in accepted_book_moves(reader, board, threshold)]}

    def rpc_book_reply(self, fen: str, mode: str = "varied") -> dict:
        board = chess.Board(fen)
        reader = self._trainer_ob.reader if self._trainer_ob else None
        if mode == "pinned":
            move = top_book_reply(reader, board)
        elif mode == "random":
            move = uniform_random_reply(reader, board)
        else:
            move = weighted_random_reply(reader, board)
        return {"uci": move.uci() if move else None}

    def rpc_opening_family_at(self, fens: list[str]) -> dict:
        """OPEN-3: the opening family the board is at or inside: the first of `fens` (the board's position, then each
        position before it, back to the start) that is a named opening, as its family (the trainer's family_key)."""
        from zugzwang.core.openings import family_key
        for fen in fens[:400]:
            found = self._openings.name_after(chess.Board(fen)) if self._openings else None
            if found:
                return {"opening": {"eco": found[0], "name": found[1],
                                    "family": family_key(found[1], C.TRAINER_FAMILY_ALIASES)}}
        return {"opening": None}

    def rpc_opening_at(self, fen: str) -> dict:
        found = self._openings.name_after(chess.Board(fen)) if self._openings else None
        return {"opening": {"eco": found[0], "name": found[1]} if found else None}

    def rpc_opening_descriptions(self) -> dict:
        """OPEN-3: the approved opening descriptions, by family (an unapproved entry is never sent)."""
        from zugzwang.core import opening_descriptions
        return {"entries": opening_descriptions.approved(), "licence": opening_descriptions.LICENCE,
                "licenceUrl": opening_descriptions.LICENCE_URL}

    def rpc_trainer_attempt(self, eco: str, name: str, color: str) -> dict:
        self._db.record_trainer_attempt(eco, name, color)
        return {"ok": True}

    def rpc_trainer_complete(self, *, eco: str, name: str, color: str, mode: str,
                             terminal_fen: str, moves_played: int, errors_made: int,
                             accuracy: float | None) -> dict:
        import chess.polyglot
        zobrist_hex = hex(chess.polyglot.zobrist_hash(chess.Board(terminal_fen)))
        self._db.save_trainer_completion(
            eco=eco, name=name, color=color, mode=mode,
            terminal_zobrist_hex=zobrist_hex,
            moves_played=moves_played, errors_made=errors_made, accuracy=accuracy,
        )
        return {"progress": self._line_progress(eco, name)}

    # ── TRAINER-2 (DESIGN.md "TRAINER-2"; core/trainer_lines.py): lines past their names, coverage, the engine check ──

    def _t2_state(self) -> dict:
        st = getattr(self, "_t2_st", None)
        if st is None:
            from zugzwang.core import trainer_lines as TL
            st = {"checks": TL.Checks(self._db.trainer_checks() if self._db else {}), "cache": {}, "place": None,
                  "place_at": 0.0, "elite": None, "elite_path": None, "job": None, "index": None,
                  "index_thread": None, "index_sig": None}
            self._t2_st = st
        return st

    def _t2_place(self) -> dict:
        """The explorer's placement (band and speed) as computed from the user's ratings, read again after 5 minutes."""
        st = self._t2_state()
        if st["place"] is None or time.monotonic() - st["place_at"] > 300:
            from zugzwang.core import explorer as E
            db_path = getattr(self, "_db_path", None)
            st["place"] = E.place_user(E.user_ratings(db_path) if db_path else [])
            st["place_at"] = time.monotonic()
        return st["place"]

    def _t2_elite(self):
        """The elite book's reader (installed for everyone as the default book); the trainer's own book when it is not
        installed."""
        from zugzwang.core import books
        import chess.polyglot
        st = self._t2_state()
        b = books.spec(books.ELITE_ID)
        path = books.book_path(b)
        if not path.exists():
            return getattr(self._trainer_ob, "reader", None), "trainer"
        if st["elite_path"] != path:
            try:
                st["elite"], st["elite_path"] = chess.polyglot.open_reader(str(path)), path
            except Exception:
                logger.exception("trainer2: the elite book could not be opened")
                return getattr(self._trainer_ob, "reader", None), "trainer"
        return st["elite"], "elite"

    def _t2_sources(self, family: str, replies: str | None = None):
        from zugzwang.core import explorer as E
        from zugzwang.core import trainer_lines as TL
        place = self._t2_place()
        lib = self._explorer()["lib"]
        lvl = [lib.get(E.spec(f)) for f in place["files"]]
        strong_ids = [E.level_id(b, place["speed"]) for b in TL.STRONG_BANDS]
        strong = [lib.get(E.spec(f)) for f in strong_ids]
        reader, elite_from = self._t2_elite()
        replies = replies or (self._db.trainer_replies(family) if self._db else "level")
        src = TL.Sources(elite=TL.BookStats(reader), level=TL.ExplorerStats(lvl) if all(lvl) else None,
                         strong=TL.ExplorerStats(strong) if all(strong) else None, replies=replies)
        info = {"place": place, "levelInstalled": all(lvl), "levelMissing": [f for f, x in zip(place["files"], lvl) if not x],
                "strongInstalled": all(strong), "strongMissing": [f for f, x in zip(strong_ids, strong) if not x],
                "strongBytes": sum(E.spec(f).bytes for f, x in zip(strong_ids, strong) if not x),
                "eliteFrom": elite_from, "replies": replies}
        return src, info

    def _t2_family(self, name: str):
        index = self._trainer_ob.family_index() if self._trainer_ob else []
        fam = next((fi for fi in index if fi.name == name), None)
        if fam is None:
            raise RuntimeError(f"unknown opening family: {name!r}")
        return fam

    def _t2_keep(self, fam, color: str) -> set:
        names = {(e, n) for e, n, _f, _p in fam.names}
        return {(e, n) for (e, n, c) in self._db.all_line_schedules() if c == color and (e, n) in names} if self._db else set()

    def _t2_build(self, fam, color: str):
        """The opening's lines for one colour (cached by everything they read); schedule rows on merged names merged."""
        import chess as _chess
        from zugzwang.core import trainer_lines as TL
        st = self._t2_state()
        src, info = self._t2_sources(fam.name)
        choices = self._db.trainer_choices(fam.name, color) if self._db else {}
        keep = self._t2_keep(fam, color)
        sig = (fam.name, color, TL.LINES_VERSION, info["levelInstalled"], tuple(info["place"]["files"]),
               info["strongInstalled"], info["eliteFrom"], info["replies"], TL.choices_key(choices),
               len(st["checks"].data), tuple(sorted(keep)))
        hit = st["cache"].get((fam.name, color))
        if hit is not None and hit[0] == sig:
            return hit[1], hit[2], info
        col = _chess.WHITE if color == "white" else _chess.BLACK
        lines, cov = TL.build(fam.names, col, src, st["checks"], choices, keep)
        merged = 0
        for L in lines:
            if L.also and self._db:
                merged += self._db.merge_line_schedules(fam.name, color, L.key, list(L.also))
        if merged:
            keep = self._t2_keep(fam, color)
            sig = sig[:-1] + (tuple(sorted(keep)),)
        st["cache"][(fam.name, color)] = (sig, lines, cov)
        idx = st.get("index")
        if idx is not None and color == idx["colors"].get(fam.name):
            idx["counts"][fam.name] = len(lines)
        return lines, cov, info

    def _t2_default_color(self, fam) -> str:
        """The colour the opening's schedule rows are in (more rows wins), else the side whose move ends its names' root."""
        from zugzwang.core import trainer_lines as TL
        names = {(e, n) for e, n, _f, _p in fam.names}
        n = {"white": 0, "black": 0}
        for (e, nm, c) in (self._db.all_line_schedules() if self._db else {}):
            if (e, nm) in names:
                n[c] += 1
        if n["white"] != n["black"]:
            return "white" if n["white"] > n["black"] else "black"
        return "white" if TL.names_color(fam.names) else "black"

    def _t2_progress(self, lines, cov, color: str, today) -> dict:
        """C: the headline and the count (DESIGN.md "TRAINER-2", the coverage rule)."""
        from zugzwang.core import open_schedule as OS
        learned, learning, due = set(), set(), 0
        for L in lines:
            s = self._db.get_line_schedule(L.eco, L.name, color) if self._db else None
            if s is None:
                continue
            if OS.shown_state(s, today) == "due":
                due += 1
            (learned if s.state == "learned" else learning).add(L.key)
        cl = cov.covered(learned) if cov else 0.0
        cb = cov.covered(learned | learning) if cov else 0.0
        return {"lines": len(lines), "learned": len(learned), "learning": len(learning), "due": due,
                "covered": round(cl, 4), "coveredLearning": round(max(0.0, cb - cl), 4)}

    def _t2_line(self, fam, L, today) -> dict:
        return {
            "eco": L.eco, "name": L.name, "fen": L.fen, "pgn": L.pgn, "uci": list(L.uci), "san": list(L.san),
            "named": L.named, "steps": L.steps, "stop": L.stop, "weight": round(L.weight, 4),
            "also": [{"eco": e, "name": n} for e, n in L.also], "mistakePly": L.mistake_ply(),
            "schedule": self._line_schedule(L.eco, L.name, today),
            "coverage": {"white": self._db.get_coverage(L.eco, L.name, "white"),
                         "black": self._db.get_coverage(L.eco, L.name, "black")},
            "progress": self._line_progress(L.eco, L.name),
        }

    def _t2_payload(self, fam, color: str) -> dict:
        today = common._today()
        lines, cov, info = self._t2_build(fam, color)
        st = self._t2_state()
        job = st["job"]
        running = bool(job and job.get("running") and job["family"] == fam.name and job["color"] == color)
        return {
            "label": fam.name, "today": today.isoformat(), "color": color,
            "lines": [self._t2_line(fam, L, today) for L in lines],
            "progress": self._t2_progress(lines, cov, color, today),
            "root": cov.root if cov else 0,
            "replies": info["replies"],
            "level": {"label": info["place"]["label"], "installed": info["levelInstalled"],
                      "missing": info["levelMissing"], "rating": info["place"].get("lichessRating")},
            "strong": {"installed": info["strongInstalled"], "missing": info["strongMissing"],
                       "bytes": info["strongBytes"],
                       "wanted": any(L.stop == "thin" and (len(L.uci) % 2 == 0) == (color == "white") for L in lines)},
            "engine": {"available": find_stockfish() is not None, "running": running,
                       "done": job["done"] if running else 0, "total": job["total"] if running else 0},
            **self._t2_record_counts(lines),
        }

    def _t2_record_counts(self, lines) -> dict:
        """Ruling 18's record rolled up over the lines and the names merged into them (kept, still written)."""
        drilled = mastered = 0
        for L in lines:
            progs = [self._line_progress(e, n) for e, n in [L.key, *L.also]]
            drilled += int(any(p["distinctLines"] > 0 for p in progs))
            mastered += int(any(p["mastered"] for p in progs))
        return {"mastered": mastered, "drilled": drilled}

    def rpc_trainer_family(self, name: str, color: str | None = None) -> dict:
        """TRAINER-2: an opening's lines for one colour (its default when not given), extended past their names, with
        their steps (the user's alternatives, the opponent's other replies), weights and badges, and its progress."""
        fam = self._t2_family(name)
        color = color if color in ("white", "black") else self._t2_default_color(fam)
        return self._t2_payload(fam, color)

    def rpc_trainer_choose(self, family: str, color: str, fen: str, uci: str | None = None) -> dict:
        """B4: "Use this move instead" (*uci*), or back to the curated move (None), at *fen*, for this opening and colour.
        Lines whose moves change start again as New (their rows recorded in trainer_line_events)."""
        if color not in ("white", "black"):
            raise ValueError(f"unknown colour: {color!r}")
        fam = self._t2_family(family)
        before = {L.key: list(L.uci) for L in self._t2_build(fam, color)[0]}
        board = chess.Board(fen)
        if uci is not None and chess.Move.from_uci(uci) not in board.legal_moves:
            raise ValueError(f"not a legal move here: {uci}")
        self._db.set_trainer_choice(family, color, board.epd(), uci)
        after = {L.key: list(L.uci) for L in self._t2_build(fam, color)[0]}
        reset = []
        for key, path in after.items():
            if key in before and before[key] != path and self._db.reset_line_schedule(family, color, *key, why="choice"):
                reset.append({"eco": key[0], "name": key[1]})
        out = self._t2_payload(fam, color)
        out["reset"] = reset
        return out

    def rpc_trainer_replies(self, family: str, replies: str, color: str | None = None) -> dict:
        """B5: the opening's Replies: "level" (At your level) or "elite" (Main line, strong players)."""
        self._db.set_trainer_replies(family, replies)
        fam = self._t2_family(family)
        return self._t2_payload(fam, color if color in ("white", "black") else self._t2_default_color(fam))

    def rpc_trainer_check(self, family: str, color: str) -> dict:
        """B1, B5: the engine judges the positions the opening's lines need (depth 14), in the background, one opening
        at a time; `trainer_check_progress` and `trainer_check_done` follow. Stored, so each position is searched once."""
        from zugzwang.core import trainer_lines as TL
        st = self._t2_state()
        fam = self._t2_family(family)
        sf = find_stockfish()
        if sf is None:
            return {"started": False, "reason": "no engine"}
        job = st["job"]
        if job and job.get("running"):
            if job["family"] == family and job["color"] == color:
                return {"started": False, "running": True}
            job["cancel"] = True
        src, _info = self._t2_sources(family)
        choices = self._db.trainer_choices(family, color)
        keep = self._t2_keep(fam, color)
        col = chess.WHITE if color == "white" else chess.BLACK
        checks = TL.Checks(dict(st["checks"].data))
        if not TL.needed(TL.build(fam.names, col, src, checks, choices, keep)[0], col, src, checks):
            return {"started": False, "checked": True}
        job = {"family": family, "color": color, "running": True, "done": 0, "total": 0, "cancel": False}
        st["job"] = job

        def run():
            import chess.engine as CE
            known = set(checks.data)
            try:
                eng = CE.SimpleEngine.popen_uci(str(sf))
                try:
                    eng.configure({"Threads": 1, "Hash": 64})

                    def prog(d, t):
                        job["done"], job["total"] = d, t
                        if job["cancel"]:
                            raise TL.Cancelled()
                        common._emit("trainer_check_progress", {"family": family, "color": color, "done": d, "total": t})
                    TL.fill(eng, lambda ch: TL.build(fam.names, col, src, ch, choices, keep)[0], col, src, checks,
                            progress=prog)
                finally:
                    eng.quit()
            except TL.Cancelled:
                pass
            except Exception:
                logger.exception("trainer2: the engine check failed")
            new = {e: v for e, v in checks.data.items() if e not in known or v != st["checks"].data.get(e)}

            def on_app():
                job["running"] = False
                if new:
                    self._db.put_trainer_checks(new, TL.ENGINE_DEPTH)
                    st["checks"].data.update(new)
                common._emit("trainer_check_done", {"family": family, "color": color, "positions": len(new)})
            self.post_call(on_app)
        threading.Thread(target=run, name="trainer-check", daemon=True).start()
        return {"started": True}

    def _t2_resume_check(self, family: str, color: str, tries: int = 20) -> None:
        """OPEN-5 F1: the opening's check, paused for a line's, goes on once no line of that opening and colour is being
        checked and its paused job has stored what it judged; never over another check started meanwhile (another opening
        or colour: that one goes on, and the paused one when its page next asks)."""
        st = self._t2_state()
        paused = st.get("paused")
        if not paused or paused["key"] != (family, color):
            return
        if any(j.get("running") for (f, c, _e, _n), j in st.get("line_jobs", {}).items() if (f, c) == (family, color)):
            return                                          # the last line's check to end resumes it
        job = st.get("job")
        if job is not None and job is not paused["job"] and job.get("running"):
            st["paused"] = None                             # another check started meanwhile: leave it alone
            return
        if job is paused["job"] and job.get("running") and tries > 0:
            threading.Timer(0.25, lambda: self.post_call(lambda: self._t2_resume_check(family, color, tries - 1))).start()
            return
        st["paused"] = None
        try:
            self.rpc_trainer_check(family, color)
        except Exception:
            logger.exception("trainer: the opening's check did not go on")

    def rpc_trainer_check_line(self, family: str, color: str, eco: str, name: str) -> dict:
        """OPEN-5 F1 (owner, 2026-12-01): the picked line's positions judged first; Learn and Test wait for
        `trainer_check_line_done` (`trainer_check_line_progress` before it). Its own engine (Stockfish, one thread, depth 14,
        as `trainer_check`); the opening's check for the same opening and colour pauses meanwhile and goes on after
        (`_t2_resume_check`). Stored as the opening's are. Answers {"checked": true} at once when the line needs nothing, {"started": false, "reason"} with
        no engine or no such line."""
        from zugzwang.core import trainer_lines as TL
        st = self._t2_state()
        fam = self._t2_family(family)
        sf = find_stockfish()
        if sf is None:
            return {"started": False, "reason": "no engine"}
        jobs = st.setdefault("line_jobs", {})
        jk = (family, color, eco, name)
        if jobs.get(jk, {}).get("running"):
            return {"started": False, "running": True}
        src, _info = self._t2_sources(family)
        choices = self._db.trainer_choices(family, color)
        keep = self._t2_keep(fam, color)
        col = chess.WHITE if color == "white" else chess.BLACK
        key = (eco, name)

        def the_line(ch) -> list:
            return [L for L in TL.build(fam.names, col, src, ch, choices, keep)[0] if L.key == key or key in L.also]
        checks = TL.Checks(dict(st["checks"].data))
        if not the_line(checks):
            return {"started": False, "reason": "no such line"}
        if not TL.needed(the_line(checks), col, src, checks):
            return {"started": False, "checked": True}
        job = {"running": True, "done": 0, "total": 0}
        jobs[jk] = job
        ev = {"family": family, "color": color, "eco": eco, "name": name}
        # the opening's own check pauses while the line is checked (its progress is kept: TL.Cancelled stores what it
        # judged), so a position is searched once and the line has the engine to itself; it goes on after (checker F)
        oj = st.get("job")
        if oj and oj.get("running") and oj["family"] == family and oj["color"] == color:
            oj["cancel"] = True
            st["paused"] = {"key": (family, color), "job": oj}
        resume = bool(st.get("paused") and st["paused"]["key"] == (family, color))

        def run():
            import chess.engine as CE
            known = set(checks.data)
            t0 = time.monotonic()
            searched = 0
            try:
                eng = CE.SimpleEngine.popen_uci(str(sf))
                try:
                    eng.configure({"Threads": 1, "Hash": 64})

                    def prog(d, t):
                        job["done"], job["total"] = d, t
                        common._emit("trainer_check_line_progress", {**ev, "done": d, "total": t})
                    searched = TL.fill(eng, the_line, col, src, checks, progress=prog)
                finally:
                    eng.quit()
            except Exception:
                logger.exception("trainer: the line's engine check failed")
            ms = int((time.monotonic() - t0) * 1000)
            new = {e: v for e, v in checks.data.items() if e not in known or v != st["checks"].data.get(e)}

            def on_app():
                job["running"] = False
                if new:
                    self._db.put_trainer_checks(new, TL.ENGINE_DEPTH)
                    st["checks"].data.update(new)
                common._emit("trainer_check_line_done", {**ev, "positions": searched, "ms": ms})
                if resume:
                    self._t2_resume_check(family, color)
            self.post_call(on_app)
        threading.Thread(target=run, name="trainer-check-line", daemon=True).start()
        return {"started": True}

    def _t2_lobby(self, index, today) -> dict:
        """C in the lobby: per family the colour shown, its line count (from the lines' index, computed in the
        background) and, for a family with schedule rows, its coverage and counts."""
        from zugzwang.core import trainer_lines as TL
        st = self._t2_state()
        scheduled = {(e, n) for (e, n, _c) in self._db.all_line_schedules()} if self._db else set()
        out = {}
        colors = {}
        for fi in index:
            names = {(e, n) for e, n, _f, _p in fi.names}
            colors[fi.name] = self._t2_default_color(fi)
            if names & scheduled:
                lines, cov, _info = self._t2_build(fi, colors[fi.name])
                out[fi.name] = {"color": colors[fi.name], "lineCount": len(lines),
                                "progress": self._t2_progress(lines, cov, colors[fi.name], today)}
        # the lines' index (every family's count in its colour), in the background, once per sources
        src_probe, info = self._t2_sources(index[0].name) if index else (None, None)
        sig = (TL.LINES_VERSION, info and info["levelInstalled"], info and tuple(info["place"]["files"]),
               info and info["strongInstalled"], info and info["eliteFrom"], len(index))
        idx = st["index"]
        if idx is None or idx["sig"] != sig:
            idx = st["index"] = {"sig": sig, "counts": {}, "colors": colors, "done": False}
            prefs = {fi.name: self._db.trainer_replies(fi.name) for fi in index} if self._db else {}
            choices = {(fi.name, colors[fi.name]): self._db.trainer_choices(fi.name, colors[fi.name])
                       for fi in index} if self._db else {}
            checks = TL.Checks(dict(st["checks"].data))
            src = src_probe

            def run():
                for fi in index:
                    c = colors[fi.name]
                    if fi.name in idx["counts"]:
                        continue
                    try:
                        s = TL.Sources(elite=src.elite, level=src.level, strong=src.strong,
                                       replies=prefs.get(fi.name, "level"))
                        lines, _cov = TL.build(fi.names, chess.WHITE if c == "white" else chess.BLACK, s, checks,
                                               choices.get((fi.name, c), {}))
                        idx["counts"].setdefault(fi.name, len(lines))
                    except Exception:
                        logger.exception("trainer2: the lines' index failed at %s", fi.name)
                idx["done"] = True
                common._emit("trainer_lines_index_done", {})
            st["index_thread"] = threading.Thread(target=run, name="trainer-lines-index", daemon=True)
            st["index_thread"].start()
        for fi in index:
            o = out.setdefault(fi.name, {"color": colors[fi.name], "progress": None})
            o.setdefault("lineCount", idx["counts"].get(fi.name))
        return {"families": out, "linesIndexed": idx["done"]}

    # ── background checks while the app is idle (OPEN-6 D4; DESIGN.md "OPEN-6" D4) ──────────────────────────────
    # The openings in the repertoire, or with any scheduled line, are judged by the trainer's own check (Stockfish, one
    # thread, depth 14, stored as `trainer_check` stores) while the app is idle, so a picked line seldom waits. Idle is the
    # webview's word (`trainer_background` idle=true: no input for a while; desktop/src/lib/trainer/idleChecks.ts); it
    # yields at once (after the position being searched) to the webview's next input (idle=false), to game analysis or a
    # sync, and to the trainer's own checks (an opening's or a picked line's).

    def _bg_state(self) -> dict:
        st = getattr(self, "_bg_st", None)
        if st is None:
            st = {"job": None, "done": set(), "idle": False, "runs": 0}
            self._bg_st = st
        return st

    def _bg_targets(self) -> list[tuple[str, str]]:
        """(family, colour) to check: the repertoire's saved openings first (oldest first), then every other opening with a
        scheduled line, in that line's colour."""
        index = self._trainer_ob.family_index() if self._trainer_ob else []
        names = {fi.name for fi in index}
        out: list[tuple[str, str]] = []
        for r in self._db.repertoire_rows() if self._db else []:
            if r["saved"] and r["family"] in names and (r["family"], r["color"]) not in out:
                out.append((r["family"], r["color"]))
        where: dict = {}
        for fi in index:
            for eco, name, _f, _p in fi.names:
                where.setdefault((eco, name), fi.name)
        for (eco, name, color) in (self._db.all_line_schedules() if self._db else {}):
            fam = where.get((eco, name))
            if fam and (fam, color) not in out:
                out.append((fam, color))
        return out

    def _bg_busy(self) -> str | None:
        """What the background check yields to, or None (read from its own thread: flags only, no database)."""
        an = getattr(self, "_analysis", None)
        if an is not None and getattr(an, "games_pending", 0):
            return "analysis"
        live = getattr(self, "_analysis_live", None)        # the Analysis board's live engine
        if live is not None and live.busy():
            return "analysis"
        review = getattr(self, "_live", None)               # Review's position runner (CLEAN-1 G1: OPEN-6 Gaps 2)
        if review is not None and review.busy():
            return "analysis"
        sync = getattr(self, "_sync", None)
        if sync is not None and sync.running():
            return "sync"
        st = self._t2_state()
        if (st.get("job") or {}).get("running") or any(j.get("running") for j in list(st.get("line_jobs", {}).values())):
            return "trainer"
        return None

    def rpc_trainer_background(self, idle: bool) -> dict:
        """OPEN-6 D4: idle=true starts the background check (when something is left to judge and nothing it yields to is
        running); idle=false stops it after the position in hand. `trainer_background_progress` and
        `trainer_background_done` follow."""
        from zugzwang.core import trainer_lines as TL
        bg = self._bg_state()
        bg["idle"] = bool(idle)
        job = bg["job"]
        if not idle:
            if job and job["running"]:
                job["cancel"] = True
                return {"yielded": True}
            return {"yielded": False}
        if job and job["running"]:
            return {"started": False, "running": True}
        ob = self._trainer_ob
        if ob is None or not ob.has_book:
            # CHECK-1 C: the trainer has no book (none installed: its reader is empty even while Review reads the elite
            # book): nothing to judge, never lines from Review's book
            return {"started": False, "reason": "no book"}
        sf = find_stockfish()
        if sf is None:
            return {"started": False, "reason": "no engine"}
        busy = self._bg_busy()
        if busy:
            return {"started": False, "busy": busy}
        st = self._t2_state()
        # every opening's inputs read here, on the app thread (SQLite stays on it); the lines are built on the job's
        plan = []
        for fam_name, color in self._bg_targets():
            try:
                fam = self._t2_family(fam_name)
                src, info = self._t2_sources(fam_name)
            except Exception:
                logger.exception("trainer: the background check could not read %s", fam_name)
                continue
            choices = self._db.trainer_choices(fam_name, color)
            keep = self._t2_keep(fam, color)
            sig = (fam_name, color, TL.LINES_VERSION, TL.choices_key(choices), tuple(sorted(keep)), info["levelInstalled"],
                   info["strongInstalled"], info["eliteFrom"], info["replies"])
            if sig not in bg["done"]:
                plan.append((sig, fam, color, src, choices, keep))
        if not plan:
            return {"started": False, "checked": True}
        job = {"running": True, "cancel": False, "family": None, "color": None, "searched": 0, "openings": len(plan)}
        bg["job"] = job
        bg["runs"] += 1
        checks = TL.Checks(dict(st["checks"].data))

        def stop_now() -> bool:
            return bool(job["cancel"]) or self._bg_busy() is not None

        def run():
            import chess.engine as CE
            known = set(checks.data)
            finished: list = []
            yielded = None
            eng = None
            t0 = time.monotonic()
            try:
                for sig, fam, color, src, choices, keep in plan:
                    if stop_now():
                        raise TL.Cancelled()
                    col = chess.WHITE if color == "white" else chess.BLACK

                    def lines(ch, fam=fam, col=col, src=src, choices=choices, keep=keep):
                        return TL.build(fam.names, col, src, ch, choices, keep)[0]
                    if TL.needed(lines(checks), col, src, checks):
                        if eng is None:
                            eng = CE.SimpleEngine.popen_uci(str(sf))
                            eng.configure({"Threads": 1, "Hash": 64})
                        job["family"], job["color"] = fam.name, color

                        def prog(d, t, name=fam.name, color=color):
                            common._emit("trainer_background_progress", {"family": name, "color": color, "done": d, "total": t})
                            if stop_now():
                                raise TL.Cancelled()
                        job["searched"] += TL.fill(eng, lines, col, src, checks, progress=prog)
                    finished.append(sig)
            except TL.Cancelled:
                yielded = "input" if job["cancel"] else (self._bg_busy() or "input")
            except Exception:
                logger.exception("trainer: the background check failed")
                yielded = "error"
            finally:
                if eng is not None:
                    try:
                        eng.quit()
                    except Exception:
                        pass
            ms = int((time.monotonic() - t0) * 1000)
            new = {e: v for e, v in checks.data.items() if e not in known or v != st["checks"].data.get(e)}

            def on_app():
                job["running"] = False
                if new:
                    self._db.put_trainer_checks(new, TL.ENGINE_DEPTH)
                    st["checks"].data.update(new)
                bg["done"].update(finished)
                common._emit("trainer_background_done", {"openings": len(finished), "of": len(plan), "positions": len(new),
                                                  "yielded": yielded, "ms": ms})
            self.post_call(on_app)
        threading.Thread(target=run, name="trainer-background", daemon=True).start()
        return {"started": True, "openings": len(plan)}

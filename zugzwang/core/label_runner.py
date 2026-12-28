"""The label worker for dragged moves and Analysis's moves (ANALYSIS-2 C; BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2:
labels on dragged moves and in Analysis").

One thread and one engine of its own ("Label engine", opened on first use with the analysis engines' configuration), so
a label's depth-14 searches never wait behind the screen's live lines. Requests are lines (`request`): the newest is
served first, a request with the same key replaces the older, and work in flight yields to a newer request between two
searches (the searches already made are kept, per position, for every later line).

- **Positions** come from the request's stored rows (Review: the game's own depth-14 analysis, up to the branch), the
  live search's depth-14 answer (Analysis: `Live14`, filled by `core/live_stream.py`; a position the live engine is
  searching now is waited for, briefly, rather than searched twice), or a depth-14 search here (`move_labels.search_position`).
- **Brilliant's depth-22 searches** (BR-F's verification, BR-H's captures; since BRIL-6 D's and M's positions) go through *background(screen, fn)*: in Review,
  to the screen's live engine, run there only while it has no live search to do, and stopped when one arrives (then
  asked again); in Analysis (OPEN-2 E1, owner 2026-11-30: "starts at once"), to this worker's own engine (`self.bg`),
  run as soon as no label line waits, and stopped when one arrives. The move shows its ladder label, `checking`, until
  they finish; then the line is labelled again.
- Each change is sent as a `move_labels` event: {key, labels: [{index, label, checking}], done}.
"""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

import chess
import chess.engine

from zugzwang import config as C
from zugzwang.core import move_labels as ML
from zugzwang.core.database import MoveAnalysis

logger = logging.getLogger(__name__)

#: how many positions' searches are kept (a game's worth many times over)
CACHE = 4000
#: how long a position the live engine is searching is waited for before this engine searches it (seconds)
LIVE_WAIT_S = 4.0


class Live14:
    """The live search's depth-14 answers by FEN (Analysis), and the position it is searching now."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._lines: OrderedDict[str, list[dict]] = OrderedDict()
        self._searching: str | None = None

    def searching(self, fen: str | None) -> None:
        with self._cond:
            self._searching = fen
            self._cond.notify_all()

    def put(self, fen: str, lines: list[dict]) -> None:
        with self._cond:
            self._lines[fen] = lines
            self._lines.move_to_end(fen)
            while len(self._lines) > CACHE:
                self._lines.popitem(last=False)
            self._cond.notify_all()

    def get(self, fen: str, wait_s: float = 0.0) -> list[dict] | None:
        """The depth-14 lines of *fen*; while the live engine is searching it, wait up to *wait_s* for them."""
        with self._cond:
            if fen in self._lines or wait_s <= 0:
                return self._lines.get(fen)
            self._cond.wait_for(lambda: fen in self._lines or self._searching != fen, timeout=wait_s)
            return self._lines.get(fen)


@dataclass
class Job:
    key: str
    screen: str                       # "review" | "analysis"
    start_fen: str
    moves: list[str]
    from_index: int
    rows: list[MoveAnalysis]          # Review: the stored rows 0..from_index (position before included); else []
    book_open: bool
    ratings: tuple[int | None, int | None] | None
    #: Review, a variation from the game's final position: the run's stored final lines (that position's search)
    final_lines: list[dict] | None = None
    labels: dict[int, ML.Labelled] = field(default_factory=dict)
    sent: list | None = None
    #: EFFECTS-3 D: Analysis's "what the move does" line by move index, once worked out (None: nothing to say)
    effects: dict[int, str | None] = field(default_factory=dict)


class LabelRunner:
    def __init__(self, engine_starter: Callable[[], chess.engine.SimpleEngine], emit: Callable[[str, dict], None],
                 book: Callable[[], object | None], background: Callable[[str, Callable], None],
                 live14: Live14 | None = None,
                 on_busy: Callable[[bool], None] = lambda _b: None) -> None:
        self._start_engine = engine_starter
        self._emit = emit
        self._book = book
        self._background = background
        self.live14 = live14 or Live14()
        self._on_busy = on_busy
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._jobs: OrderedDict[str, Job] = OrderedDict()      # waiting, newest last
        self._done: OrderedDict[str, Job] = OrderedDict()      # finished, kept for the brilliant checks' relabel
        self._searched: OrderedDict[str, list[dict]] = OrderedDict()
        self._checks: dict = {}
        self._asked: set = set()
        self._serving: Job | None = None
        self._recheck = False
        self._quit = False
        self._thread: threading.Thread | None = None
        #: OPEN-2 E1: brilliant's depth-22 checks run on this worker's own engine (Analysis's), between label lines
        self.bg = Background()

    # ── requests ────────────────────────────────────────────────────────────

    @staticmethod
    def base(key: str) -> str:
        """A request's line key without its `@n` (the frontend's one per line asked)."""
        return key.split("@", 1)[0]

    def request(self, job: Job) -> None:
        with self._lock:
            self._jobs.pop(job.key, None)
            # an older line asked under the same key is not wanted any more
            for k in [k for k in self._jobs if self.base(k) == self.base(job.key)]:
                del self._jobs[k]
            old = self._done.pop(job.key, None)
            if old is not None and old.moves == job.moves and old.start_fen == job.start_fen:
                job.labels = old.labels
            self._jobs[job.key] = job
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="move-labels", daemon=True)
                self._thread.start()
        self._wake.set()

    def forget(self, prefix: str = "") -> None:
        """Drop waiting lines whose key starts with *prefix* (a screen closed)."""
        with self._lock:
            for k in [k for k in self._jobs if k.startswith(prefix)]:
                del self._jobs[k]

    def submit_check(self, fn: Callable) -> None:
        """OPEN-2 E1: a depth-22 check to run on this worker's engine as soon as no label line waits (Analysis)."""
        self.bg.submit(fn)
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="move-labels", daemon=True)
                self._thread.start()
        self._wake.set()

    def _jobs_waiting(self) -> bool:
        with self._lock:
            return bool(self._jobs)

    def _run_check(self) -> None:
        """One depth-22 check on this worker's engine; it yields (stays first) when a label line arrives."""
        if self._engine is None:
            self._engine = self._start_engine()
        self._on_busy(True)
        try:
            self.bg.run_one(self._engine, self._jobs_waiting)
        except Exception:
            logger.exception("a brilliant check on the label engine failed")
            self._bury()
        finally:
            self._on_busy(False)
        if self.bg.pending():
            self._wake.set()

    def shutdown(self) -> None:
        with self._lock:
            self._quit = True
        self._wake.set()

    def _newer_waiting(self, key: str) -> bool:
        with self._lock:
            return bool(self._jobs) and next(reversed(self._jobs)) != key

    # ── the worker ──────────────────────────────────────────────────────────

    def _run(self) -> None:
        while True:
            self._wake.wait()
            with self._lock:
                self._wake.clear()
                if self._quit:
                    break
                job = self._jobs.popitem(last=True)[1] if self._jobs else None
                if job is not None:
                    self._wake.set()          # more may wait behind it
            if job is None:
                # OPEN-2 E1: no label line waits: a depth-22 check, if one is asked
                if self.bg.pending():
                    self._run_check()
                continue
            with self._lock:
                self._serving, self._recheck = job, False
            self._on_busy(True)
            try:
                finished = self._serve(job)
            except Exception as exc:
                logger.exception("labelling a line failed")
                self._bury()
                self._emit("move_labels", {"key": job.key, "error": str(exc), "labels": [], "done": True})
                finished = True
            finally:
                self._on_busy(False)
            with self._lock:
                self._serving = None
                checking = any(la.checking for la in job.labels.values())
                if finished and self._recheck and checking:
                    # a check finished while this line was being served: label it again
                    self._jobs[job.key] = job
                    self._jobs.move_to_end(job.key, last=False)
                    self._wake.set()
                elif finished:
                    self._done[job.key] = job
                    # never forget a line whose check is still running
                    for k in [k for k, j in self._done.items()
                              if not any(la.checking for la in j.labels.values())][:max(0, len(self._done) - 64)]:
                        del self._done[k]
                elif job.key not in self._jobs:
                    # yielded to a newer line: back in the queue, behind it
                    self._jobs[job.key] = job
                    self._jobs.move_to_end(job.key, last=False)
            if self.bg.pending():
                self._wake.set()              # OPEN-2 E1: the checks this line asked for
        self._bury()

    def _bury(self) -> None:
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None

    def searched(self, fen: str) -> list[dict] | None:
        """COST-3 C: the depth-14 lines of *fen* this worker searched (or the live engine's, Analysis's), or None; no wait."""
        lines = self._cached(fen)
        return lines if lines is not None else self.live14.get(fen)

    def _cached(self, fen: str) -> list[dict] | None:
        with self._lock:
            if fen in self._searched:
                self._searched.move_to_end(fen)
                return self._searched[fen]
        return None

    def _store(self, fen: str, lines: list[dict]) -> None:
        with self._lock:
            self._searched[fen] = lines
            while len(self._searched) > CACHE:
                self._searched.popitem(last=False)

    def _before_fn(self, job: Job, missing: list[tuple[int, str]]):
        def before(j: int, fen: str) -> dict | None:
            if j <= job.from_index and j < len(job.rows):
                return ML.before_from_row(job.rows[j])
            if j == job.from_index and job.final_lines is not None:
                return ({"lines": job.final_lines} if j == len(job.moves)
                        else ML.before_from_lines(job.final_lines))
            lines = self._cached(fen)
            if lines is None and job.screen == "analysis":
                lines = self.live14.get(fen)
            if lines is None:
                missing.append((j, fen))
                return None
            return {"lines": lines} if j == len(job.moves) else ML.before_from_lines(lines)
        return before

    def _label(self, job: Job) -> tuple[list[tuple[int, str]], ML.Needs]:
        """Label what can be labelled now; returns the positions still missing (in order) and the checks asked for."""
        missing: list[tuple[int, str]] = []
        needs = ML.Needs()
        book = self._book()
        probe = getattr(book, "is_book_move", None) if book is not None else None
        # labels already final (no check pending) are kept; the first not yet labelled, or still checking, onwards
        start, open_ = job.from_index, job.book_open
        for i in range(job.from_index, len(job.moves)):
            lab = job.labels.get(i)
            if lab is None or lab.checking:
                break
            start, open_ = i + 1, lab.book_open_after
        with self._lock:
            checks = dict(self._checks)
        out = ML.label_line(job.start_fen, job.moves, job.from_index, self._before_fn(job, missing),
                            book_probe=probe, book_open=open_, ratings=job.ratings, checks=checks, needs=needs,
                            rows_before=job.rows[:job.from_index], label_from=start)
        for lab in out:
            job.labels[lab.index] = lab
        # only the positions at or after the first unlabelled index matter
        first = start + len(out)
        missing = sorted({(j, f) for j, f in missing if j >= first})
        return missing, needs

    def _after_line(self, job: Job, i: int) -> list[str] | None:
        """The searched line after move *i* (the top line of the position it leads to), or None while not searched."""
        fens = ML.positions(job.start_fen, job.moves)
        if i + 1 >= len(fens):
            return None
        lines = self._cached(fens[i + 1])
        if lines is None and job.screen == "analysis":
            lines = self.live14.get(fens[i + 1])
        if not lines:
            return None
        u = lines[0].get("uci")
        return list(u) if isinstance(u, list) else (str(u).split() if u else None)

    def _effects_line(self, job: Job, i: int, la) -> str | None:
        """EFFECTS-3 D: Analysis's line for move *i* (`move_effects.line`), from its depth-14 search: not on a book move, in a
        phase the line is not shown in, or while the position after it is not searched; not on a move labelled mistake, miss or
        blunder (FIX-2 B), and not while its label is still being checked, so the line comes with the final label and never shows
        and then vanishes. Worked out once per move."""
        if job.screen != "analysis" or la.checking or la.label == "book":
            return None
        from zugzwang.core.move_effects.line import shown_for
        if not shown_for(la.label):
            return None
        if i in job.effects:
            return job.effects[i]
        after = self._after_line(job, i)
        if not after:
            return None
        try:
            from zugzwang.core.move_effects.line import move_line, shown_in
            from zugzwang.core.review_extras import phase_of_plies
            fens = ML.positions(job.start_fen, job.moves)
            phase = phase_of_plies(fens[:i + 1])[i]
            out = None
            if shown_in(phase):
                prev = None
                if i > 0:
                    pb, pm = chess.Board(fens[i - 1]), chess.Move.from_uci(job.moves[i - 1])
                    prev = chess.square_name(pm.to_square) if pb.is_capture(pm) else None
                out = move_line(fens[i], job.moves[i], after, phase, prev, False)
        except Exception:  # never costs the labels
            logger.exception("effects line at move %s", i)
            out = None
        job.effects[i] = out
        return out

    def _send(self, job: Job, done: bool) -> None:
        labels = [{"index": i, "label": la.label, "checking": la.checking,
                   **({"line": ln} if (ln := self._effects_line(job, i, la)) else {})}
                  for i, la in sorted(job.labels.items())]
        payload = [labels, done]
        if payload == job.sent:
            return
        job.sent = payload
        self._emit("move_labels", {"key": job.key, "labels": labels, "done": done})

    def _serve(self, job: Job) -> bool:
        """Work on *job* until it is labelled (True) or a newer line waits (False)."""
        while True:
            missing, needs = self._label(job)
            self._ask(job, needs)
            self._send(job, done=not missing)
            if not missing:
                return True
            if self._newer_waiting(job.key):
                return False
            j, fen = missing[0]
            lines = None
            if job.screen == "analysis":
                lines = self.live14.get(fen, wait_s=LIVE_WAIT_S)
            if lines is None:
                if self._engine is None:
                    self._engine = self._start_engine()
                lines = ML.search_position(self._engine, fen)
            self._store(fen, lines)

    # ── brilliant's depth-22 searches: Review's on its live engine, Analysis's on this worker's (OPEN-2 E1) ──

    def _ask(self, job: Job, needs: ML.Needs) -> None:
        for item in needs.items:
            key = item[:3]
            with self._lock:
                if key in self._asked or key in self._checks:
                    continue
                self._asked.add(key)

            def fn(engine, is_cancelled, _item=item, _key=key):
                if _item[0] == "verify":
                    r = ML.verification_search(engine, _item[1], _item[2], is_cancelled)
                elif _item[0] == "deep":          # BRIL-6: a position D or M asks about
                    r = ML.position_search(engine, _item[1], is_cancelled)
                else:
                    r = ML.declined_search(engine, _item[1], _item[2], _item[3], is_cancelled)
                if r is None:
                    return False          # stopped (for the live lines, or a label line): asked again later
                self._checked(_key, r)
                return True

            def failed(_key=key):
                self._checked(_key, ML.FAILED)

            fn.failed = failed  # type: ignore[attr-defined]
            self._background(job.screen, fn)

    def _checked(self, key: tuple, result) -> None:
        """A depth-22 search finished: every line with that move is labelled again."""
        with self._lock:
            self._checks[key] = result
            if self._serving is not None:
                self._recheck = True
            again = [j for j in list(self._done.values()) + list(self._jobs.values())
                     if any(la.checking for la in j.labels.values())]
            for j in again:
                if j.key in self._done:
                    del self._done[j.key]
                    self._jobs[j.key] = j
                    self._jobs.move_to_end(j.key, last=False)
        self._wake.set()


class Background:
    """An engine's background slot (brilliant's depth-22 searches): Review's live engine's, and since OPEN-2 E1 the label
    worker's own (`LabelRunner.bg`, Analysis's checks). `run_one(engine, busy)` takes the oldest job and runs it while
    *busy()* is False; a job stopped because the engine is wanted (live lines, a label line) stays first in line."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: list[Callable] = []

    def submit(self, fn: Callable) -> None:
        with self._lock:
            self._jobs.append(fn)

    def pending(self) -> bool:
        with self._lock:
            return bool(self._jobs)

    def run_one(self, engine: chess.engine.SimpleEngine, busy: Callable[[], bool]) -> None:
        with self._lock:
            if not self._jobs:
                return
            fn = self._jobs[0]
        try:
            ok = fn(engine, busy)
        except Exception as exc:
            logger.warning("a brilliant check failed: %s", exc)
            with self._lock:
                if self._jobs and self._jobs[0] is fn:
                    self._jobs.pop(0)
            getattr(fn, "failed", lambda: None)()
            raise
        if ok:
            with self._lock:
                if self._jobs and self._jobs[0] is fn:
                    self._jobs.pop(0)


def user_rating(ratings: list[dict]) -> int | None:
    """The user's rating for Analysis's moves (BR-A/C's bounds): the latest own rating of the (platform, speed) the
    user has the most rated games in (`explorer.user_ratings`), as a game's own rating is that platform's."""
    best = max(ratings, key=lambda r: r.get("games", 0) or 0, default=None)
    r = best.get("rating") if best else None
    return int(r) if r else None


def depth() -> int:
    return C.ANALYSIS_STANDARD_DEPTH

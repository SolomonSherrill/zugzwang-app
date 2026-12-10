"""WHY-NOW-2 E (EXPLANATIONS.md "WHY-NOW-2", Y7): "why it works now" in Review's card, for the sets in config.WHY_NOW_SETS (SHIP-1 Z4:
good moves and missed chances in every build; the frontend's switch is build.SHOW_WHY_NOW, on). The sentence is `zugzwang/core/why_now/`'s (`item.read_item` from the stored rows,
`run.judge` with the stored mate given).

No card waits on the engine (as COST-3's `move_cost`): `move_why_now` answers at once where the move has no item ("none": not his
move, not a set shown, no tactic that wins on the stored line) or its answer is known, else "pending"; the test's searches (Y3: the
move now and with their move taken back, depth 14, one thread, 16 MB) run on a thread and an engine of their own ("Why-now engine"), the
newest move first, and the answer arrives as a `move_why_now` event carrying the key the frontend asked with. Answers are kept by move,
searches by position, for the sidecar's life.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict

from features import common
from features.engine import _analysis_engine_starter

logger = logging.getLogger("__main__")

DEFERRED: frozenset = frozenset()

#: the methods: each answers "not available" where the switch is off (config.WHY_NOW_SETS empty; on in every build since SHIP-1 Z4; sidecar/main.py's dispatch)
WHY_NOW_METHODS: frozenset = frozenset({"move_why_now"})
NOT_AVAILABLE = "Why it works now is not available in this build of Zugzwang."
#: the engine is closed after this many seconds without a job (reopened on the next)
IDLE_S = 300.0
#: answers and searches kept
KEEP = 4000
#: Y9: the test's searches (tools/whynow2/common.py's DEPTH, HASH_MB, SECONDS)
DEPTH = 14
HASH_MB = 16
SECONDS = 20.0


def present(out: dict, item: dict) -> dict:
    """`run.judge`'s result as the frontend takes it: the sentence, its marks (true on the board after `uci`: his move for G, the
    missed move for C) and the kind, or "none" (with why, for the log and the tests)."""
    if out.get("sentence"):
        res = {"sentence": out["sentence"], "marks": out["marks"], "kind": item["kind"], "uci": item["uci"]}
        if item["kind"] == "C":
            # the missed move's stored line, for the card where today's line does not start with the missed move (its marks are drawn
            # on the line's first step: whyNowModel.ts)
            from zugzwang.core.card import _sans
            res["line"] = {"root": "before", "startFen": item["fen"], "ucis": list(item["line"]), "sans": _sans(item["fen"], item["line"]),
                           "depth": None, "label": "Show the tactic"}
        return res
    return {"none": True, "why": out.get("silent") or out.get("verdict")}


class WhyNowRunner:
    """One thread, one engine. `submit(job)` queues a move's item; its answer arrives as a `move_why_now` event. The newest job goes
    first (the move on the board); a job for a key already waiting replaces it."""

    def __init__(self, engine_starter=None, emit=common._emit) -> None:
        self._start_engine = engine_starter or _analysis_engine_starter("Why-now engine")
        self._emit = emit
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._jobs: OrderedDict[str, dict] = OrderedDict()
        self._engine = None
        self._thread: threading.Thread | None = None
        self._quit = False
        self.answers: OrderedDict[tuple, dict] = OrderedDict()
        self._searches: OrderedDict[tuple, dict] = OrderedDict()
        #: (seconds from submit to the event, seconds searching) per job done
        self.timings: list[tuple[float, float]] = []

    def known(self, cache: tuple) -> dict | None:
        with self._lock:
            return self.answers.get(cache)

    def keep(self, cache: tuple, answer: dict) -> None:
        with self._lock:
            self.answers[cache] = answer
            self.answers.move_to_end(cache)
            while len(self.answers) > KEEP:
                self.answers.popitem(last=False)

    def submit(self, job: dict) -> None:
        job["t0"] = time.monotonic()
        with self._cond:
            self._jobs.pop(job["key"], None)
            self._jobs[job["key"]] = job
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="why-now", daemon=True)
                self._thread.start()
            self._cond.notify_all()

    def shutdown(self) -> None:
        with self._cond:
            self._quit = True
            self._cond.notify_all()

    def _engine_now(self):
        if self._engine is None:
            self._engine = self._start_engine()
            try:
                self._engine.configure({"Threads": 1, "Hash": HASH_MB})
            except Exception:
                logger.warning("Why-now engine: could not set one thread and %d MB", HASH_MB)
        return self._engine

    def _bury(self) -> None:
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None

    def search(self, board, move=None) -> dict:
        """{cp, mate, pv}: the side to move's view, the best move's or *move*'s (`tools/whynow2/test.py`'s search, on this engine)."""
        import chess.engine
        k = (board.fen(), move.uci() if move else None)
        with self._lock:
            if k in self._searches:
                return self._searches[k]
        info = self._engine_now().analyse(board, chess.engine.Limit(depth=DEPTH, time=SECONDS), game=object(),
                                          root_moves=[move] if move else None)
        s = info["score"].relative
        out = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
        with self._lock:
            self._searches[k] = out
            while len(self._searches) > KEEP:
                self._searches.popitem(last=False)
        return out

    def _run(self) -> None:
        from zugzwang.core.why_now import run as RUN
        while True:
            with self._cond:
                if not self._quit and not self._jobs:
                    self._cond.wait(timeout=IDLE_S)
                    if not self._quit and not self._jobs:
                        self._bury()
                        continue
                if self._quit:
                    break
                _key, job = self._jobs.popitem(last=True)
            t1 = time.monotonic()
            try:
                answer = present(RUN.judge(job["item"], self.search), job["item"])
                self.keep(job["cache"], answer)
                self._emit("move_why_now", {"key": job["key"], **answer})
            except Exception as exc:
                logger.exception("why it works now failed")
                self._bury()
                self._emit("move_why_now", {"key": job["key"], "error": str(exc)})
            finally:
                now = time.monotonic()
                self.timings.append((now - job["t0"], now - t1))
        self._bury()


class WhyNowMixin:
    """"Why it works now": Server's method for it, mixed into sidecar/main.py's Server."""

    _why_now: WhyNowRunner | None = None

    def _why_now_runner(self) -> WhyNowRunner:
        if self._why_now is None:
            self._why_now = WhyNowRunner()
        return self._why_now

    def rpc_move_why_now(self, gameId: int, ply: int, key: str, runId: int | None = None) -> dict:
        """Review: "why it works now" for his move at *ply* (G, his good move) or his missed chance there (C), in the sets
        config.WHY_NOW_SETS shows: {"sentence", "marks", "kind"}, or {"none": true}, at once where known; else {"pending": true}
        and a `move_why_now` event for *key* when the test's searches are done."""
        from zugzwang import config as C
        from zugzwang.core.why_now import item as IT
        run = self._db.load_review_run(int(gameId), runId)
        if run is None:
            return {"key": key, "none": True}
        cache = ("review", run.id, int(ply))
        runner = self._why_now_runner()
        known = runner.known(cache)
        if known is not None:
            return {"key": key, **known}
        by_ply = {ma.ply: ma for ma in self._db.load_move_analyses(run.id)}
        rec = self._db.get_game(int(gameId))
        item = IT.read_item(by_ply, int(ply), run.final_lines, rec.player_color if rec is not None else None, C.WHY_NOW_SETS)
        if item is None:
            runner.keep(cache, {"none": True})
            return {"key": key, "none": True}
        runner.submit({"key": key, "cache": cache, "item": item})
        return {"key": key, "pending": True}

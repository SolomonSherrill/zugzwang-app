"""COST-3 C (EXPLANATIONS.md "COST-3"): what a move's line costs, in Review's card and under the move in Review and Analysis, and COST-5's
sentence, in every build since SHIP-2 C (config.COST_SETS; the frontend's switch is build.SHOW_COST). The texts are `zugzwang/core/cost/item.py`'s: COST-3's sets
and COST-4's (a good move, a missed chance; EXPLANATIONS.md "COST-4 E"), and COST-5's (a middlegame mistake: what it allowed).

No card waits on the engine. `move_cost` and `move_cost_line` answer at once: the texts where no search is needed (or they are known),
"none" where the move is in no set the app shows, else "pending"; a pending move's reads (the depth-18 end read, COST-1's P6; depth-14 searches for COST-5's test and for
whether COST-3's cost was there before the move, COST-6 F; the depth-22 stable read, CHECK-2's, only with `cards.NEAR` off) run on a thread and an engine of their own ("Cost engine"), the newest
move first, and the texts arrive as a `move_cost` event carrying the key the frontend asked with. Until then the card shows what it
shows today. The reads are kept by position; the texts by move, for the sidecar's life.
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

#: the methods: each answers "not available" where every set's switch is off (config.COST_SETS empty; sidecar/main.py's dispatch)
COST_METHODS: frozenset = frozenset({"move_cost", "move_cost_line"})
NOT_AVAILABLE = "The move's cost is not available in this build of Zugzwang."
#: the engine is closed after this many seconds without a job (reopened on the next)
IDLE_S = 300.0
#: texts and reads kept (by move; by position)
KEEP = 4000
#: COST-5's test: the depth and the cap its tools measured it at
TEST_DEPTH, TEST_SECONDS = 14, 20.0


class CostRunner:
    """One thread, one engine. `submit(job)` queues a move's item; its texts arrive as a `move_cost` event. The newest job goes
    first (the move on the board); a job for a key already waiting replaces it."""

    def __init__(self, engine_starter=None, emit=common._emit) -> None:
        self._start_engine = engine_starter or _analysis_engine_starter("Cost engine")
        self._emit = emit
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._jobs: OrderedDict[str, dict] = OrderedDict()
        self._engine = None
        self._thread: threading.Thread | None = None
        self._quit = False
        self.texts: OrderedDict[tuple, dict] = OrderedDict()
        self._end: OrderedDict[str, tuple] = OrderedDict()
        self._stable: OrderedDict[str, tuple] = OrderedDict()
        self._tests: OrderedDict[tuple, dict] = OrderedDict()
        self._many: OrderedDict[tuple, list] = OrderedDict()
        #: (seconds from submit to the event, seconds searching) per job done, for the timing (tools/cost3/timing.py)
        self.timings: list[tuple[float, float]] = []

    def known(self, cache: tuple) -> dict | None:
        with self._lock:
            return self.texts.get(cache)

    def keep(self, cache: tuple, texts: dict) -> None:
        with self._lock:
            self.texts[cache] = texts
            self.texts.move_to_end(cache)
            while len(self.texts) > KEEP:
                self.texts.popitem(last=False)

    def submit(self, job: dict) -> None:
        job["t0"] = time.monotonic()
        with self._cond:
            self._jobs.pop(job["key"], None)
            self._jobs[job["key"]] = job
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="move-cost", daemon=True)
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
                self._engine.configure({"Threads": 1, "Hash": 16})
            except Exception:
                logger.warning("Cost engine: could not set one thread and 16 MB")
        return self._engine

    def _bury(self) -> None:
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None

    def _read(self, cache: OrderedDict, board, depth: int, hash_mb: int, seconds: float):
        import chess.engine
        k = board.fen()
        with self._lock:
            if k in cache:
                return cache[k]
        eng = self._engine_now()
        if hash_mb != 16:
            eng.configure({"Hash": hash_mb})
        try:
            info = eng.analyse(board, chess.engine.Limit(depth=depth, time=seconds), game=object())
        finally:
            if hash_mb != 16:
                eng.configure({"Hash": 16})
        s = info["score"].relative
        out = (s.score(), s.mate())
        with self._lock:
            cache[k] = out
            while len(cache) > KEEP:
                cache.popitem(last=False)
        return out

    def _depth14(self, fen: str) -> list[dict]:
        """A position's lines as the label worker searches it (`move_labels.search_position`), on this runner's engine."""
        from zugzwang.core import move_labels as ML
        return ML.search_position(self._engine_now(), fen)

    def end_search(self, board):
        from zugzwang.core.cost import events1 as EV1
        return self._read(self._end, board, EV1.END_DEPTH, EV1.END_HASH_MB, EV1.END_SECONDS)

    def stable_search(self, board):
        from zugzwang.core import line_check as LC
        return self._read(self._stable, board, LC.STABLE_DEPTH, LC.STABLE_HASH_MB, LC.STABLE_SEARCH_SECONDS)

    def test_search(self, board, move=None) -> dict:
        """COST-5's test (`allowed.judge`) and COST-6 F's (`item.there`): the best move, or *move* alone, at depth 14, as its tools searched (tools/cost5/engine.py)."""
        import chess.engine
        k = (board.fen(), move.uci() if move else "")
        with self._lock:
            if k in self._tests:
                return self._tests[k]
        info = self._engine_now().analyse(board, chess.engine.Limit(depth=TEST_DEPTH, time=TEST_SECONDS), game=object(),
                                          root_moves=[move] if move else None)
        s = info["score"].relative
        out = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
        with self._lock:
            self._tests[k] = out
            while len(self._tests) > KEEP:
                self._tests.popitem(last=False)
        return out

    def many_search(self, board, n: int) -> list[dict]:
        """CHAIN-1's proof (config.CHAIN): the *n* best moves, as its tools searched (tools/chain1/common.py)."""
        import chess.engine
        from zugzwang.core.chain import prove as PR
        k = (board.fen(), n)
        with self._lock:
            if k in self._many:
                return self._many[k]
        out = []
        for info in self._engine_now().analyse(board, chess.engine.Limit(depth=PR.DEPTH, time=PR.SECONDS), game=object(), multipv=n):
            s = info["score"].relative
            out.append({"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]})
        with self._lock:
            self._many[k] = out
            while len(self._many) > KEEP:
                self._many.popitem(last=False)
        return out

    def answer(self, job: dict) -> dict:
        """The job's texts, its searches made (kept by position, so a call made again repeats none of them); a job's "chain" (CHAIN-1) is asked where the cost says nothing."""
        out = self._cost_texts(job) if job.get("item") is not None or "make" in job else {"none": True}
        if job.get("chain") is None or out.get("sentence") or out.get("line"):
            return out
        from zugzwang.core.chain import app as CH
        return CH.texts(job["chain"], self.many_search, self.test_search) or out

    def _cost_texts(self, job: dict) -> dict:
        from zugzwang.core.cost import item as IT
        if job.get("item") is None:
            # Analysis with a position its label worker has not searched (a saved board's labels come back without
            # their searches): searched here at the label worker's depth, then the item made
            job["item"] = job["make"](self._depth14)
            if job["item"] is None:
                return {"none": True}
        return present(job, IT.say(IT.fill(job["item"], self.end_search, self.stable_search, self.test_search)))

    def _run(self) -> None:
        # a job: {"key", "cache", "item"} or, for Analysis without its searches, {"key", "cache", "item": None, "make": fn(search)}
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
                texts = self.answer(job)
                self.keep(job["cache"], texts)
                self._emit("move_cost", {"key": job["key"], **texts})
            except Exception as exc:
                logger.exception("the move's cost failed")
                self._bury()
                self._emit("move_cost", {"key": job["key"], "error": str(exc)})
            finally:
                now = time.monotonic()
                self.timings.append((now - job["t0"], now - t1))
        self._bury()


def present(job: dict, texts: dict) -> dict:
    """The texts as the frontend takes them: Review's sentence and line; Analysis's line without the move's name (`lineBody`),
    which is COST-5's sentence where it speaks (Analysis has no card); "marks" (SHIP-2 D) with any text that names a move, and "instead"."""
    from zugzwang.core.cost import item as IT
    it = job["item"]
    m5 = texts.get("m5")
    out = {"sentence": texts["sentence"], "line": texts["line"],
           "lineBody": IT.body(texts["sentence"] if m5 else texts["line"], it["fen"], it["uci"]), "form": texts["form"]}
    if texts["marks"] is not None:
        out["marks"] = texts["marks"]
    if texts["marks"] is not None or texts["instead"]:
        out["instead"] = texts["instead"]
    return out


class CostMixin:
    """The move's cost: Server's methods for it, mixed into sidecar/main.py's Server."""

    _cost: CostRunner | None = None

    def _cost_runner(self) -> CostRunner:
        if self._cost is None:
            self._cost = CostRunner()
        return self._cost

    def _cost_answer(self, key: str, cache: tuple, item: dict | None, chain: dict | None = None) -> dict:
        from zugzwang.core.cost import item as IT
        if item is None and chain is None:
            self._cost_runner().keep(cache, {"none": True})
            return {"key": key, "none": True}
        runner = self._cost_runner()
        job = {"key": key, "cache": cache, "item": item, "chain": chain}
        if item is not None and not IT.pending(item):
            texts = present(job, IT.say(item))
            if chain is None or texts["sentence"] or texts["line"]:
                runner.keep(cache, texts)
                return {"key": key, **texts}
        runner.submit(job)
        return {"key": key, "pending": True}

    def rpc_move_cost(self, gameId: int, ply: int, key: str, runId: int | None = None) -> dict:
        """Review: the cost of the stored move at *ply* (his moves only): the sentence after the card (an opening or endgame mistake; COST-4:
        a good move, a missed chance; COST-5: a middlegame mistake)
        and the good-and-bad line under the move (a bad move). At once where no search is needed or the texts are known; else
        {"pending": true} and a `move_cost` event for *key* when the reads are done."""
        from zugzwang.core.cost import item as IT
        run = self._db.load_review_run(int(gameId), runId)
        if run is None:
            return {"key": key, "none": True}
        rec = self._db.get_game(int(gameId))
        # UX-2 C: a game he turned off has no move of his (None), as a game whose side is unknown; the side is in the
        # cache's key, so turning the game off or on never answers with the texts of the other voice
        side = rec.player_color if rec is not None and getattr(rec, "mine", 1) else None
        cache = ("review", run.id, int(ply), side)
        known = self._cost_runner().known(cache)
        if known is not None:
            return {"key": key, **known}
        by_ply = {ma.ply: ma for ma in self._db.load_move_analyses(run.id)}
        # not his move, not a bad one: nothing, without working out today's card
        if IT.read_item(by_ply, int(ply), run.final_lines, side, None) is None and \
                getattr(by_ply.get(int(ply)), "classification", None) not in IT.MISTAKES:
            return {"key": key, "none": True}
        card = self.rpc_explain_move(int(gameId), int(ply), run.id).get("card") or {}
        item = IT.read_item(by_ply, int(ply), run.final_lines, side, card.get("sentence"), card.get("source"))
        from zugzwang.core.chain import app as CH
        return self._cost_answer(key, cache, item, CH.read(by_ply, int(ply), run.final_lines, side, card.get("sentence")))

    def rpc_move_cost_line(self, key: str, startFen: str, moves: list, index: int, label: str) -> dict:
        """Analysis: the good-and-bad line of move *index* of the line from *startFen* (a bad label, final), from the label worker's
        depth-14 searches of the positions before and after it; a position it has not searched (a saved board's labels) is searched
        on the runner's thread and engine at the label worker's depth. At once or pending, as `move_cost`."""
        import chess
        from zugzwang.core import move_labels as ML
        from zugzwang.core.cost import item as IT
        from zugzwang.core.review_extras import phase_of_plies
        moves = [str(u) for u in moves]
        i = int(index)
        fens = ML.positions(startFen, moves)
        if not 0 <= i < len(moves):
            return {"key": key, "none": True}
        # the phase is read from the whole path, and M5 speaks in the middlegame only: the same move by another path is another answer
        phase = phase_of_plies(fens[:i + 1])[i]
        cache = ("analysis", fens[i], moves[i], str(label), phase)
        known = self._cost_runner().known(cache)
        if known is not None:
            return {"key": key, **known}
        if not IT.line_asked(str(label), phase):
            return {"key": key, "none": True}
        before, after = self._labels.searched(fens[i]), self._labels.searched(fens[i + 1])
        prev = None
        if i > 0:
            pb, pm = chess.Board(fens[i - 1]), chess.Move.from_uci(moves[i - 1])
            prev = chess.square_name(pm.to_square) if pb.is_capture(pm) else None
        if before is None or after is None:
            # checker C: a saved board's labels come back final without their searches; the runner searches what is missing
            def make(search, fb=fens[i], fa=fens[i + 1], b0=before, a0=after):
                return IT.line_item(fb, moves[i], str(label), b0 if b0 is not None else search(fb),
                                    a0 if a0 is not None else search(fa), phase, prev)
            self._cost_runner().submit({"key": key, "cache": cache, "item": None, "make": make})
            return {"key": key, "pending": True}
        item = IT.line_item(fens[i], moves[i], str(label), before, after, phase, prev)
        return self._cost_answer(key, cache, item)

"""Review and Analysis: a game's moves and analysis, the cards, the report, the extras, a game analysed on request, and
the live engine on a position (the lines, labels on dragged moves, threats, Try it).

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import io
import json
import logging
import queue
import threading
import time
from pathlib import Path

import chess.pgn

import zugzwang.config as C
from zugzwang.core import (
    card as card_mod, coach as coach_core, explain_brilliant, labelling, provenance, real_guard, review_extras as RX, timeline as timeline_core,
)
from zugzwang.core.analysis import analyze_game_plies, analyze_position_multipv
from zugzwang.core.brilliant_backfill import only_move_sentence
from zugzwang.core.card import build_card
from zugzwang.core.classification import PlyScore
from zugzwang.core.compose import explain_ply_full
from zugzwang.core.database import Database, IncompleteRun, MoveAnalysis
from zugzwang.core.engine_locator import find_stockfish
from zugzwang.core.engine_supervisor import bury, is_engine_death, SupervisedEngine
from zugzwang.core.explain import RULE_VERSION, stored_ply_row
from zugzwang.core.explain_ideas import parry_silenced
from zugzwang.core.explain_text import UNKNOWN_SIDE
from zugzwang.core.game_report import build_report, opening_exit, opening_sentence
from zugzwang.core.openings import OpeningsBook
from zugzwang.core.patterns import facts_row
from zugzwang.core.positions import legal_board
from zugzwang.core.retry import judge as judge_try
from zugzwang.core.themes import THEMES_VERSION

from features import common
from features.engine import EngineBudget, _analysis_engine_starter, _death_message
from features.games import _game_dict
from features.records import _stamp_brilliant, _write_pattern_facts

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


def _side(rec) -> str | None:
    """His side in *rec*, or None: unknown (O5), or a game he turned off (UX-2 C, "This is my game": `games.mine` 0)."""
    if rec is None or not getattr(rec, "mine", 1):
        return None
    return rec.player_color if rec.player_color in ("white", "black") else None


def _voice(rec) -> str | None:
    """The side the card, its effects line and the explanation speak to: his (`_side`), else `UNKNOWN_SIDE`, the
    sides' names, never "you" (a game whose side is unknown, O5, or that is not his, UX-2 C); None with no game."""
    if rec is None:
        return None
    return _side(rec) or UNKNOWN_SIDE


def _stored_nulls(ro, run_id: int, fp: str | None, plies: list[int]) -> dict[int, dict] | None:
    """The run's stored null-search results by ply (FIX-1 B), when its stored row was computed from the same inputs
    (`inputs_fp` equal to *fp*) at the standard depth and holds every ply in *plies*; else None (search them)."""
    if fp is None:
        return None
    nj, stored_fp = ro.coach_stored_nulls(run_id)
    if not nj or stored_fp != fp:
        return None
    try:
        d = json.loads(nj)
    except ValueError:
        return None
    if int(d.get("depth") or 0) != C.ANALYSIS_STANDARD_DEPTH:
        return None
    got = {int(k): v for k, v in (d.get("plies") or {}).items()}
    if any(p not in got for p in plies):
        return None
    return got


class AnalysisRunner:
    """AnalysisWorker's contract on a plain thread: separate engine from live
    play so the user can keep playing while a game is analysed. Results are
    marshalled back to the app thread (which owns the DB) via post_call."""

    def __init__(self, post_call, budget: EngineBudget | None = None) -> None:
        self._jobs: queue.Queue = queue.Queue()
        self._engine = SupervisedEngine(_analysis_engine_starter("Analysis engine"),
                                        label="analysis engine")
        self._cancel = False
        self._stopping = False
        self._post = post_call
        self._budget = budget
        self.games_pending = 0      # queued or running game analyses (BOOK-DL refuses a switch)
        threading.Thread(target=self._run, name="analysis", daemon=True).start()

    def analyze_game(self, game_id: int, run_id: int, pgn: str, depth: int,
                     openings: OpeningsBook | None, on_event, ratings=None) -> None:
        self.games_pending += 1
        self._jobs.put(("game", (game_id, run_id, pgn, depth, openings, on_event, ratings)))

    #: Runs per refill job. Each job re-queues the rest behind it, so a game the user asks
    #: to analyse waits for one batch at most (about 2 s on the owner's games), not the lot.
    FACTS_BATCH = 25

    def refill_facts(self, db_path: Path, run_ids: list[int], on_rows, on_done) -> None:
        """R6-REFILL (PATTERNS.md §6c): compute missing or stale pattern facts in the
        background, on this thread, with its own read-only connection. *on_rows(rows)* and
        *on_done(stats)* are posted to the app thread, which owns the writing connection."""
        stats = {"runs": len(run_ids), "computed": 0, "t0": time.monotonic()}
        self._jobs.put(("facts", (db_path, list(run_ids), on_rows, on_done, stats, None)))

    #: Runs per coach refill job: about 16 null-move searches each at depth 14 (COACH-1 B measured
    #: the cost), so a game the user asks to analyse waits for a few seconds at most.
    COACH_BATCH = 5

    def refill_coach(self, db_path: Path, run_ids: list[int], on_rows, on_done) -> None:
        """COACH-1 C: the coach's moments for runs that have none (or an old version), in the background,
        on this thread and engine (the parried threats need one search per ply, core/coach.py)."""
        stats = {"runs": len(run_ids), "computed": 0, "t0": time.monotonic()}
        self._jobs.put(("coach", (db_path, list(run_ids), on_rows, on_done, stats, None)))

    #: Runs per brilliant backfill job (BRIL-3 C). Most runs have no candidate and cost a labelling pass (tens of ms);
    #: a candidate costs a depth-22 search (BRIL-2 measured a median of 2.1 s, a maximum of 16.7 s), so a game the user
    #: asks to analyse waits for one batch at most.
    BRILLIANT_BATCH = 10
    #: While an interactive screen is open (Play, Review, Puzzles: EngineBudget), the backfill waits this long and looks
    #: again, so its depth-22 searches never compete with the screen the user is on.
    BRILLIANT_YIELD_S = 5.0

    def refill_brilliant(self, db_path: Path, run_ids: list[int], on_result, on_done,
                         interactive=lambda: False, on_pause=lambda paused: None) -> None:
        """BRIL-3 C: BR-F's verification search, BR-H's capture searches (ANALYSIS-2 E) and M1's proof for complete runs that lack them
        (core/brilliant_backfill.py), on this thread and engine, a batch at a time behind any game analysis, waiting
        while *interactive()* says a screen needs the engines. *on_result(result)* (one per run) and *on_done(stats)*
        are posted to the app thread, which writes."""
        stats = {"runs": len(run_ids), "done": 0, "candidates": 0, "searches": 0, "searchSeconds": 0.0,
                 "proofs": 0, "proven": 0, "failed": 0, "t0": time.monotonic()}
        # BOARD-2 E1: *on_pause(True)* on each wait for a screen, *on_pause(False)* when it goes on (app thread)
        self._brilliant_on_pause = on_pause
        self._jobs.put(("brilliant", (db_path, list(run_ids), on_result, on_done, stats, None, interactive)))

    def _do_brilliant(self, db_path, todo, on_result, on_done, stats, ro, interactive) -> None:
        from zugzwang.core import brilliant_backfill as BB
        if self._stopping:
            if ro is not None:
                ro.close()
            return
        payload = (db_path, todo, on_result, on_done, stats, ro, interactive)
        on_pause = getattr(self, "_brilliant_on_pause", None) or (lambda paused: None)
        if interactive():
            # yield: look again later, behind whatever is queued then (a timer, never a sleep on this thread); the
            # activity line says it is paused (BOARD-2 E1): each wait reports, and the server sends it on only when the
            # screen named changes (Review, then Play)
            stats["paused"] = True
            self._post(lambda: on_pause(True))
            t = threading.Timer(self.BRILLIANT_YIELD_S, lambda: self._jobs.put(("brilliant", payload)))
            t.daemon = True
            t.start()
            return
        if stats.pop("paused", False):
            self._post(lambda: on_pause(False))
        if ro is None:
            ro = Database(db_path, read_only=True)
        batch, rest = todo[:self.BRILLIANT_BATCH], todo[self.BRILLIANT_BATCH:]
        for i, run_id in enumerate(batch):
            if self._stopping or interactive():
                rest = batch[i:] + rest
                break
            try:
                loaded = BB.load_run(ro, run_id)
                if loaded is None:
                    stats["done"] += 1
                    continue
                plies, final, ratings = loaded
                res = BB.compute_run(plies, final, ratings, run_id, self._engine,
                                     interrupted=lambda: self._stopping)
            except Exception:
                logger.exception("brilliant backfill for run %s not computed", run_id)
                stats["failed"] += 1
                stats["done"] += 1
                continue
            stats["done"] += 1
            stats["candidates"] += len(res.candidates)
            stats["searches"] += res.searches
            stats["searchSeconds"] = round(stats["searchSeconds"] + res.seconds, 1)
            stats["proofs"] += len(res.proofs)
            stats["proven"] += sum(1 for p in res.proofs.values() if p.get("proven"))
            stats["failed"] += int(res.failed)
            self._post(lambda r=res, d=stats["done"]: on_result(r, d))
        if rest and not self._stopping:
            self._jobs.put(("brilliant", (db_path, rest, on_result, on_done, stats, ro, interactive)))
            return
        ro.close()
        stats["seconds"] = round(time.monotonic() - stats.pop("t0"), 1)
        self._post(lambda st=dict(stats): on_done(st))

    def cancel(self) -> None:
        self._cancel = True

    def shutdown(self) -> None:
        self._cancel = True
        self._stopping = True
        self._jobs.put(("quit", None))

    # ── worker thread ─────────────────────────────────────────────────────────

    def _coach_row(self, ro: Database, run_id: int) -> tuple | None:
        # FIX-B11 B (W32): the fingerprint of the rows read, taken before they are read, so a write landing between
        # leaves the stored fingerprint the older one and the next refill computes the run again
        fp = ro.coach_input_fingerprints([run_id]).get(run_id)
        info = ro.coach_run_inputs(run_id)
        if info is None:
            return None
        colour, final_json = info
        plies = ro.load_move_analyses(run_id)
        # FIX-B11 B: one engine game identity for the run's null searches, so python-chess sends `ucinewgame` (a cleared
        # hash) once, before the first: the moments are a function of the run alone, whatever was searched before it
        this_run = object()
        final = json.loads(final_json) if final_json else []
        null_lines: dict[int, list[str]] = {}
        kept: dict[int, dict] = {}         # TIMELINE-1 (owner decision 1): every null-search result, kept
        todo = [(i, fen) for i in coach_core.user_plies(plies, colour)
                if (fen := coach_core.needs_null_search(plies, i)) is not None]
        # FIX-1 B: a coach version bump with the run's inputs unchanged reuses its stored null searches (they are a
        # function of the run alone since FIX-B11: one engine game identity per run), when every one is there
        stored = _stored_nulls(ro, run_id, fp, [plies[i].ply for i, _ in todo])
        if stored is not None:
            for i, _ in todo:
                r = stored[plies[i].ply]
                null_lines[i] = list(r.get("pv") or [])
                kept[plies[i].ply] = {"pv": list(r.get("pv") or []), "cp": r.get("cp"), "mate": r.get("mate")}
        else:
            for i, fen in todo:
                res = self._engine.analyse(chess.Board(fen),
                                           chess.engine.Limit(depth=C.ANALYSIS_STANDARD_DEPTH), game=this_run)
                null_lines[i] = [m.uci() for m in res.get("pv", [])]
                kept[plies[i].ply] = timeline_core.null_result(res, null_lines[i])
        moments = coach_core.moments_for_run(plies, final, colour, null_lines)
        return (run_id, coach_core.COACH_VERSION, THEMES_VERSION,
                json.dumps([m.to_dict() for m in moments]),
                timeline_core.null_payload(C.ANALYSIS_STANDARD_DEPTH, kept), fp)

    def _do_coach(self, db_path, todo, on_rows, on_done, stats, ro) -> None:
        if self._stopping:
            if ro is not None:
                ro.close()
            return
        if ro is None:
            ro = Database(db_path, read_only=True)
        batch, rest = todo[:self.COACH_BATCH], todo[self.COACH_BATCH:]
        rows = []
        for run_id in batch:
            try:
                row = self._coach_row(ro, run_id)
            except Exception:
                logger.exception("coach moments for run %s not computed", run_id)
                continue
            if row is not None:
                rows.append(row)
        stats["computed"] += len(rows)
        if rows:
            self._post(lambda r=rows: on_rows(r))
        if rest and not self._stopping:
            self._jobs.put(("coach", (db_path, rest, on_rows, on_done, stats, ro)))
        else:
            ro.close()
            stats["seconds"] = round(time.monotonic() - stats.pop("t0"), 1)
            self._post(lambda: on_done(stats))

    def _run(self) -> None:
        while True:
            kind, payload = self._jobs.get()
            if kind == "quit":
                self._engine.quit()
                return
            try:
                if kind == "game":
                    try:
                        self._do_game(*payload)
                    finally:
                        self.games_pending -= 1
                elif kind == "facts":
                    self._do_facts(*payload)
                elif kind == "coach":
                    self._do_coach(*payload)
                elif kind == "brilliant":
                    self._do_brilliant(*payload)
            except Exception as exc:
                if kind == "coach":
                    logger.exception("coach refill failed")
                    continue
                if kind == "brilliant":
                    logger.exception("brilliant backfill failed")
                    continue
                if kind == "facts":
                    logger.exception("pattern facts refill failed")
                    continue
                logger.exception("analysis job failed")
                common._emit("analysis_error", {"message": str(exc)})

    def _do_facts(self, db_path, todo, on_rows, on_done, stats, ro) -> None:
        if self._stopping:
            if ro is not None:
                ro.close()
            return
        if ro is None:
            ro = Database(db_path, read_only=True)
        batch, rest = todo[:self.FACTS_BATCH], todo[self.FACTS_BATCH:]
        rows = []
        for run_id in batch:
            try:
                row = facts_row(ro, run_id)
            except Exception:
                logger.exception("pattern facts for run %s not computed", run_id)
                continue
            if row is not None:
                rows.append(row)
        stats["computed"] += len(rows)
        if rows:
            self._post(lambda r=rows: on_rows(r))
        if rest and not self._stopping:
            # Behind anything queued meanwhile: a game analysis waits one batch at most.
            self._jobs.put(("facts", (db_path, rest, on_rows, on_done, stats, ro)))
            return
        ro.close()
        stats["seconds"] = round(time.monotonic() - stats.pop("t0"), 1)
        self._post(lambda st=dict(stats): on_done(st))

    def _do_game(self, game_id, run_id, pgn, depth, openings, on_event, ratings=None) -> None:
        # The supervisor restarts a dead engine itself; touching `.engine` here only
        # surfaces a missing binary before the first ply.
        self._engine.engine
        engine = self._engine
        self._cancel = False  # reset at job start, as AnalysisWorker.start does
        if self._budget is not None:
            self._budget.reanalysis(True)
        try:
            for event in analyze_game_plies(
                engine, pgn, depth, openings=openings,
                is_cancelled=lambda: self._cancel, ratings=ratings,
            ):
                # bind via default arg — the app thread saves to DB and emits
                self._post(lambda ev=event: on_event(game_id, run_id, ev))
        finally:
            if self._budget is not None:
                self._budget.reanalysis(False)


class FenAnalysisRunner:
    """Live analysis of the one position the user is looking at.

    Its own thread and its own engine, because it used to share both with whole-game
    analysis: ask for a variation while a game is being analysed and the request sat
    behind every remaining ply of that game. Nothing about the two jobs makes them
    want the same queue — one is a background sweep the user is not waiting on, the
    other is the position in front of them.

    **One slot, not a queue.** A FIFO would faithfully analyse every position the
    user stepped through on the way to the one they stopped at, each at depth 18,
    and hand back answers for positions they had already left. Requests are
    coalesced instead: the newest wins and a superseded search is stopped mid-flight
    rather than run out and discarded, which is what makes stepping through a line
    cost roughly one search instead of one per step. `review/scratch/fen_queue_cost.py`
    measures both.

    A superseded search emits nothing at all. Letting it emit and having the webview
    filter by fen would mean the panel briefly shows the eval of a position that is
    no longer on the board.

    **Judging a Try is a second slot**, served first and *not* superseded by position
    requests: playing the Try move puts a new position on the board, which asks for
    live analysis at once, and in a one-slot runner that would cancel the judgement
    it was waiting for. Only a newer judgement (or shutdown) supersedes one.
    """

    def __init__(self) -> None:
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()
        self._pending: tuple[int, str] | None = None
        self._generation = 0
        self._judge_pending: tuple[int, str, str] | None = None
        self._judge_generation = 0
        self._threat_pending: tuple[int, str] | None = None
        self._threat_generation = 0
        self._quit = False
        self._searching = False         # a position, Try or threat search in hand (CLEAN-1 G1: `busy`)
        self._wake = threading.Event()
        # ANALYSIS-2 C: brilliant's depth-22 checks of dragged moves, run only while no live search waits
        from zugzwang.core.label_runner import Background
        self.bg = Background()
        threading.Thread(target=self._run, name="fen-analysis", daemon=True).start()

    def analyze(self, fen: str) -> int:
        """Supersede whatever is in flight with `fen`. Returns its generation."""
        with self._lock:
            self._generation += 1
            gen = self._generation
            self._pending = (gen, fen)
        self._wake.set()
        return gen

    def superseded(self, gen: int) -> bool:
        with self._lock:
            return gen != self._generation

    def judge(self, fen: str, uci: str) -> int:
        """Queue a Try judgement; supersedes only an earlier judgement. Returns its token."""
        with self._lock:
            self._judge_generation += 1
            token = self._judge_generation
            self._judge_pending = (token, fen, uci)
        self._wake.set()
        return token

    def _judge_superseded(self, token: int) -> bool:
        with self._lock:
            return self._quit or token != self._judge_generation

    def threat(self, fen: str) -> int:
        """Queue a Show-threat search (BOARD-1 B8); supersedes only an earlier one. Returns its token."""
        with self._lock:
            self._threat_generation += 1
            token = self._threat_generation
            self._threat_pending = (token, fen)
        self._wake.set()
        return token

    def _threat_superseded(self, token: int) -> bool:
        with self._lock:
            return self._quit or token != self._threat_generation

    def shutdown(self) -> None:
        with self._lock:
            self._quit = True
            self._generation += 1  # stops a search that is already running
        self._wake.set()

    # ── worker thread ─────────────────────────────────────────────────────────

    def _bg_busy(self) -> bool:
        return self._wake.is_set() or self._quit

    def busy(self) -> bool:
        """A position search, a Try judgement or a threat search is asked for or running: what the trainer's background
        check yields to (CLEAN-1 G1, OPEN-6 Gaps 2), as it yields to the Analysis board's `LiveStream.busy`. The runner's
        own brilliant checks (`bg`) do not count: they are background work too."""
        with self._lock:
            return (self._searching or self._pending is not None or self._judge_pending is not None
                    or self._threat_pending is not None)

    def _run(self) -> None:
        while True:
            with self._lock:
                self._searching = False
            if not self._wake.is_set() and not self._quit and self.bg.pending():
                try:
                    self.bg.run_one(self._ensure_engine(), self._bg_busy)
                except Exception as exc:
                    self._failed(exc)
                continue
            self._wake.wait(0.2)
            if not self._wake.is_set() and not self._quit:
                continue
            with self._lock:
                self._wake.clear()
                if self._quit:
                    break
                judge = self._judge_pending
                self._judge_pending = None
                threat = None if judge is not None else self._threat_pending
                if judge is None:
                    self._threat_pending = None
                job = None if judge is not None or threat is not None else self._pending
                if judge is None and threat is None:
                    self._pending = None
                self._searching = judge is not None or threat is not None or job is not None
            if threat is not None:
                # a position request that arrived meanwhile waits for the next pass
                self._wake.set()
                try:
                    self._do_threat(*threat)
                except Exception as exc:
                    logger.exception("the threat search failed")
                    common._emit("threat_found", {"token": threat[0], "fen": threat[1], "error": self._failed(exc)})
                continue
            if judge is not None:
                # A position request that arrived meanwhile waits for the next pass.
                self._wake.set()
                try:
                    self._do_judge(*judge)
                except Exception as exc:
                    logger.exception("judging a try failed")
                    common._emit("move_judged", {"token": judge[0],
                                          "error": self._failed(exc)})
                continue
            if job is None:
                continue
            try:
                self._do_fen(*job)
            except Exception as exc:
                logger.exception("fen analysis failed")
                # fen: tells a live position's failure from a game analysis's (UI-BUILD-3 C)
                common._emit("analysis_error", {"fen": job[1], "message": self._failed(exc)})
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None

    def _ensure_engine(self) -> chess.engine.SimpleEngine:
        if self._engine is None:
            self._engine = _analysis_engine_starter("Live-analysis engine")()
        return self._engine

    def _failed(self, exc: Exception) -> str:
        """The message for a failed request. A dead engine is replaced now, so the next
        request works — it used to be kept, and every later request failed with
        "engine event loop dead" until the app restarted (VAL-DEATH). The request in
        hand is not retried: the user is looking at it and can ask again."""
        if not is_engine_death(exc):
            return str(exc)
        code = bury(self._engine)
        self._engine = None
        try:
            self._ensure_engine()
            return (f"The engine stopped unexpectedly (exit code {code}) and has been "
                    "restarted — try again.")
        except Exception as again:
            return f"The engine stopped unexpectedly and could not be restarted: {again}"

    def _do_judge(self, token: int, fen: str, uci: str) -> None:
        verdict = judge_try(self._ensure_engine(), fen, uci,
                            is_cancelled=lambda: self._judge_superseded(token))
        if verdict is None or self._judge_superseded(token):
            return
        common._emit("move_judged", {"token": token, "fen": fen, **verdict})

    def _do_threat(self, token: int, fen: str) -> None:
        """Show threat (BOARD-1 B8): the move the opponent would play if it were their turn, by a null-move search
        on the analysis engine. Nothing in check (the null move is illegal there)."""
        board = legal_board(fen)
        if board.is_check():
            common._emit("threat_found", {"token": token, "fen": fen, "uci": None, "reason": "check"})
            return
        board.push(chess.Move.null())
        passed = chess.Board(board.fen())
        if not passed.is_valid() or passed.is_game_over():
            common._emit("threat_found", {"token": token, "fen": fen, "uci": None, "reason": "none"})
            return
        engine = self._ensure_engine()
        info = engine.analyse(passed, chess.engine.Limit(depth=C.THREAT_DEPTH))
        if self._threat_superseded(token):
            return
        pv = info.get("pv") or []
        if not pv:
            common._emit("threat_found", {"token": token, "fen": fen, "uci": None, "reason": "none"})
            return
        move = pv[0]
        score = info.get("score")
        pov = score.pov(passed.turn) if score is not None else None
        common._emit("threat_found", {
            "token": token, "fen": fen, "uci": move.uci(), "san": passed.san(move),
            "cp": pov.score() if pov is not None and not pov.is_mate() else None,
            "mate": pov.mate() if pov is not None and pov.is_mate() else None,
            "depth": C.THREAT_DEPTH,
        })

    def _do_fen(self, gen: int, fen: str) -> None:
        self._ensure_engine()
        lines = analyze_position_multipv(
            self._engine, fen, C.ANALYSIS_DEPTH, multipv=3, pv_len=6,
            is_cancelled=lambda: self.superseded(gen),
        )
        if self.superseded(gen):
            return
        top = lines[0] if lines else None
        best_uci = top["uci"][0] if top and top["uci"] else None
        cp = top["cp"] if top else None
        mate = top["mate"] if top else None
        common._emit(
            "fen_analyzed",
            # depth: what Review's engine lines show beside a live line (UI-BUILD-3 C)
            {"fen": fen, "bestUci": best_uci, "cp": cp, "mate": mate, "lines": lines,
             "depth": C.ANALYSIS_DEPTH},
        )


def _ma_dict(ma: MoveAnalysis) -> dict:
    return {
        "ply": ma.ply,
        "playedUci": ma.played_uci,
        "bestUci": ma.best_uci or None,
        "pvUci": ma.pv_uci,
        "scoreBeforeCp": ma.score_before_cp,
        "scoreBeforeMate": ma.score_before_mate,
        "scoreAfterCp": ma.score_after_cp,
        "scoreAfterMate": ma.score_after_mate,
        "classification": ma.classification,
        "isBook": ma.is_book,
        "lines": ma.lines,
    }


class ReviewMixin:
    """Review and Analysis: Server's methods for it, mixed into sidecar/main.py's Server."""

    @property
    def _analysis_jobs(self) -> dict[int, dict]:
        """COACH-2 D: the game analyses in flight by run id (background_jobs); created on first use."""
        return self.__dict__.setdefault("_analysis_jobs_by_run", {})

    # the analysis board's live lines (ANALYSIS-1 C, ruling 3): `core/live_stream.py`, an engine of its own
    def rpc_analysis_live(self, fen: str, maxDepth: int = 24) -> dict:
        """Search *fen* on the analysis board's engine, reporting each depth as `analysis_live` until *maxDepth*
        (Settings' maximum depth) or `analysis_live_stop`. Supersedes the position in flight."""
        legal_board(fen)
        return {"generation": self._analysis_stream().request(fen, max(8, min(60, int(maxDepth))))}

    def _analysis_stream(self):
        live = getattr(self, "_analysis_live", None)
        if live is None:
            from zugzwang.core.live_stream import LiveStream
            live = self._analysis_live = LiveStream(_analysis_engine_starter("Analysis-board engine"), common._emit,
                                                    live14=self._labels.live14)
        return live

    # ── labels on dragged moves and Analysis's moves (ANALYSIS-2 C) ──────────────

    def _label_background(self, screen: str, fn) -> None:
        """Brilliant's depth-22 checks: Analysis's on the label engine itself, at once (OPEN-2 E1: they waited behind the
        live lines' depth 24 on the analysis-board engine, ANALYSIS-2's p50 21.5 s); Review's on its live engine, behind
        its live lines."""
        if screen == "analysis":
            self._labels.submit_check(fn)
        else:
            self._live.bg.submit(fn)

    def _analysis_rating(self) -> int | None:
        """The user's rating for Analysis's moves (`label_runner.user_rating`), read at most every ten minutes."""
        import time as _t
        now = _t.monotonic()
        if self._user_rating is None or now - self._user_rating[0] > 600:
            r = None
            if self._db_path is not None:
                try:
                    from zugzwang.core.explorer import user_ratings
                    from zugzwang.core.label_runner import user_rating
                    r = user_rating(user_ratings(self._db_path))
                except Exception:
                    logger.exception("the user's rating for Analysis's labels")
            self._user_rating = (now, r)
        return self._user_rating[1]

    def rpc_label_line(self, key: str, startFen: str, moves: list[str], fromIndex: int = 0,
                       screen: str = "analysis", gameId: int | None = None) -> dict:
        """Label the moves of a line from *startFen*, from *fromIndex* on, by the game's classifier at depth 14
        (BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2: labels on dragged moves and in Analysis"). Review (*gameId*):
        the positions up to *fromIndex* from the game's stored depth-14 analysis, the side's game rating; Analysis:
        every position searched (the live depth-14 answer when there is one), the user's rating. The labels arrive as
        `move_labels` events for *key*."""
        from zugzwang.core import labelling
        from zugzwang.core import move_labels as ML
        from zugzwang.core.label_runner import Job
        legal_board(startFen)
        moves = [str(u) for u in moves]
        fens = ML.positions(startFen, moves)              # an illegal move raises here
        frm = max(0, min(int(fromIndex), len(moves)))
        rows: list = []
        book_open = True
        ratings = None
        final_lines = None
        if screen == "review" and gameId is not None and self._db is not None:
            con = self._db._conn
            g = con.execute("SELECT source, pgn FROM games WHERE id=?", (int(gameId),)).fetchone()
            if g is not None:
                ratings = labelling.game_ratings(g[0], g[1])
            run = con.execute(
                "SELECT id FROM analysis_runs WHERE game_id=? AND completed_at IS NOT NULL AND engine_name='Stockfish' "
                "AND depth=? ORDER BY id DESC LIMIT 1", (int(gameId), C.ANALYSIS_STANDARD_DEPTH)).fetchone()
            stored = self._db.load_move_analyses(run[0]) if run else []
            prefix = len(stored) >= frm and all(stored[j].played_uci == moves[j] for j in range(frm))
            if prefix and len(stored) > frm and stored[frm].fen_before.split(" ")[:4] == fens[frm].split(" ")[:4]:
                rows = stored[:frm + 1]
                book_open = ML.book_open_after(stored, frm)
            elif prefix and stored and len(stored) == frm:
                # from the game's final position: its stored search is the run's final lines
                fl = con.execute("SELECT final_lines_json FROM analysis_runs WHERE id=?", (run[0],)).fetchone()
                final_lines = json.loads(fl[0]) if fl and fl[0] else None
                rows = list(stored)
                book_open = ML.book_open_after(stored, frm)
            else:
                # no stored analysis of these positions: book open while every earlier move is a book move
                book = self._openings
                b = chess.Board(startFen)
                for u in moves[:frm]:
                    mv = chess.Move.from_uci(u)
                    if book is None or not book.is_book_move(b, mv):
                        book_open = False
                        break
                    b.push(mv)
        else:
            r = self._analysis_rating()
            ratings = (r, r)
            screen = "analysis"
        self._labels.request(Job(key=str(key), screen=screen, start_fen=startFen, moves=moves, from_index=frm,
                                 rows=rows, book_open=book_open, ratings=ratings, final_lines=final_lines))
        return {"ok": True}

    def rpc_analysis_live_stop(self) -> dict:
        live = getattr(self, "_analysis_live", None)
        if live is not None:
            live.stop()
        return {"ok": True}

    def rpc_get_game(self, game_id: int, run_id: int | None = None) -> dict:
        rec = self._db.get_game(game_id)
        if rec is None:
            raise RuntimeError(f"no game with id {game_id}")
        game = chess.pgn.read_game(io.StringIO(rec.pgn))
        if game is None:
            raise RuntimeError("stored PGN could not be parsed")

        board = game.board()
        start_fen = board.fen()
        plies = []
        last_opening: tuple[str, str] | None = None
        for move in game.mainline_moves():
            uci = move.uci()
            san = board.san(move)
            board.push(move)
            if self._openings is not None:
                found = self._openings.name_after(board)
                if found is not None:
                    last_opening = found
            plies.append({
                "san": san,
                "uci": uci,
                "fen": board.fen(),
                "check": board.is_check(),
                "opening": (
                    {"eco": last_opening[0], "name": last_opening[1]}
                    if last_opening else None
                ),
            })

        out = _game_dict(rec)
        out["startFen"] = start_fen
        out["plies"] = plies
        out["white"] = game.headers.get("White", "White")
        out["black"] = game.headers.get("Black", "Black")

        # RUNS-DEPTH: the deepest complete run unless Review asked for another of the game's.
        run = self._db.load_review_run(rec.id, run_id)
        out["runs"] = [{"id": r.id, "depth": r.depth, "engine": r.engine_name,
                        "completedAt": r.completed_at, "standard": r.standard}
                       for r in self._db.list_complete_runs(rec.id)]
        if run is not None:
            analyses = self._db.load_move_analyses(run.id)
            summary = json.loads(run.payload_json or "{}")
            # ACC-FIX C2 (core/real_guard.py): the summary's own accuracies through the same check; a caught one goes to the
            # page as accuracyFault ({side: why}), as a caught column does, which shows "–" and asks for the report
            fault = dict(run.accuracy_fault or {})
            for side in ("white", "black"):
                s = summary.get(side) if isinstance(summary, dict) else None
                if isinstance(s, dict) and s.get("accuracy") is not None and not real_guard.ok("accuracy", s["accuracy"]):
                    fault.setdefault(side, "the summary's accuracy caught when read back: " + real_guard.describe(s["accuracy"]))
                    s["accuracy"] = None
            out["analysis"] = {
                "runId": run.id,
                "depth": run.depth,
                "whiteAccuracy": run.white_accuracy,
                "blackAccuracy": run.black_accuracy,
                "accuracyFault": fault or None,
                "summary": summary,
                "moves": [_ma_dict(ma) for ma in analyses],
            }
        else:
            out["analysis"] = None
        return out

    def rpc_explain_move(self, game_id: int, ply: int, run_id: int | None = None) -> dict:
        """Structured findings plus rendered sentences for one analysed ply.

        Reads the stored row rather than taking the position from the caller. The
        frontend has `fen` and `playedUci` already and could pass them, but then the
        frontend would be assembling the rule layer's inputs — and an omitted engine
        score there is silent, not an error. See `explain_stored_ply`.

        No engine, no network, no state. Cheap enough to serve on demand; see
        `review/scratch/explain_rpc_cost.py` for the measurement behind that.

        The game is loaded for one field, `player_color`, which decides whether a
        sentence about the played move addresses the reader or names the side. The
        stored ply does not carry it.

        *run_id* picks one of the game's complete runs (Review's run switch, RUNS-DEPTH);
        none, the deepest.
        """
        run = self._db.load_review_run(game_id, run_id)
        if run is None:
            return {"ply": ply, "findings": [], "sentences": [], "analysed": False}
        by_ply = {ma.ply: ma for ma in self._db.load_move_analyses(run.id)}
        match = by_ply.get(ply)
        if match is None:
            return {"ply": ply, "findings": [], "sentences": [], "analysed": False}
        rec = self._db.get_game(game_id)
        # The rest of the run: an ignored threat repeated move after move is said in
        # full once, where the lesson is, then "still hanging" (EXPLANATIONS.md); the
        # next ply's line is this move's refutation (stage 2); D1/D3 remember the game.
        rows = {p: {**stored_ply_row(ma), "pv_uci": ma.pv_uci, "lines": ma.lines,
                    "hard_only_move": ma.hard_only_move}
                for p, ma in by_ply.items()}
        record = (self._timeline_record(run.id)
                  if (card_mod.EXPLAIN_IDEAS or card_mod.POS_PLANS or card_mod.EXPLAIN_SETUP) else None)
        full = explain_ply_full(
            rows, ply,
            # A game whose side is unknown names both players (O5).
            _voice(rec),
            final_lines=run.final_lines,
        )
        card = build_card(rows, ply, _voice(rec), full,
                          depth=run.depth, final_lines=run.final_lines,
                          extra=only_move_sentence(match),
                          brilliant=explain_brilliant.of(by_ply, ply, run.final_lines, _voice(rec)),
                          # EXPLAIN-2 C, EXPLAIN-3 C: the event record (read above only while EXPLAIN_IDEAS, POS_PLANS or
                          # EXPLAIN_SETUP is on; the card itself uses it only with EXPLAIN_IDEAS or EXPLAIN_SETUP)
                          record=record)
        return {
            "ply": ply,
            "findings": [f.to_dict() for f in full.findings],
            # Unchanged: the rule layer's sentences only (layer 5).
            "sentences": full.sentences,
            # Layer 5: claims and descriptions in separate arrays, never joined. A claim
            # from the engine's line passed gate P; a description carries no causation.
            # What the Review callout shows: the engine-line claim where there is one
            # (reversed precedence, owner 2026-11-09, provisional), else the rule sentences.
            "claims": [{"type": "claim", "source": src, "text": t,
                        **({"line": list(full.pv_claim_line)} if src == "engine_line" else {})}
                       for src, t in full.shown_claims]
            # BRIL-3 C, M1: "The only move that avoids mate." after them, on a brilliant ply whose stored proof holds;
            # only while ONLY_MOVE_AVOIDS_MATE is on (on since FIX-B9, owner 2026-11-27: BRILLIANT.md "FIX-B9")
            + [{"type": "claim", "source": "avoids_mate", "text": t} for t in [only_move_sentence(match)] if t],
            "descriptions": [{"type": "description", "descriptor": k, "text": str(t)}
                             for k, t in full.descriptions],
            "bestSan": full.best_san,
            "analysed": True,
            "ruleVersion": RULE_VERSION,
            # EXPLAIN-1: the card Review's Moves tab shows and the board draws (core/card.py); null with no claim
            "card": card,
            # EFFECTS-3 B: what the move does ("develops your knight"), from the stored analysis, no engine; null on a book move,
            # with nothing to say, and in a phase the line is not shown in (core/move_effects/line.py)
            "effects_line": self._effects_line(by_ply, ply, run.final_lines, card,
                                               _voice(rec), silenced=bool(full.notes.get("silenced"))
                                               or (card is None and card_mod.EXPLAIN_IDEAS
                                                   and parry_silenced(rows, ply, record, run.final_lines))),
            # EXPLAIN-3 D (owner, 2026-12-01): the plan line of the engine's top line from the position AFTER this move (the
            # position the board shows with this move's card, ply + 1's stored best line), for Review's engine panel; only
            # while POS_PLANS is on, and only with a stored event record (EXPLAIN-2 E's silence reads it)
            "plan": self._panel_plan(rows, ply + 1, run, record) if card_mod.POS_PLANS else None,
            # LEVEL-1 C: on his misses, how often players at his level play the better move, and his time (core/level.py);
            # null without the Maia model, its rows, or for any other move
            "level": self._card_level(game_id, run.id, match, rec),
        }

    def _card_level(self, game_id: int, run_id: int, ma, rec) -> dict | None:
        try:
            side = _side(rec)
            mine = side is not None and ((" w " in ma.fen_before) == (side == "white"))
            out = self._level_for(game_id, run_id, ma.ply, ma.fen_before, ma.played_uci, ma.best_uci,
                                  ma.classification, mine)
            if out is not None:
                out["time"] = self._level_time(rec.pgn, ma.ply)
            return out
        except Exception:  # never costs the card
            logger.exception("level line failed at ply %s", ma.ply)
            return None

    @staticmethod
    def _effects_line(by_ply: dict, ply: int, final_lines, card, player_color: str | None = None,
                      silenced: bool = False) -> str | None:
        """EFFECTS-3 B: the move's line (`move_effects.line.game_line`), in the card's voice (D: the game's side, as the card
        gets it); a failure is logged and the answer goes without it."""
        try:
            from zugzwang.core.move_effects.line import game_line
            return game_line(by_ply, ply, final_lines, card, player_color, silenced=silenced)
        except Exception:  # never costs the card
            logger.exception("effects line failed at ply %s", ply)
            return None

    # ── sharing a game (FIX-1 D; core/pgn_export.py) ──────────────────────────────────────────────────────────────────

    def _share_pgn(self, game_id: int, labels: bool, explanations: bool, run_id: int | None = None) -> tuple[str, str]:
        """The game's PGN to share and its file name: the stored PGN (headers and clocks as stored), with the review run's
        labels as symbols and each move's card sentence (what Review's card shows, `rpc_explain_move`) as its comment."""
        from zugzwang.core import pgn_export
        rec = self._db.get_game(game_id)
        if rec is None:
            raise RuntimeError(f"no game with id {game_id}")
        game = chess.pgn.read_game(io.StringIO(rec.pgn))
        if game is None:
            raise RuntimeError("stored PGN could not be parsed")
        labs: dict[int, str] = {}
        notes: dict[int, str] = {}
        if labels or explanations:
            run = self._db.load_review_run(game_id, run_id)
            if run is not None:
                rows = self._db.load_move_analyses(run.id)
                if labels:
                    labs = {ma.ply: ma.classification for ma in rows if ma.classification}
                if explanations:
                    for ma in rows:
                        card = self.rpc_explain_move(game_id, ma.ply, run.id).get("card")
                        if card and card.get("sentence"):
                            notes[ma.ply] = str(card["sentence"])
        return pgn_export.export(rec.pgn, labs, notes), pgn_export.filename(game.headers)

    def rpc_game_pgn(self, game_id: int, labels: bool = False, explanations: bool = False,
                     run_id: int | None = None) -> dict:
        """FIX-1 D: Copy PGN (Review's header, a Games row): the game's PGN and the file name Save as .pgn suggests.
        *run_id*: the run Review shows (its depth switch); none, the deepest (a Games row)."""
        pgn, name = self._share_pgn(game_id, bool(labels), bool(explanations), run_id)
        return {"pgn": pgn, "filename": name}

    def rpc_save_game_pgn(self, game_id: int, path: str, labels: bool = False, explanations: bool = False,
                          run_id: int | None = None) -> dict:
        """FIX-1 D: Save as .pgn: the PGN written to *path*, the file the system's save dialog confirmed (the webview
        cannot write files), as it is. A name with no extension at all (a dialog that does not apply the .pgn filter)
        gets ".pgn", unless that file exists already (the dialog never asked about it); a folder is refused."""
        if not str(path).strip() or str(path).endswith(("/", "\\")):
            raise ValueError("Choose a file name to save the game as.")
        p = Path(path).expanduser()
        if p.is_dir():
            raise ValueError(f"{p} is a folder: choose a file name.")
        if not p.suffix:
            q = p.with_name(p.name + ".pgn")
            if q.exists():
                raise ValueError(f"A file named {q.name} is there already: choose another name.")
            p = q
        pgn, _name = self._share_pgn(game_id, bool(labels), bool(explanations), run_id)
        p.write_text(pgn, encoding="utf-8")
        return {"path": str(p)}

    def _panel_plan(self, rows, ply: int, run, record):
        """EXPLAIN-3 D: positional/plans.py plan_panel for the engine panel, or None (no record, no row, or silent)."""
        if record is None or ply not in rows:
            return None
        if card_mod.POS_PLANS:
            from zugzwang.positional.plans import plan_panel
            return plan_panel(rows, ply, depth=run.depth, final_lines=run.final_lines, record=record)
        return None

    def _timeline_record(self, run_id: int):
        """EXPLAIN-2 C and E: the run's stored event record (core/timeline.py), or None where none is stored yet."""
        from zugzwang.core.timeline import timeline_from_json
        got = self._db.timeline_for_run(run_id)
        return timeline_from_json(run_id, *got) if got is not None else None

    def rpc_game_report(self, game_id: int, run_id: int | None = None) -> dict:
        """The game report: moments, point of no return, ending, what it cost.

        Engine-free and computed on every call from the stored run; see
        `core/game_report.py` and GAME_REPORT.md. The game length comes from the
        PGN, not `games.move_count`, because a run shorter than the game (W12)
        has to be detected, and that comparison needs the true ply count.
        """
        rec = self._db.get_game(game_id)
        if rec is None:
            raise RuntimeError(f"no game with id {game_id}")
        game = chess.pgn.read_game(io.StringIO(rec.pgn))
        nodes = list(game.mainline()) if game is not None else []
        # (fen before, uci) per move, for the opening line — which needs the book,
        # not the engine, so an unanalysed game still gets it.
        pgn_moves = []
        board = game.board() if game is not None else None
        for n in nodes:   # one walk: `node.board()` replays from the root each call
            pgn_moves.append((board.fen(), n.move.uci()))
            board.push(n.move)
        book = getattr(self, "_openings", None)
        run = self._db.load_review_run(game_id, run_id)      # RUNS-DEPTH
        if run is None:
            op = opening_exit(pgn_moves, book)
            out = {
                "analysed": False,
                "opening": op,
                "lines": [opening_sentence(op, _side(rec), None)] if op else [],
            }
            if (spar := self._spar_report(game_id)) is not None:   # COACH-3 D: only a Spar game's report has it
                out["spar"] = spar
            return out
        report = build_report(
            self._db.load_move_analyses(run.id),
            game_plies=len(nodes),
            result=rec.result,
            termination=rec.termination,
            player_color=_side(rec),
            depth=run.depth,
            clocks=[n.clock() for n in nodes],
            time_control=game.headers.get("TimeControl") if game is not None else None,
            pgn_moves=pgn_moves,
            book=book,
            final_lines=run.final_lines,
        )
        try:
            # COACH-1 C; UX-2 C: a game he turned off has none (it is not in the coach's history either)
            report["patterns"] = self._coach_patterns(game_id, run.id) if _side(rec) is not None else None
        except Exception:
            logger.exception("coach patterns for game %s not built", game_id)
            report["patterns"] = None
        if (spar := self._spar_report(game_id)) is not None:       # COACH-3 D: only a Spar game's report has it
            report["spar"] = spar
        self._report_levels(game_id, run.id, report)           # LEVEL-1 C (PEER-FIND)
        return report

    def _report_levels(self, game_id: int, run_id: int, report: dict) -> None:
        """LEVEL-1 C (PEER-FIND): each key moment of his that missed a better move gets the card's level line ("level");
        none without the Maia model or its rows."""
        try:
            shown = (report.get("moments") or {}).get("shown") or []
            if not shown or not self._level_ready():
                return
            rows = self._level_rows(game_id, run_id)
            if not rows[0]:
                return
            practised = self._level_practised(game_id)
            by_ply = {ma.ply: ma for ma in self._db.load_move_analyses(run_id)}
            for m in shown:
                ma = by_ply.get(m.get("ply"))
                if ma is None:
                    continue
                lv = self._level_for(game_id, run_id, ma.ply, ma.fen_before, ma.played_uci, ma.best_uci, ma.classification,
                                     m.get("yours") is True, rows=rows, practised=practised)
                if lv is not None:
                    m["level"] = lv
        except Exception:
            logger.exception("report levels for game %s not built", game_id)

    def _spar_report(self, game_id: int) -> dict | None:
        """COACH-3 D: a Spar game's report marks what the coach set up: its summary line and moments (each with the
        user's reply ply, and whether Practice holds it). None for any other game."""
        from zugzwang.core import spar as SP
        from zugzwang.core import spar_game as SG
        try:
            rec = self._db.opponent_game(game_id)
        except Exception:
            logger.exception("the opponent's record for game %s not read", game_id)
            return None
        if rec is None or rec["opponent"] != "coach":
            return None
        # FIX-1 B4: the marks follow the fixed moments (a trade offer dropped, an answered threat never missed)
        ms = [m for m in SP.stored_moments(rec["moments"]) if m.outcome in ("caught", "missed")]
        try:
            practised = self._db.practice_keys_for_game(f"local-{game_id}")
        except Exception:
            practised = set()
        out = []
        for m in ms:
            kind = m.item.partition(":")[0]
            d = SG.moment_json(m)
            d["replyPly"] = m.ply + 1
            d["practice"] = m.outcome == "missed" and (m.ply + 1, "find" if kind == "chance" else "threat") in practised
            out.append(d)
        return {"summary": SP.summary_line(ms), "moments": out}

    def rpc_review_extras(self, game_id: int, run_id: int | None = None) -> dict:
        """Read-only figures for the redesigned Review (UI-BUILD B3; core/review_extras.py):
        the game's own phase division, accuracy by phase, each error's tactical or
        positional kind (gate P, ruling 3) and the clocks. Engine-free, from the PGN and
        the stored run; an unanalysed game still gets its phases and clocks."""
        rec = self._db.get_game(game_id)
        if rec is None:
            raise RuntimeError(f"no game with id {game_id}")
        game = chess.pgn.read_game(io.StringIO(rec.pgn))
        nodes = list(game.mainline()) if game is not None else []
        board = game.board() if game is not None else chess.Board()
        fens = RX.fens_before_moves(board, [n.move for n in nodes])
        middle, end = RX.division(fens)
        clocks = RX.clock_series([n.clock() for n in nodes],
                                 game.headers.get("TimeControl") if game is not None else None,
                                 white_first=board.turn == chess.WHITE)
        out: dict = {"analysed": False, "depth": None, "plies": len(nodes),
                     "phases": {"middlegame": middle, "endgame": end}, "clock": clocks,
                     "accuracyByPhase": None, "errors": [], "errorCounts": None}
        run = self._db.load_review_run(game_id, run_id)      # RUNS-DEPTH
        if run is None:
            return out
        mas = self._db.load_move_analyses(run.id)
        rows = {ma.ply: {**stored_ply_row(ma), "pv_uci": ma.pv_uci, "lines": ma.lines,
                         "hard_only_move": ma.hard_only_move} for ma in mas}
        phases = RX.phase_of_plies([ma.fen_before for ma in mas])
        scores = [PlyScore("white" if " w " in ma.fen_before else "black",
                           ma.score_before_cp, ma.score_before_mate,
                           ma.score_after_cp, ma.score_after_mate) for ma in mas]
        errors = RX.error_kinds(rows, run.final_lines)
        out.update({"analysed": True, "depth": run.depth,
                    "accuracyByPhase": RX.accuracy_by_phase(scores, phases),
                    "errors": errors, "errorCounts": RX.error_counts(errors)})
        return out

    def rpc_analyze_game(self, game_id: int, depth: int | None = None) -> dict:
        self._refuse_during_book_relabel()
        rec = self._db.get_game(game_id)
        if rec is None:
            raise RuntimeError(f"no game with id {game_id}")
        if depth is not None and not (
                C.ANALYSIS_DEPTH_MIN <= int(depth) <= C.ANALYSIS_AGAIN_DEPTH_MAX):
            # Analyse again goes to 24 for one game (ruling 7); nothing goes deeper.
            raise ValueError(f"depth {depth} is outside {C.ANALYSIS_DEPTH_MIN}.."
                             f"{C.ANALYSIS_AGAIN_DEPTH_MAX}")
        # No depth sent: the standard depth (ruling 17; was ANALYSIS_DEPTH, 18, RA-DEPTH).
        depth = int(depth) if depth else int(C.ANALYSIS_STANDARD_DEPTH)
        self._analysis.cancel()  # stop any in-flight run first
        run_id = self._db.save_analysis_run(
            game_id=game_id, engine_name="Stockfish", depth=depth,
            provenance=provenance.engine_run(
                engine_name=self._live_engine_version() or self._analysis_engine_version(),
                engine_path=find_stockfish(), depth=depth,
                has_book=self._openings is not None and self._openings.has_book),
        )
        self._analysis_jobs[run_id] = {"gameId": game_id, "runId": run_id, "depth": depth, "done": 0,
                                       "total": 0}
        self._analysis.analyze_game(
            game_id, run_id, rec.pgn, depth, self._openings, self._on_analysis_event,
            ratings=labelling.game_ratings(rec.source, rec.pgn),     # BRIL-2 B: BR-A/C's rating
        )
        return {"runId": run_id, "depth": depth}

    def rpc_cancel_analysis(self) -> dict:
        self._analysis.cancel()
        return {"ok": True}

    def _on_analysis_event(self, game_id: int, run_id: int, event: tuple) -> None:
        """Runs on the app thread: persist then emit, mirroring
        MainWindow._on_ply_analyzed / _on_analysis_finished."""
        kind = event[0]
        job = self._analysis_jobs.get(run_id)
        tag = {"runId": run_id, "depth": job["depth"] if job else None}     # ruling CB1: whose events
        if kind != "ply":
            self._analysis_jobs.pop(run_id, None)    # over: done, cancelled, failed
        if kind == "ply":
            _, ply, total, ma = event
            self._db.save_move_analysis(run_id, ma)
            if job is not None:
                # a brilliant ply comes again with M1's proof (BOARD-2 E1): the count never goes back
                job.update(done=max(job.get("done", 0), ply + 1), total=total)
            common._emit("analysis_ply", {
                "gameId": game_id, "ply": ply, "total": total,
                "analysis": _ma_dict(ma), **tag,
            })
        elif kind == "done":
            summary = event[1]
            white_acc = (summary.get("white") or {}).get("accuracy")
            black_acc = (summary.get("black") or {}).get("accuracy")
            try:
                # The run becomes the game's analysis only here, whole (VAL-DEATH).
                self._db.complete_analysis_run(
                    run_id, summary, white_accuracy=white_acc, black_accuracy=black_acc,
                    final_lines=event[2],
                )
            except IncompleteRun as exc:
                common._emit("analysis_error", {"gameId": game_id, "message": str(exc), **tag})
                return
            _write_pattern_facts(self._db, run_id)
            _stamp_brilliant(self._db, run_id)
            common._emit("analysis_done", {
                "gameId": game_id, "summary": summary,
                "whiteAccuracy": white_acc, "blackAccuracy": black_acc, **tag,
            })
            try:
                self._start_coach_refill()        # COACH-1 C: this game's moments, then the overview
            except Exception:
                logger.exception("coach refill not started")
            self._explorer_games_refresh()        # ANALYSIS-2 B7: Your games, in the background
            try:
                self._start_level_fill()          # LEVEL-1 C: Maia's probabilities for this game, with the model installed
            except Exception:
                logger.exception("level fill not started")
            # BOARD-2 E1: no brilliant job after a new analysis (M1's proofs ran inside it, the run is stamped)
        elif kind == "cancelled":
            common._emit("analysis_cancelled", {"gameId": game_id, **tag})
        elif kind == "error":
            common._emit("analysis_error", {"gameId": game_id, "message": event[1], **tag})
        elif kind == "engine_died":
            # The run stays incomplete — never shown, never counted — and the game's
            # previous analysis, if it had one, is untouched.
            _, ply, fen, exc = event
            message = _death_message(fen, exc)
            rec = self._db.get_game(game_id)
            self._db.record_engine_failure(
                context="reanalyse", fen=getattr(exc, "fen", None) or fen, message=str(exc),
                source=rec.source if rec else None,
                external_id=rec.external_id if rec else None,
                game_id=game_id, ply=ply, exit_code=getattr(exc, "exit_code", None),
                engine=getattr(exc, "version", None) or self._analysis_engine_version(),
            )
            common._emit("analysis_error", {"gameId": game_id, "message": message, **tag})

    def _live_engine_version(self) -> str | None:
        """The binary's version as the running live engine reports it — the same
        binary every analysis engine resolves to."""
        engine = getattr(getattr(self, "_engine", None), "_engine", None)
        return engine.id.get("name") if engine is not None else None

    def _analysis_engine_version(self) -> str | None:
        return self._analysis._engine.version

    def rpc_analyze_fen(self, fen: str) -> dict:
        legal_board(fen)  # legality, not just syntax, before an engine sees it (VAL-FEN)
        self._live.analyze(fen)
        return {"ok": True}

    def rpc_threat(self, fen: str) -> dict:
        """Show threat (BOARD-1 B8): queue a null-move search of `fen` on the live engine; the opponent's best move
        arrives as a `threat_found` event with this token (uci null in check or with no move)."""
        legal_board(fen)
        return {"token": self._live.threat(fen)}

    def rpc_judge_move(self, fen: str, uci: str) -> dict:
        """Judge a move played from a game-report moment ("Try it"), on the live
        engine; the verdict arrives as a `move_judged` event carrying this token.
        See `core/retry.py` — the judge errs toward accepting."""
        board = legal_board(fen)
        if chess.Move.from_uci(uci) not in board.legal_moves:
            raise RuntimeError(f"{uci} is not legal here")
        return {"token": self._live.judge(fen, uci)}

    def rpc_probe_move(self, fen: str, uci: str) -> dict:
        """Play one move on a throwaway board and report where it lands.

        Exploration in the review screen needs a position per node, and board truth
        belongs here rather than in the webview's chess.js. No engine and no
        database: this is pure python-chess, so it answers on the dispatch thread.

        `legal: false` carries no position — an illegal move has no landing square,
        and inventing one is how a node ends up holding a fen nobody can reach.
        Its result feeds the FEN path, so an illegal start is refused here too.
        """
        board = legal_board(fen)
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            return {"legal": False}
        if move not in board.legal_moves:
            return {"legal": False}
        san = board.san(move)
        board.push(move)
        return {
            "legal": True,
            "fen": board.fen(),
            "san": san,
            "check": board.is_check(),
            "gameOver": board.is_game_over(),
        }

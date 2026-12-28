"""Your games: the list and its pages, Home's summary, PGN import, syncing from Lichess and Chess.com and analysing
what was synced.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import io
import logging
import queue
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import chess.pgn

import zugzwang.config as C
from zugzwang.core import accuracy_repair, games_list as GL, home_summary as HS, labelling, provenance
from zugzwang.core.analysis import analyze_game_from_evals, analyze_game_plies, eval_coverage
from zugzwang.core.bulk import fetch_rows
from zugzwang.core.database import (
    AttributionPending, Database, GameRecord, IncompleteRun, MoveAnalysis, rated_from_pgn, standard_run_sql,
)
from zugzwang.core.engine_locator import find_stockfish
from zugzwang.core.engine_supervisor import DeathBreaker, SupervisedEngine
from zugzwang.core.import_pgn import parse_pgn_report
from zugzwang.core.openings import OpeningsBook
from zugzwang.core.platform_sync import check_usernames, fetch_chesscom_games, fetch_lichess_games, SyncError
from zugzwang.core import rules as core_rules
from zugzwang.core.game_identity import names_a_platform
from zugzwang.core.sync_store import set_sync_mark, store_fetched, sync_since, unread_ids_message

from features import common
from features.engine import EngineBudget, _analysis_engine_starter, _death_message
from features.records import _stamp_brilliant, _write_pattern_facts

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED = frozenset({'check_usernames'})


class RunHalted(Exception):
    """The death breaker stopped a bulk run (VAL-DEATH)."""


def _pgn_label(pgn: str) -> str:
    """"White vs Black" from a PGN's headers, for an import issue."""
    import re as _re
    tags = dict(_re.findall(r'^\[(\w+) "(.*)"\]', pgn or "", _re.M))
    return f"{tags.get('White', '?')} vs {tags.get('Black', '?')}"


class SyncRunner:
    """Background platform sync on its own thread + own DB connection (the
    PuzzleImportRunner / CoverageRunner pattern). Two phases, both resumable:

      1. fetch the player's recent rated games and save the new ones (dedup by
         external_id) — these land with no analysis_run yet;
      2. drain the 'pending analysis' queue (every synced game lacking a run,
         including leftovers from an interrupted earlier sync), classifying each
         from embedded [%eval]s when coverage is high enough, else with a local
         Stockfish search at the shallower bulk depth.

    If the app closes mid-sync, the saved-but-unanalysed games are picked up by
    games_pending_analysis() on the next run, so progress is never lost."""

    def __init__(self, post_call, budget: EngineBudget | None = None) -> None:
        self._post = post_call
        self._cancel = False
        self._thread: threading.Thread | None = None
        self._budget = budget or EngineBudget()
        self._engines: dict[int, SupervisedEngine] = {}
        self._engines_lock = threading.Lock()
        self.on_finished = None   # called on the app thread when a run ends (Server sets it)
        self._breaker = DeathBreaker()
        # COACH-2 D (ruling CB2): every run has an id, on sync_status and on every sync_ event. A run is over
        # once its sync_finished is emitted, though its thread lives a moment longer (and posts the coach's
        # refill): running() says so from then on, so a status check made on sync_finished never revives it.
        self.run_id = 0
        self._ended_run = 0
        self.kind: str | None = None             # "sync" | "analyse": what the current or last run does
        self.last_progress: dict | None = None   # its last sync_progress (background_jobs)

    def running(self) -> bool:
        return (self._thread is not None and self._thread.is_alive()
                and self._ended_run != self.run_id)

    def _emit(self, event: str, data: dict) -> None:
        if event == "sync_progress":
            self.last_progress = dict(data)
        common._emit(event, {**data, "run": self.run_id})

    def _end(self) -> None:
        """The run is over: announced, and running() false from here on (ruling CB2)."""
        self._ended_run = self.run_id
        self._emit("sync_finished", {})

    _FETCHERS = {
        "lichess": fetch_lichess_games,
        "chesscom": fetch_chesscom_games,
    }

    def start(self, *, jobs: list[tuple[str, str]], usernames: list[str],
              db_path: Path, depth: int, full: bool = False) -> None:
        """*jobs* is a list of (source, username) pairs, processed in order.
        *depth* is the Stockfish search depth for games analysed locally. *full* (WEB-1 C): the whole history, not only the
        games from each account's newest stored one."""
        if self.running():
            raise RuntimeError("a sync is already running")
        self._cancel = False
        self.run_id += 1
        self.kind, self.last_progress = "sync", None
        self._full = bool(full)
        self._thread = threading.Thread(
            target=self._run, args=(jobs, usernames, db_path, depth),
            name="sync", daemon=True,
        )
        self._thread.start()

    def start_analyze(self, *, sources: list[str], db_path: Path, depth: int,
                      count: int | None = None, chosen: dict | None = None) -> None:
        """Analyse already-synced games that still lack a satisfying run, with no
        network fetch. Shares the running()/cancel machinery with full sync so the
        two can never overlap on the engine or DB connection. *count* is "Analyse
        more" in a step: the *count* most recent pending games across *sources*;
        None is all of them (BETA-PUB Q4). *chosen* is an explicit queue by source (Import
        PGN's games, UI-BUILD-3 E), read before *count*."""
        if self.running():
            raise RuntimeError("a sync is already running")
        self._cancel = False
        self.run_id += 1
        self.kind, self.last_progress = "analyse", None
        self._thread = threading.Thread(
            target=self._run_analyze, args=(sources, db_path, depth, count, chosen),
            name="analyze-pending", daemon=True,
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel = True

    def shutdown(self) -> None:
        self._cancel = True
        self._quit_engine()

    # ── worker thread ─────────────────────────────────────────────────────────

    def _run(self, jobs, usernames, db_path, depth) -> None:
        db: Database | None = None
        openings: OpeningsBook | None = None
        try:
            # UPDATE-1 C3 (U6): a sync reads the rules file again when the last fetch is over RULES_REFRESH_S old (5 s at most)
            try:
                core_rules.store().refresh_if_stale()
            except Exception:
                logger.exception("rules: the refresh before a sync failed; the rules in force stay")
            db = Database(db_path)
            openings = OpeningsBook()
            for source, username in jobs:
                if self._cancel:
                    break
                try:
                    new_count, analyzed = self._sync_source(
                        db, openings, source, username, usernames, depth
                    )
                    self._emit("sync_done",
                          {"source": source, "new": new_count, "analyzed": analyzed})
                except SyncError as exc:
                    # One platform failing shouldn't abort the others.
                    self._emit("sync_error", {"source": source, "message": str(exc)})
                except RunHalted as exc:
                    # A failing engine fails every platform alike: stop the run.
                    self._emit("sync_error", {"source": source, "message": str(exc)})
                    break
            if self._cancel:
                self._emit("sync_cancelled", {})
        except Exception as exc:
            logger.exception("sync failed")
            self._emit("sync_error", {"source": "", "message": str(exc)})
        finally:
            self._quit_engine()
            if openings is not None:
                openings.close()
            if db is not None:
                db.close()
            self._end()
            if self.on_finished is not None:      # COACH-1 C: the coach reads the new runs
                self._post(self.on_finished)

    @staticmethod
    def _newest_pending(db, sources, depth, count) -> dict[str, list]:
        """The *count* most recent pending games across *sources*, by source, each list
        newest first. One step of "Analyse more" (BETA-PUB Q4)."""
        merged = [rec for source in sources
                  for rec in db.games_pending_analysis(source, depth, limit=count)]
        merged.sort(key=lambda r: (r.played_at or "", r.id), reverse=True)
        picked = merged[:count]
        return {s: [r for r in picked if r.source == s] for s in sources}

    def _run_analyze(self, sources, db_path, depth, count=None, chosen=None) -> None:
        db: Database | None = None
        openings: OpeningsBook | None = None
        try:
            db = Database(db_path)
            openings = OpeningsBook()
            if chosen is None and count is not None:
                chosen = self._newest_pending(db, sources, depth, count)
            for source in sources:
                if self._cancel:
                    break
                if chosen is not None and not chosen[source]:
                    continue
                try:
                    total = self._analyze_pending(
                        db, openings, source, depth,
                        records=None if chosen is None else chosen[source])
                    self._emit("sync_done", {"source": source, "new": 0, "analyzed": total})
                except RunHalted as exc:
                    self._emit("sync_error", {"source": source, "message": str(exc)})
                    break
                except Exception as exc:
                    self._emit("sync_error", {"source": source, "message": str(exc)})
            if self._cancel:
                self._emit("sync_cancelled", {})
        except Exception as exc:
            logger.exception("analyze-pending failed")
            self._emit("sync_error", {"source": "", "message": str(exc)})
        finally:
            self._quit_engine()
            if openings is not None:
                openings.close()
            if db is not None:
                db.close()
            self._end()
            if self.on_finished is not None:      # COACH-1 C: the coach reads the new runs
                self._post(self.on_finished)

    def _sync_source(self, db, openings, source, username, usernames, depth):
        fetch = self._FETCHERS.get(source)
        if fetch is None:
            raise SyncError(f"unknown sync source: {source}")
        # UPDATE-1 C3 (UPDATES.md U7, U9): the rules file's switch for this site, and the minimum version, before any fetch
        refused = core_rules.sync_refusal(source)
        if refused:
            logger.info("sync %s not run: %s", source, refused)
            raise SyncError(refused)

        # WEB-1 C (WEB.md Y7): from the account's newest stored game on, unless the whole history was asked for
        since = None if getattr(self, "_full", False) else sync_since(db, source, username)
        self._emit("sync_progress",
              {"phase": "fetching", "source": source, "done": 0, "total": 0, "since": since})
        games = (fetch(username, usernames=usernames, openings=openings, since=since) if since
                 else fetch(username, usernames=usernames, openings=openings))

        # SYNC-FIX: a game is known by its platform id, its Chess.com UUID or its content, and a sync whose "new" games are mostly
        # stored games by content stops and says so (core/sync_store.py)
        stored = store_fetched(db, source, games, cancelled=lambda: self._cancel)
        for message in stored.skipped:
            self._emit("sync_warning", {"source": source, "message": f"Skipped {message}"})
        if stored.stopped is not None:
            raise SyncError(stored.stopped)
        if stored.stored_without_id:            # C5: never silent
            self._emit("sync_warning", {"source": source, "message": unread_ids_message(
                {"chesscom": "Chess.com", "lichess": "Lichess"}.get(source, source), stored.stored_without_id)})
        new_count = stored.new
        if not self._cancel and not stored.skipped:   # WEB-1 C: a completed fetch and store moves the account's mark
            set_sync_mark(db, source, username, games, since)

        # Only the account's most recent games, and the gaps inside what is already analysed, are analysed by a
        # sync (BETA-PUB Q4; FIX-B8 D, owner note 12: a gap used to wait forever).
        total = self._analyze_pending(
            db, openings, source, depth,
            records=db.games_pending_for_sync(source, depth, recent=C.SYNC_AUTO_ANALYSE_RECENT,
                                              gap_limit=C.SYNC_AUTO_ANALYSE_RECENT))
        return new_count, total

    def _analyze_pending(self, db, openings, source, depth, *,
                         recent: int | None = None, records=None) -> int:
        """Drain the analysis queue for *source*, emitting 'analyzing' progress.
        Shared by full sync and the standalone analyze-pending job. Returns the
        number of games processed.

        Games with embedded Lichess evals are classified here, on the sync thread.
        The rest go to up to `EngineBudget.ceiling` worker threads, each with its own
        single-threaded engine; worker *i* starts a game only while *i* is below
        `bulk_slots()`, so the number searching follows the screen the user is on,
        at game granularity — a game already started finishes. Workers only
        *compute*: every write happens here, on this thread's connection, and a
        game is saved whole or not at all, so a cancelled sync leaves no partial run
        (which `games_pending_analysis` would otherwise count as done).

        Engine death (VAL-DEATH): each worker's engine restarts itself and retries the
        search it died on once. A game whose position kills it twice is recorded in
        `engine_failures` and skipped, unsaved — still pending — and the run moves on.
        More than `ENGINE_BREAKER_DEATHS` deaths in the last
        `ENGINE_BREAKER_WINDOW_GAMES` games stops the run with `RunHalted`.

        Newest first (BETA-PUB Q4). *recent* limits the queue to the source's *recent*
        most recent games (a sync's automatic analysis); *records* is an explicit queue
        ("Analyse more" in a step)."""
        self._breaker = DeathBreaker()
        pending = (records if records is not None
                   else db.games_pending_analysis(source, depth, recent=recent))
        total = len(pending)
        done = 0
        self._emit("sync_progress",
              {"phase": "analyzing", "source": source, "done": 0, "total": total})

        def progressed() -> None:
            nonlocal done
            done += 1
            self._emit("sync_progress",
                  {"phase": "analyzing", "source": source, "done": done, "total": total})

        todo: queue.Queue = queue.Queue()
        stuck: set[int] | None = None
        for rec in pending:
            if self._cancel:
                return total
            try:
                if self._analyze_from_evals(db, openings, rec):
                    progressed()
                    continue
            except Exception as exc:
                self._skipped(source, rec, exc)
                progressed()
                continue
            if stuck is None:
                # Needs an engine version, so asked once, when the first game needs one.
                stuck = db.needs_attention_ids(source, self._ensure_engine(0).version)
                if stuck:
                    self._emit("sync_warning", {"source": source, "message": (
                        f"Not analysing {len(stuck)} game(s): the engine crashed on each "
                        f"in {C.ENGINE_POISON_MAX_ATTEMPTS} separate runs. They need "
                        "attention (see engine_failures).")})
            if rec.id in stuck:
                progressed()
                continue
            todo.put(rec)
        if todo.empty():
            return total

        finished: queue.Queue = queue.Queue()
        workers = [
            threading.Thread(target=self._worker, args=(i, todo, finished, depth),
                             name=f"sync-engine-{i}", daemon=True)
            for i in range(min(self._budget.ceiling, todo.qsize()))
        ]
        for w in workers:
            w.start()
        while any(w.is_alive() for w in workers) or not finished.empty():
            try:
                rec, analyses, (summary, final_lines), error, died = finished.get(timeout=0.2)
            except queue.Empty:
                continue
            if died is not None:
                _, ply, fen, exc = died
                db.record_engine_failure(
                    context="sync", fen=getattr(exc, "fen", None) or fen, message=str(exc),
                    source=rec.source,
                    external_id=rec.external_id, game_id=rec.id, ply=ply,
                    exit_code=getattr(exc, "exit_code", None),
                    engine=getattr(exc, "version", None),
                )
                self._skipped(source, rec, _death_message(fen, exc))
            elif error is not None:
                self._skipped(source, rec, error)
            elif summary is not None:
                try:
                    self._save_run(db, rec.id, "Stockfish", depth, analyses, summary,
                                   final_lines, provenance=provenance.engine_run(
                                       engine_name=self._ensure_engine(0).version,
                                       engine_path=find_stockfish(), depth=depth,
                                       has_book=openings is not None and openings.has_book))
                except IncompleteRun as exc:
                    self._skipped(source, rec, exc)
            else:
                continue            # cancelled mid-game: nothing saved, still pending
            progressed()
        if self._breaker.tripped:
            raise RunHalted(self._breaker.message())
        return total

    def _skipped(self, source, rec, exc) -> None:
        # A single malformed/variant game must not abort the whole run.
        logger.warning("analysis failed for game %s: %s", rec.id, exc)
        self._emit("sync_warning", {"source": source, "message": f"Skipped a game: {exc}"})

    def _analyze_from_evals(self, db: Database, openings: OpeningsBook,
                            rec: GameRecord) -> bool:
        """Prefer embedded Lichess evals — no engine needed. True if it saved a run."""
        if eval_coverage(rec.pgn) < C.SYNC_MIN_EVAL_COVERAGE:
            return False
        result = analyze_game_from_evals(rec.pgn, openings)
        if result is None:
            return False
        analyses, summary = result
        self._save_run(db, rec.id, "Lichess evals", 0, analyses, summary,
                       provenance=provenance.evals_run(
                           has_book=openings is not None and openings.has_book))
        return True

    def _worker(self, index: int, todo: queue.Queue, finished: queue.Queue,
                depth: int) -> None:
        """One single-threaded engine, taking games while the budget allows it."""
        openings = OpeningsBook()
        stopped = lambda: self._cancel or self._breaker.tripped  # noqa: E731
        try:
            while not stopped():
                # Checked before the gate, not after: a worker the budget is holding
                # back must still notice the queue has drained, or it waits for a
                # slot forever and the sync never finishes (found by the ENG-ALLOC
                # timing run, which hung on Review with 3 slots and 4 workers).
                if todo.empty():
                    return
                if index >= self._budget.bulk_slots():
                    time.sleep(0.25)
                    continue
                try:
                    rec = todo.get_nowait()
                except queue.Empty:
                    return
                analyses: list[MoveAnalysis] = []
                summary: dict | None = None
                error: Exception | None = None
                died: tuple | None = None
                final_lines: list[dict] = []
                self._breaker.game_started()
                try:
                    engine = self._ensure_engine(index)
                    for event in analyze_game_plies(
                        engine, rec.pgn, depth, openings=openings,
                        is_cancelled=stopped,
                        ratings=labelling.game_ratings(rec.source, rec.pgn),   # BRIL-2 B
                    ):
                        if event[0] == "ply":
                            # a brilliant ply comes again with M1's proof (BOARD-2 E1): replace it
                            if event[3].ply < len(analyses):
                                analyses[event[3].ply] = event[3]
                            else:
                                analyses.append(event[3])
                        elif event[0] == "done":
                            summary, final_lines = event[1], event[2]
                        elif event[0] == "error":
                            error = RuntimeError(event[1])
                        elif event[0] == "engine_died":
                            died = event
                except Exception as exc:
                    error = exc
                finished.put((rec, analyses, (summary, final_lines), error, died))
        finally:
            openings.close()

    def _save_run(self, db: Database, game_id: int, engine_name: str, depth: int,
                  analyses: list[MoveAnalysis], summary: dict,
                  final_lines: list[dict] | None = None,
                  provenance: dict | None = None) -> None:
        run_id = db.save_analysis_run(
            game_id=game_id, engine_name=engine_name, depth=depth, provenance=provenance,
        )
        white = (summary.get("white") or {}).get("accuracy")
        black = (summary.get("black") or {}).get("accuracy")
        try:
            db.complete_analysis_run(
                run_id, summary, white_accuracy=white, black_accuracy=black,
                plies=analyses, final_lines=final_lines,
            )
        except IncompleteRun:
            db.discard_analysis_run(run_id)
            raise
        _write_pattern_facts(db, run_id)
        _stamp_brilliant(db, run_id)

    def _ensure_engine(self, index: int = 0) -> SupervisedEngine:
        with self._engines_lock:
            engine = self._engines.get(index)
            if engine is None:
                engine = SupervisedEngine(
                    _analysis_engine_starter(f"Sync engine {index}"),
                    label=f"sync engine {index}")
                self._engines[index] = engine
        # Every death counts toward this run's breaker, recovered or not.
        engine.set_on_death(self._breaker.death)
        engine.engine           # surfaces a missing binary as this game's error
        return engine

    def _quit_engine(self) -> None:
        with self._engines_lock:
            engines, self._engines = list(self._engines.values()), {}
        for engine in engines:
            try:
                engine.quit()
            except Exception:
                pass


def _parse_elo(raw: str | None) -> int | None:
    """PGN Elo headers are strings; platform games use a number, unrated games
    often use '?' or omit the tag. Returns the int rating or None."""
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _game_names(pgn: str | None) -> tuple[str | None, str | None, int | None, int | None]:
    """Cheaply read the White/Black names and Elos from a stored PGN (header
    block only, no move parse). Each field is None if absent or unparseable."""
    if not pgn:
        return None, None, None, None
    try:
        headers = chess.pgn.read_headers(io.StringIO(pgn))
    except Exception:
        return None, None, None, None
    if headers is None:
        return None, None, None, None
    white = headers.get("White") or None
    black = headers.get("Black") or None
    white_elo = _parse_elo(headers.get("WhiteElo"))
    black_elo = _parse_elo(headers.get("BlackElo"))
    return white, black, white_elo, black_elo


def _game_dict(rec: GameRecord) -> dict:
    white, black, white_elo, black_elo = _game_names(rec.pgn)
    mine = bool(getattr(rec, "mine", 1))
    return {
        "id": rec.id,
        "playedAt": rec.played_at,
        # UX-2 C: a game he turned off ("This is my game") has no side of his: the app reads it in the sides' names
        "playerColor": rec.player_color if mine else None,
        "mine": mine,
        "skillLevel": rec.skill_level,
        "ladderVersion": rec.ladder_version,
        "result": rec.result,
        "termination": rec.termination,
        "moveCount": rec.move_count,
        "openingEco": rec.opening_eco,
        "openingName": rec.opening_name,
        "source": rec.source,
        "externalId": rec.external_id,
        "speed": rec.speed,
        "rated": rated_from_pgn(rec.pgn),
        "white": white,
        "black": black,
        "whiteElo": white_elo,
        "blackElo": black_elo,
        # FRIENDS-2 (R1-R3): a friend game's ratings at its start, apart from the real ones
        "startRatings": GL.start_ratings(rec.start_white_rating, rec.start_white_est,
                                         rec.start_black_rating, rec.start_black_est),
    }


class GamesMixin:
    """Your games: Server's methods for it, mixed into sidecar/main.py's Server."""

    def _after_sync(self) -> None:
        """A sync finished: the coach's moments, then the brilliant backfill of what it analysed. App thread."""
        self._explorer_games_refresh()
        self._start_coach_refill()
        try:
            self._start_brilliant_backfill()
        except Exception:
            logger.exception("brilliant backfill not started")

    # ── games / review ────────────────────────────────────────────────────────

    def rpc_list_games(self, limit: int | None = None) -> dict:
        games = []
        for rec, run in self._db.list_games_with_runs(limit):
            d = _game_dict(rec)
            d["whiteAccuracy"] = run.white_accuracy if run else None
            d["blackAccuracy"] = run.black_accuracy if run else None
            d["analyzed"] = run is not None
            games.append(d)
        return {"games": games}

    def rpc_games_page(self, **params) -> dict:
        """The Games screen's page (UI-BUILD-3 E; core/games_list.py): the games under the
        screen's filters, `offset`/`limit` at a time, the count they keep, and each month's
        record over all of them. Both players' accuracies from the standard run."""
        out = GL.games_page(self._db._conn, GL.GamesQuery.from_params(params))
        # ACC-FIX C2: the runs whose stored accuracy the list shows as a dash, for the page's report (core/accuracy_repair.py)
        out["accuracyFaults"] = accuracy_repair.stored_faults(self._db)
        return out

    def rpc_game_rating_change(self, game_id: int) -> dict | None:
        """WEB-1c C1 (WEB.md V5): one game's rating change as WEB-1 E rules it (core/games_list.rating_changes, over every game:
        the previous rated game may be any of them), for the phone Review's summary: {"white", "black"} (ints or None), or None
        for none (an unrated game, a first game in its class, a source that gives none)."""
        return GL.rating_changes(GL.load_rows(self._db._conn)).get(game_id)

    def rpc_games_overview(self) -> dict:
        """WEB-1 E: the website's Games figures that need no engine (core/games_list.games_overview), each with the games it
        rests on and the minimum before it shows (config.FIGURE_MIN_GAMES)."""
        from zugzwang.config import FIGURE_MIN_GAMES
        return GL.games_overview(GL.load_rows(self._db._conn), FIGURE_MIN_GAMES)

    def rpc_home_summary(self, now: str | None = None, reviewedOnly: bool = False) -> dict:
        """Read-only figures for the redesigned Home (UI-BUILD C; core/home_summary.py):
        games and analysed counts, average accuracy, win rate, ratings per time control
        with their 30-day change, the puzzle rating, and the five latest games. *now* (ISO)
        is for tests; the app sends none. *reviewedOnly* (WEB-1 E, the website): the win rate from reviewed games only, as
        the accuracy is, so every figure on the website's Home rests on reviewed games."""
        t = HS.parse_time(now) if now else None
        when = t or datetime.now(timezone.utc)
        # POLISH-1 D: the PGN's header block only (what summarize reads, as games_list does), and every row in one SQLite
        # step (core/bulk.py: a few thousand rows stepped one by one waited seconds on the GIL beside the start's
        # background threads)
        rows = fetch_rows(self._db._conn,
            """SELECT g.id AS id, g.played_at AS played_at, g.player_color AS player_color, g.result AS result,
                      g.termination AS termination, g.source AS source, g.speed AS speed,
                      CASE WHEN instr(g.pgn, char(10) || char(10)) > 0
                           THEN substr(g.pgn, 1, instr(g.pgn, char(10) || char(10)))
                           ELSE g.pgn END AS head,
                      g.opening_eco AS eco, g.opening_name AS name,
                      r.white_accuracy AS wa, r.black_accuracy AS ba, r.id IS NOT NULL AS done
               FROM games g LEFT JOIN analysis_runs r
                 ON r.game_id = g.id AND r.completed_at IS NOT NULL
                    AND """ + standard_run_sql()      # RUNS-DEPTH: depth-14 runs only
            # UX-2 C: a game he turned off ("This is my game") is in none of Home's figures, nor its latest games
            + " WHERE " + self._db.mine_sql("g"))
        out = HS.summarize(rows, when, reviewed_only=bool(reviewedOnly))
        try:
            attempts = fetch_rows(self._db._conn,
                "SELECT attempted_at, rating_before, rating_after FROM puzzle_attempts")
            cur = self._db._conn.execute(
                "SELECT rating FROM puzzle_rating ORDER BY id DESC LIMIT 1").fetchone()
        except sqlite3.OperationalError:
            attempts, cur = [], None
        p = HS.puzzle_row(attempts, cur[0] if cur else None, when)
        out["puzzles"] = p
        out["accuracyFaults"] = accuracy_repair.stored_faults(self._db)      # ACC-FIX C2, as rpc_games_page
        return out

    def rpc_import_pgn(self, pgn: str = "", usernames: list | None = None,
                       path: str | None = None, mine: bool | None = None, side: str | None = None) -> dict:
        """Import every game in the PGN (Gap A), detecting the user's colour
        from the White/Black headers via *usernames* (Gap B).

        UX-2 C ("This is my game"): each game is his when a linked username (or a former handle) names one of its
        players, else it is stored as someone else's (`games.mine` 0), never refused. *mine*, the dialog's switch for
        a single game, overrides the match for every game of the paste: False stores them as someone else's; True as his,
        on the matched side or *side* (White / Black, asked when no name matched). Review's switch changes it later.

        *path* is the file-picker route and takes precedence over *pgn*. The file
        is read here rather than in the webview because an archive export runs to
        tens of megabytes, and sending that through the NDJSON pipe would mean
        holding three copies of it (JS string, JSON encoding, Python string) to
        move a file the sidecar can open directly.

        Reports per game. The single catch-all this replaces fired only when
        *nothing* parsed, which meant the worse case said nothing at all: a game
        python-chess gave up partway through was stored truncated and counted as a
        success.
        """
        if path:
            p = Path(path).expanduser()
            try:
                pgn = p.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                raise RuntimeError(f"Could not read {p.name}: {exc}") from exc
        report = parse_pgn_report(
            pgn, usernames=usernames or [], openings=self._openings,
        )
        parsed = report.games
        if not parsed:
            # There is no way to say "this isn't a PGN": python-chess returns a
            # game with default headers and no moves for *any* non-empty text, so
            # a paste of prose and a file of aborted games are literally the same
            # parse. Hence one message that covers both causes rather than a
            # confident guess between them.
            n = len(report.issues)
            raise RuntimeError(
                f"Found {n} game(s) in the PGN but none had any moves — the games "
                "may be aborted, or this may not be PGN at all."
                if n
                else "Nothing to import — the PGN is empty."
            )

        game_ids: list[int] = []
        mines: list[bool] = []
        refused: list[dict] = []
        # The platform game id is stored (FIXPLAN IMPORT-EXTID), so a game already in
        # the library — synced, or imported before, or twice in this file — is skipped
        # and reported, not duplicated. Games 32, 42 and 278 were such duplicates.
        # SYNC-FIX: and by Chess.com's UUID (a file exported since 2026-12 carries only that) or by its content (the same start
        # time, final position and moves), so a game whose id cannot be read is never stored a second time
        known = self._db.known_games()
        if mine is True and side not in ("white", "black") and any(pg.player_color is None for pg in parsed):
            raise RuntimeError("Choose which side was yours.")
        for n, pg in enumerate(parsed):
            if mine is None:
                own, colour, foreign = pg.player_color is not None, pg.player_color, pg.not_owner
            elif mine:
                own, colour, foreign = True, pg.player_color or side, False
            else:
                own, colour, foreign = False, pg.player_color, pg.not_owner
            dup = known.match_ids(pg.external_id, pg.external_uuid)
            if dup is None and names_a_platform(pg.pgn):
                dup = known.match_content(pg.played_at, pg.final_fen, pg.move_count, pg.pgn, self._db.game_pgn)
            if dup is not None:
                refused.append({"index": pg.file_index or n + 1, "label": _pgn_label(pg.pgn),
                                "reason": (f"already in your library (game {pg.external_id})" if pg.external_id
                                           else "already in your library"),
                                "imported": False})
                continue
            try:
                game_ids.append(self._db.save_game(
                    played_at=pg.played_at,
                    player_color=colour,
                    skill_level=0,
                    result=pg.result,
                    termination=pg.termination,
                    move_count=pg.move_count,
                    pgn=pg.pgn,
                    final_fen=pg.final_fen,
                    opening_eco=pg.opening_eco,
                    opening_name=pg.opening_name,
                    source="imported",
                    external_id=pg.external_id,
                    not_owner=foreign,
                    mine=own,
                    external_uuid=pg.external_uuid,
                ))
                mines.append(own)
                known.add(game_ids[-1], pg.external_id, pg.external_uuid, pg.played_at, pg.final_fen, pg.move_count)
                if not pg.external_id and not pg.external_uuid and names_a_platform(pg.pgn):
                    # SYNC-FIX C5: a Chess.com or Lichess game whose id cannot be read is never stored silently
                    refused.append({"index": pg.file_index or n + 1, "label": _pgn_label(pg.pgn), "imported": True, "noId": True,
                                    "reason": "Zugzwang could not read its Chess.com or Lichess game id; checked by its moves, "
                                              "it is not already in your library"})
            except AttributionPending as exc:
                # Per game, not per file: one game nobody can attribute must not
                # abort the rest, and must not be stored under a guessed colour.
                refused.append({"index": pg.file_index or n + 1, "label": _pgn_label(pg.pgn),
                                "reason": str(exc), "imported": False})
        if not game_ids:
            raise RuntimeError(refused[0]["reason"] if refused else "Nothing imported.")
        self._explorer_games_refresh()          # ANALYSIS-2 B7: the imported games in Your games, in the background
        # gameId kept for back-compat (first game); gameIds is the full list.
        return {
            "gameId": game_ids[0],
            "gameIds": game_ids,
            "count": len(game_ids),
            # UX-2 C: how many of them are his (the rest are stored as someone else's)
            "mineCount": sum(mines),
            "issues": [
                {
                    "index": i.index,
                    "label": i.label,
                    "reason": i.reason,
                    "imported": i.imported,
                }
                for i in report.issues
            ] + refused,
        }

    def rpc_set_game_mine(self, game_id: int, mine: bool, side: str | None = None,
                          usernames: list | None = None) -> dict:
        """UX-2 C, "This is my game" (Review's switch): mark one game his or someone else's (`Database.set_game_mine`).
        Off: the cards and the report read it in the sides' names, and Coach, Focus, Practice, Insights, the patterns and
        Home leave it out (its moments and Practice items hidden, kept). On: his side is *side*, else the player one of
        *usernames* names, else the stored side of a game played here; with none of them nothing changes and the answer
        is {"needsSide": true} (Review asks White or Black). The answer: {"mine", "playerColor"[, "needsSide"]}."""
        out = self._db.set_game_mine(int(game_id), bool(mine), side=side, usernames=[str(u) for u in (usernames or [])])
        if out.get("needsSide"):
            return {"mine": False, "playerColor": None, "needsSide": True}
        if out.get("sideChanged"):
            # the caches read from his side are stale: the pattern facts (refilled) and Maia's rows (filled again)
            runs = [r.id for r in self._db.list_complete_runs(int(game_id))]
            try:
                for rid in runs:
                    self._db._conn.execute("DELETE FROM maia_moves WHERE run_id = ?", (rid,))
                    self._db._conn.execute("DELETE FROM maia_runs WHERE run_id = ?", (rid,))
                self._db._conn.commit()
            except Exception:
                logger.exception("maia rows of game %s not cleared", game_id)
            try:
                self._facts_dirty.update(runs)
                self._refill_dirty_facts()
            except Exception:
                logger.exception("pattern facts refill not started")
        # the coach's moments (a game turned on that has none), Your games in the explorer, Maia's rows, the overview
        # (Focus and Practice without the game, or with it), Practice's counts
        for start in ("_start_coach_refill", "_explorer_games_refresh", "_start_level_fill"):
            try:
                getattr(self, start)()
            except Exception:
                logger.exception("%s after set_game_mine failed", start)
        coach = getattr(self, "_coach", None)
        if coach is not None:
            coach.rebuild(pending=coach.pending)
        try:
            common._emit("practice_updated", self._practice_counts())
        except Exception:
            logger.exception("practice counts after set_game_mine not sent")
        return {"mine": bool(out["mine"]), "playerColor": out["playerColor"] if out["mine"] else None}

    # ── platform sync ───────────────────────────────────────────────────────────

    @staticmethod
    def _clamp_depth(depth: int | None) -> int:
        """The depth sync and "Analyse more" analyse at: **always the standard depth**
        (`ANALYSIS_STANDARD_DEPTH`, 14), whatever a client sends (owner rulings 17 and
        RUNS-DEPTH, 2026-11-20: every game is analysed at depth 14 so all games compare; a
        sync at another depth would write runs no aggregate reads and queue the games
        forever). One game goes deeper only through Analyse again."""
        return int(C.ANALYSIS_STANDARD_DEPTH)

    def rpc_sync_status(self, depth: int | None = None) -> dict:
        min_depth = self._clamp_depth(depth)

        def counts(source: str) -> dict:
            total = self._db._conn.execute(
                "SELECT count(*) FROM games WHERE source=?", (source,)
            ).fetchone()[0]
            pending = len(self._db.games_pending_analysis(source, min_depth))
            # Queued no more (VAL-DEATH-2), so counted apart from the work one click does.
            stuck = self._db.needs_attention_ids(source, self._live_engine_version())
            # `pending` mixes two things a label must not conflate (W15): games with
            # no run at all, and games analysed below *min_depth*, which the bulk
            # action re-analyses. Only the first are unanalysed.
            unanalysed = self._db._conn.execute(
                "SELECT count(*) FROM games g WHERE g.source=? AND NOT EXISTS "
                "(SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id"
                " AND r.completed_at IS NOT NULL)",
                (source,),
            ).fetchone()[0]
            return {"synced": total, "pending": pending - len(stuck),
                    "unanalysed": unanalysed - len(stuck),
                    "belowDepth": pending - unanalysed, "depth": min_depth,
                    "needsAttention": len(stuck)}

        return {
            "syncing": self._sync.running(),
            "run": self._sync.run_id,       # the current or last run (ruling CB2)
            "lichess": counts("lichess"),
            "chesscom": counts("chesscom"),
        }

    def rpc_check_usernames(self, req_id, chesscom: str = "", lichess: str = "") -> None:
        """Settings' check on Save (UI-BUILD-3 G, ruling 5): whether each username is a player on
        its site. Deferred: the two GETs run on a thread of their own and reply when both are
        done, within USERNAME_CHECK_TIMEOUT_S plus a second, so the dispatch loop never waits on
        the network. Replies {"chesscom": result | null, "lichess": result | null}, a result
        being {"status": "found" | "not_found" | "unreachable", "message": str | null}; null for
        an empty name, which is not checked."""
        names = {"chesscom": chesscom if isinstance(chesscom, str) else "",
                 "lichess": lichess if isinstance(lichess, str) else ""}

        def run() -> None:
            try:
                result = check_usernames(names)
            except Exception as exc:
                logger.exception("username check failed")
                common._reply_exception(req_id, exc)
                return
            common._reply(req_id, result)

        threading.Thread(target=run, name="username-check", daemon=True).start()

    def rpc_start_sync(
        self, lichess: str = "", chesscom: str = "", depth: int | None = None, full: bool = False
    ) -> dict:
        """Sync the player's recent rated games from any configured platforms.
        *usernames* is the full set of the player's handles so colour detection
        works across platforms. *depth* is the Stockfish search depth for games
        analysed locally (clamped into the supported range). WEB-1 C: each account's games from its newest stored one on;
        *full* checks the whole history (what every sync did before)."""
        lichess = (lichess or "").strip()
        chesscom = (chesscom or "").strip()
        if not lichess and not chesscom:
            raise RuntimeError("No platform username configured.")
        self._refuse_during_book_relabel()
        if self._sync.running():
            raise RuntimeError("A sync is already running.")
        usernames = [u for u in (lichess, chesscom) if u]
        # Fix any previously-imported games whose colour was stored before the
        # username was known (they default to white).
        self._db.repair_player_colors(usernames)
        jobs: list[tuple[str, str]] = []
        if lichess:
            jobs.append(("lichess", lichess))
        if chesscom:
            jobs.append(("chesscom", chesscom))
        self._sync.start(
            jobs=jobs, usernames=usernames, db_path=self._db_path,
            depth=self._clamp_depth(depth), full=bool(full),
        )
        return {"started": True, "sources": [s for s, _ in jobs]}

    def rpc_analyze_pending(self, source: str = "", depth: int | None = None,
                            count: int | None = None,
                            game_ids: list | None = None) -> dict:
        """Analyse already-synced games that still lack a satisfying run, without
        re-fetching from the network. *source* picks one platform ('lichess' /
        'chesscom'); empty means all synced platforms. *depth* is clamped like
        sync, so selecting a deeper depth re-queues shallower games. *count* is
        "Analyse more" in a step the user chose: the *count* most recent pending
        games; omitted, all of them (BETA-PUB Q4). Newest first either way.

        *game_ids* (UI-BUILD-3 E: Import PGN's "analysed at depth 14") queues exactly those
        games, of any source, that still lack a satisfying standard run, through the same bulk
        queue and its `sync_*` events; *source* and *count* are then ignored."""
        if self._sync.running():
            raise RuntimeError("A sync is already running.")
        self._refuse_during_book_relabel()
        depth = self._clamp_depth(depth)
        if game_ids is not None:
            wanted = {int(g) for g in game_ids}
            done = self._db.games_with_standard_run(wanted, depth)
            records = [rec for gid in sorted(wanted - done)
                       if (rec := self._db.get_game(gid)) is not None]
            records.sort(key=lambda r: (r.played_at or "", r.id), reverse=True)
            chosen: dict[str, list] = {}
            for rec in records:
                chosen.setdefault(rec.source, []).append(rec)
            self._sync.start_analyze(sources=list(chosen), db_path=self._db_path, depth=depth,
                                     chosen=chosen)
            return {"started": True, "sources": list(chosen), "count": len(records)}
        if count is not None:
            count = int(count)
            if count < 1:
                raise RuntimeError("count must be at least 1")
        sources = [source] if source else ["lichess", "chesscom"]
        self._sync.start_analyze(
            sources=sources, db_path=self._db_path, depth=depth,
            count=count,
        )
        return {"started": True, "sources": sources, "count": count}

    def rpc_cancel_sync(self) -> dict:
        self._sync.cancel()
        return {"ok": True}

    def rpc_repair_colors(self, lichess: str = "", chesscom: str = "") -> dict:
        """Re-detect stored game colours from their PGN headers (fixes games
        imported before the username was set)."""
        usernames = [u for u in ((lichess or "").strip(), (chesscom or "").strip()) if u]
        changed = self._db.repair_player_colors(usernames)
        return {"changed": changed}

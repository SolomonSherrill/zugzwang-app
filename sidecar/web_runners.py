"""WEB-1 C (WEB.md Y7): the stepped runners. The desktop's runners each work on a thread of their own; the website has none, so
each is here a *task*: a generator the web server steps between requests (`sidecar/web_entry.py`), yielding while it waits for
the network (`zugzwang.web.net`) or for a condition, so a click never waits for more than one slice.

- `WebSync`: SyncRunner's surface (`running`, `run_id`, `kind`, `last_progress`, `start`, `start_analyze`, `cancel`) and its
  events (`sync_progress`, `sync_done`, `sync_warning`, `sync_error`, `sync_cancelled`, `sync_finished`, each with its run).
  A sync fetches each account's games from its newest stored one on (Lichess `since`, Chess.com's archives from its month;
  `full`: the whole history), with the rules file's switches and addresses and SYNC-FIX's store and guard. It analyses
  nothing: the site's reviews are the engine's, asked for on Games (`start_analyze` queues them one by one).
- `check_usernames`: Settings' check, both sites at once, replying when both have answered.
- `WebCoach`: CoachRunner's overview and Practice items, built in steps; `coach_refill`: the coach's moments for each run (the
  scan Practice's items come from), on the site's engine.
- `relabel_reviews` (BRIL-6 E1): the reviews this browser keeps, brought to the classifier's version from their stored rows.
- `WebCost`: CostRunner's answers on the site's engine, as `WebWhyNow`'s (COST-6 E).
- `WebWhyNow`: WhyNowRunner's judge on the site's engine. Its searches run only while no review is in flight, and no review
  steps while one of its judgements runs, so a review's searches are never interleaved with others (the hash a review's labels
  depend on stays the review's own); each search starts a new game, as on the desktop.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time

import zugzwang.config as C
from zugzwang.core import platform_sync as ps
from zugzwang.core import rules as core_rules
from zugzwang.core.platform_sync import SyncError
from zugzwang.core.sync_store import set_sync_mark, store_fetched_steps, sync_since, unread_ids_message
from zugzwang.web import net

from features import common
from features.coach import CoachRunner
from features.cost import CostRunner
from features.whynow import WhyNowRunner, present

logger = logging.getLogger(__name__)

#: the longest a parse runs before the task yields (seconds)
SLICE_S = 0.04


class WebSync:
    """SyncRunner on the website (see the module's docstring)."""

    def __init__(self, srv) -> None:
        self._srv = srv
        self._cancel = False
        self._active = False
        self.on_finished = None
        self.run_id = 0
        self._ended_run = 0
        self.kind: str | None = None
        self.last_progress: dict | None = None

    def running(self) -> bool:
        return self._active

    def _emit(self, event: str, data: dict) -> None:
        if event == "sync_progress":
            self.last_progress = dict(data)
        common._emit(event, {**data, "run": self.run_id})

    def _begin(self, kind: str) -> None:
        if self.running():
            raise RuntimeError("a sync is already running")
        self._cancel = False
        self.run_id += 1
        self.kind, self.last_progress = kind, None
        self._active = True

    def _end(self) -> None:
        self._ended_run = self.run_id
        self._active = False
        self._emit("sync_finished", {})
        if self.on_finished is not None:
            try:
                self.on_finished()
            except Exception:
                logger.exception("after the sync")

    def start(self, *, jobs: list[tuple[str, str]], usernames: list[str], db_path=None, depth: int = 14,
              full: bool = False) -> None:
        self._begin("sync")
        self._srv.add_task("sync", self._run(list(jobs), list(usernames), bool(full)))

    def start_analyze(self, *, sources: list[str], db_path=None, depth: int = 14, count: int | None = None,
                      chosen: dict | None = None) -> None:
        self._begin("analyse")
        self._srv.add_task("analyse", self._run_analyze(list(sources), int(depth), count, chosen))

    def cancel(self) -> None:
        self._cancel = True

    def shutdown(self) -> None:
        self._cancel = True

    # ── the sync ──────────────────────────────────────────────────────────────────────────────────────────────────────

    def _run(self, jobs, usernames, full):
        try:
            for source, username in jobs:
                if self._cancel:
                    break
                try:
                    new = yield from self._sync_source(source, username, usernames, full)
                    self._emit("sync_done", {"source": source, "new": new, "analyzed": 0})
                except SyncError as exc:
                    self._emit("sync_error", {"source": source, "message": str(exc)})
            if self._cancel:
                self._emit("sync_cancelled", {})
        except Exception as exc:
            logger.exception("sync failed")
            self._emit("sync_error", {"source": "", "message": str(exc)})
        finally:
            self._end()

    def _sync_source(self, source, username, usernames, full):
        db, openings = self._srv._db, self._srv._openings
        if source not in ("lichess", "chesscom"):
            raise SyncError(f"unknown sync source: {source}")
        # UPDATE-1 C3 (U7, U9): the rules file's switch for this site, and the minimum version, before any fetch
        refused = core_rules.sync_refusal(source)
        if refused:
            raise SyncError(refused)
        since = None if full else sync_since(db, source, username)
        self._emit("sync_progress", {"phase": "fetching", "source": source, "done": 0, "total": 0, "since": since})
        names = usernames or [username]
        games = []
        if source == "lichess":
            name = username.strip()
            if not name:
                raise SyncError("No Lichess username configured.")
            url = ps.lichess_games_url(name, max_games=None if since else C.SYNC_MAX_GAMES,
                                       since_ms=ps.lichess_since_ms(since))
            body = yield from net.http_get(url, "application/x-chess-pgn")
            t0 = time.perf_counter()
            for pg in ps.parse_pgn_games(body, usernames=names, openings=openings, keep_comments=True):
                games.append(pg)
                if time.perf_counter() - t0 > SLICE_S:
                    yield None
                    if self._cancel:
                        return 0
                    t0 = time.perf_counter()
        else:
            name = username.strip().lower()
            if not name:
                raise SyncError("No Chess.com username configured.")
            data = yield from net.http_get_json(core_rules.endpoint("chesscom", "archives", name))
            archives = ps.chesscom_archives_from(data.get("archives", []), ps.chesscom_from_month(since))
            cap = None if since else C.SYNC_MAX_GAMES
            records: list = []
            for url in reversed(archives):
                if self._cancel:
                    return 0
                if cap is not None and len(records) >= cap:
                    break
                month = yield from net.http_get_json(url)
                for rec in ps.chesscom_archive_records(month.get("games", [])):
                    if cap is not None and len(records) >= cap:
                        break
                    records.append(rec)
            records.reverse()
            t0 = time.perf_counter()
            for pgn, number, uuid in records:
                games.extend(ps.chesscom_parsed(pgn, number, uuid, usernames=names, openings=openings))
                if time.perf_counter() - t0 > SLICE_S:
                    yield None
                    if self._cancel:
                        return 0
                    t0 = time.perf_counter()
        # SYNC-FIX's store over the whole fetch (its guard sees every game before any is stored), in steps
        stored = yield from store_fetched_steps(db, source, games, cancelled=lambda: self._cancel)
        for message in stored.skipped:
            self._emit("sync_warning", {"source": source, "message": f"Skipped {message}"})
        if stored.stopped is not None:
            raise SyncError(stored.stopped)
        if stored.stored_without_id:
            self._emit("sync_warning", {"source": source, "message": unread_ids_message(
                {"chesscom": "Chess.com", "lichess": "Lichess"}.get(source, source), stored.stored_without_id)})
        self._emit("sync_progress", {"phase": "fetching", "source": source, "done": len(games), "total": len(games),
                                     "since": since})
        if not self._cancel and not stored.skipped:     # a completed sync moves the account's mark (sync_store.sync_since)
            set_sync_mark(db, source, username, games, since)
        return stored.new

    # ── "Review several…": the site's reviews, one after another ───────────────────────────────────────────────────

    def _run_analyze(self, sources, depth, count, chosen):
        srv = self._srv
        db = srv._db
        try:
            if chosen is None:
                merged = [rec for s in sources
                          for rec in db.games_pending_analysis(s, depth, limit=count)]
                merged.sort(key=lambda r: (r.played_at or "", r.id), reverse=True)
                records = merged[:count] if count is not None else merged
            else:
                records = [rec for s in sources for rec in chosen.get(s, [])]
                records.sort(key=lambda r: (r.played_at or "", r.id), reverse=True)
            total = len(records)
            done = {s: 0 for s in sources}
            self._emit("sync_progress", {"phase": "analyzing", "source": sources[0] if sources else "", "done": 0,
                                         "total": total})
            queue = [(rec, 0) for rec in records]
            n = 0
            first_new_run = (db._conn.execute("SELECT MAX(id) FROM analysis_runs").fetchone()[0] or 0) + 1
            while queue and not self._cancel:
                rec, tries = queue.pop(0)
                # the site has one engine: a review the user asked for goes first, and this one waits for it (the
                # desktop runs the two side by side)
                yield net.When(lambda: not srv._jobs or self._cancel)
                if self._cancel:
                    break
                if db._conn.execute("SELECT 1 FROM analysis_runs WHERE game_id=? AND completed_at IS NOT NULL AND depth>=? "
                                    "AND id>=?", (rec.id, depth, first_new_run)).fetchone():
                    # reviewed meanwhile (the user asked for it): not again
                    done[rec.source] = done.get(rec.source, 0) + 1
                    n += 1
                    self._emit("sync_progress", {"phase": "analyzing", "source": rec.source, "done": n, "total": total})
                    continue
                try:
                    run = srv.rpc_analyze_game(rec.id, depth)
                except Exception as exc:
                    self._emit("sync_warning", {"source": rec.source, "message": f"Skipped a game: {exc}"})
                    n += 1
                    continue
                rid = run["runId"]
                yield net.When(lambda: not any(j["runId"] == rid for j in srv._jobs) or self._cancel)
                if self._cancel:
                    if any(j["runId"] == rid for j in srv._jobs):
                        srv.rpc_cancel_analysis()
                    break
                row = db._conn.execute("SELECT completed_at FROM analysis_runs WHERE id=?", (rid,)).fetchone()
                if not (row and row[0]):
                    if tries == 0:                 # replaced by a review the user asked for (or the engine changed): once more, last
                        queue.append((rec, 1))
                        continue
                    self._emit("sync_warning", {"source": rec.source, "message": "Skipped a game: its review did not finish"})
                else:
                    done[rec.source] = done.get(rec.source, 0) + 1
                n += 1
                self._emit("sync_progress", {"phase": "analyzing", "source": rec.source, "done": n, "total": total})
            for s in sources:
                self._emit("sync_done", {"source": s, "new": 0, "analyzed": done.get(s, 0)})
            if self._cancel:
                self._emit("sync_cancelled", {})
        except Exception as exc:
            logger.exception("analyse failed")
            self._emit("sync_error", {"source": "", "message": str(exc)})
        finally:
            self._end()


def check_usernames(req_id, names: dict):
    """Settings' check (UI-BUILD-3 G, ruling 5) on the website: both sites asked at once, the reply when both have answered
    (each within USERNAME_CHECK_TIMEOUT_S), as platform_sync.check_usernames answers."""
    out: dict = {}
    handles: dict = {}
    try:
        for platform in ps.USERNAME_PLATFORMS:
            name = names.get(platform)
            name = name.strip() if isinstance(name, str) else ""
            if not name:
                out[platform] = None
                continue
            off = core_rules.sync_refusal(platform)
            if off:                               # UPDATE-1 U7: a site whose Sync is off is not fetched
                out[platform] = {"status": "unreachable", "message": off}
                continue
            handles[platform] = net.start(ps._username_url(platform, name), "application/json",
                                          C.USERNAME_CHECK_TIMEOUT_S)
        for platform, h in handles.items():
            res = yield from net.wait(h)
            out[platform] = ps.username_answer(int(res.get("status") or 0), res.get("error"))
    except Exception as exc:
        logger.exception("username check failed")
        common._reply_exception(req_id, exc)
        return
    common._reply(req_id, {p: out.get(p) for p in ps.USERNAME_PLATFORMS})


class WebCoach(CoachRunner):
    """CoachRunner on the website: no thread; a rebuild asked for is a task of the overview's steps (`_build_steps`), on the
    site's one connection."""

    def __init__(self, srv, db_path) -> None:              # noqa: super().__init__ would start the coach's thread
        self._srv = srv
        self._db_path = db_path
        self._lock = threading.Lock()
        self.latest = None
        self.pending = 0
        self._queued = False
        self.on_items = None
        self._items_done: set = set()
        self.on_retire = None

    def rebuild(self, pending: int = 0) -> None:
        with self._lock:
            self.pending = pending
            if self._queued:
                return
            self._queued = True
        self._srv.add_task("coach", self._task())

    def shutdown(self) -> None:
        pass

    def _task(self):
        with self._lock:
            self._queued = False
            pending = self.pending
        try:
            yield from self._build_steps(self._srv._db, pending)
        except Exception:
            logger.exception("coach overview failed")


#: BRIL-6 E1: how long after the start the kept reviews' relabel begins, so the first screen's requests and drawing come first (seconds)
RELABEL_AFTER_S = 5.0


def stale_facts(con) -> list[int]:
    """Reviews at the classifier's version whose stored pattern facts are of an older one: relabelled, and the facts not carried over
    (`patterns.carry_facts`), by this visit or one that ended before they were computed."""
    from zugzwang.core.classification import CLASSIFIER_VERSION
    return [r[0] for r in con.execute(
        "SELECT DISTINCT f.run_id FROM pattern_facts f JOIN analysis_runs r ON r.id = f.run_id WHERE r.completed_at IS NOT NULL "
        "AND r.classifier_version = ? AND f.classifier_version IS NOT r.classifier_version ORDER BY f.run_id", (CLASSIFIER_VERSION,))]


def relabel_reviews(srv):
    """BRIL-6 E1 (BRILLIANT.md "BRIL-6", R10): what the packaged app does on open (`relabel.relabel_stale`), on the website: every complete
    review an older classifier labelled, newest first, labelled again from its stored rows (no engine), one move per step, each written
    and stamped in one transaction (`relabel.relabel_run_steps`), so a closed tab goes on where it stopped. It waits while a review
    runs or the engine is held, and reads the list again at its end (a library imported meanwhile). It says nothing: a failure is logged,
    the old labels stay, and the next start tries again.

    The brilliant catch-up (the depth-22 searches D, X, M, BR-F and BR-H ask for) does not run on the site for a kept review: one search takes
    5.4 s at the median on a phone (tools/bril6/web_deep.py, 2026-12-26), over the 3 s the plan allowed (R11). A new review runs its own."""
    from zugzwang.core import relabel
    from zugzwang.core.patterns import write_facts_for_run
    con = srv._db._conn
    free = net.When(lambda: not srv._review_busy() and not srv._engine_held)
    done = changed = 0
    try:
        yield from net.pause(RELABEL_AFTER_S)
        tried: set[int] = set()
        while todo := [r for r in relabel.stale_run_ids(con) if r not in tried]:
            run_id = todo[-1]
            tried.add(run_id)
            if not free.ready():
                yield free
            try:
                for got in relabel.relabel_run_steps(con, run_id):
                    if got is not None:
                        done, changed = done + 1, changed + got
                    yield None if free.ready() else free
            except sqlite3.Error:
                logger.exception("relabel: the storage refused a write; the reviews left keep their labels until the next start")
                break
            except Exception:
                logger.exception("relabel: review %s keeps its labels", run_id)
        # the pattern facts that could not be carried over: computed here, one review a step (nothing else on the site does it)
        for run_id in stale_facts(con):
            if not free.ready():
                yield free
            try:
                write_facts_for_run(srv._db, run_id)
            except Exception:
                logger.exception("relabel: the pattern facts of review %s wait for the next start", run_id)
            yield None
        logger.info("relabel: %d reviews at version %d, %d labels changed", done, relabel.CLASSIFIER_VERSION, changed)
        if changed and srv._coach is not None:
            srv._coach.rebuild()                        # its overview reads the labels
    finally:
        srv._relabelling = False
        if srv._relabel_again:                          # asked for while it ran (a library imported): read the lists once more
            srv._relabel_again = False
            srv._start_relabel()


def coach_refill(srv):
    """RecordsMixin._start_coach_refill on the website (WEB-1 C: the coach's scans that make Practice items): the runs whose
    moments are missing or stale (`runs_without_coach_moments`), each computed by the analysis runner's own `_coach_row` on
    the site's engine (its null searches at depth 14, one engine game per run), holding the engine as WebWhyNow does; the
    overview rebuilt as the desktop's refill does (every 100 runs, and at the end)."""
    from types import SimpleNamespace
    from zugzwang.core import coach as coach_core
    from zugzwang.core.analysis import SearchPending
    from zugzwang.core.themes import THEMES_VERSION
    from features.review import AnalysisRunner
    try:
        # BRIL-6 E1: the kept reviews' relabel first: this scan holds the engine nearly all the time it runs, and the relabel waits then
        if srv._relabelling:
            yield net.When(lambda: not srv._relabelling)
        try:
            todo = srv._db.runs_without_coach_moments(coach_core.COACH_VERSION, THEMES_VERSION)
        except Exception:
            logger.exception("coach refill: the scan for stale moments failed")
            todo = srv._db.runs_without_coach_moments(coach_core.COACH_VERSION, THEMES_VERSION, inputs=False)
        yield None
        if srv._coach is not None:
            srv._coach.rebuild(pending=len(todo))
        written = 0
        if todo:
            srv._coach_reading = {"done": 0, "total": len(todo)}
            common._emit("coach_progress", dict(srv._coach_reading))
        for run_id in todo:
            yield net.When(lambda: srv.engine_ready() and not srv._jobs and not srv._engine_held)
            try:
                eng = srv.lite()                        # before the hold: a failure here leaves nothing held
            except Exception:
                logger.exception("coach refill: no engine; the scan stops here (the next refill resumes it)")
                break
            srv._engine_held = True
            row = None
            try:
                while True:
                    eng.pending_ok = True
                    try:
                        row = AnalysisRunner._coach_row(SimpleNamespace(_engine=eng), srv._db, run_id)
                        break
                    except SearchPending:
                        pass
                    finally:
                        eng.pending_ok = False
                    yield None
            except Exception:
                logger.exception("coach moments for run %s not computed", run_id)
            finally:
                eng.settled()
                srv._engine_held = False
            if row is not None:
                try:
                    written += srv._db.save_coach_moments([row])
                except Exception:
                    logger.exception("coach refill: write failed")
            srv._coach_reading = {"done": min(len(todo), written), "total": len(todo)}
            common._emit("coach_progress", dict(srv._coach_reading))
            if srv._coach is not None and written and written % 100 == 0:
                srv._coach.rebuild(pending=max(0, len(todo) - written))
            yield None
        if todo:
            srv._coach_reading = None
            common._emit("coach_progress", {"done": len(todo), "total": len(todo), "finished": True})
            if srv._coach is not None:
                srv._coach.rebuild(pending=0)
    finally:
        srv._coach_refill_running = False               # its own hold is let go where it is taken: never another task's
        if srv._coach_again:
            srv._coach_again = False
            srv._start_coach_refill()


class WebCost(CostRunner):
    """CostRunner on the website (COST-6 E; every set since SHIP-2 C): the tests' and the end reads' searches on the site's
    engine, stepped and held as WebWhyNow's."""

    def __init__(self, srv) -> None:
        super().__init__(engine_starter=lambda: srv.lite(), emit=common._emit)
        self._srv = srv
        self._task_on = False

    def submit(self, job: dict) -> None:
        job["t0"] = time.monotonic()
        with self._cond:
            self._jobs.pop(job["key"], None)
            self._jobs[job["key"]] = job
        if not self._task_on:
            self._task_on = True
            self._srv.add_task("move-cost", self._task())

    def _engine_now(self):
        return self._srv.lite()

    def _bury(self) -> None:
        pass

    def shutdown(self) -> None:
        with self._cond:
            self._jobs.clear()

    def _task(self):
        from zugzwang.core.analysis import SearchPending
        srv = self._srv
        try:
            while True:
                with self._cond:
                    if not self._jobs:
                        return
                    _key, job = self._jobs.popitem(last=True)
                yield net.When(lambda: srv.engine_ready() and not srv._jobs and not srv._engine_held)
                t1 = time.monotonic()
                try:
                    eng = srv.lite()                    # before the hold: a failure here leaves nothing held
                except Exception as exc:
                    logger.exception("the move's cost: no engine")
                    self._emit("move_cost", {"key": job["key"], "error": str(exc)})
                    continue
                srv._engine_held = True
                try:
                    while True:
                        eng.pending_ok = True
                        try:
                            texts = self.answer(job)
                            break
                        except SearchPending:
                            pass
                        finally:
                            eng.pending_ok = False
                        yield None
                    self.keep(job["cache"], texts)
                    self._emit("move_cost", {"key": job["key"], **texts})
                except Exception as exc:
                    logger.exception("the move's cost failed")
                    self._emit("move_cost", {"key": job["key"], "error": str(exc)})
                finally:
                    eng.settled()
                    srv._engine_held = False
                    now = time.monotonic()
                    self.timings.append((now - job["t0"], now - t1))
        finally:
            self._task_on = False


class WebWhyNow(WhyNowRunner):
    """WhyNowRunner on the website (see the module's docstring)."""

    def __init__(self, srv) -> None:
        super().__init__(engine_starter=lambda: srv.lite(), emit=common._emit)
        self._srv = srv
        self._task_on = False

    def submit(self, job: dict) -> None:
        job["t0"] = time.monotonic()
        with self._cond:
            self._jobs.pop(job["key"], None)
            self._jobs[job["key"]] = job
        if not self._task_on:
            self._task_on = True
            self._srv.add_task("why-now", self._task())

    def _engine_now(self):
        # the site's engine, at the review's configuration (one thread, the app's hash: WhyNow's HASH_MB is the same 16 MB)
        return self._srv.lite()

    def _bury(self) -> None:
        pass

    def shutdown(self) -> None:
        with self._cond:
            self._jobs.clear()

    def _task(self):
        from zugzwang.core.analysis import SearchPending
        from zugzwang.core.why_now import run as RUN
        srv = self._srv
        try:
            while True:
                with self._cond:
                    if not self._jobs:
                        return
                    _key, job = self._jobs.popitem(last=True)
                # the engine here, and no review in flight (its searches are not interleaved with another's)
                yield net.When(lambda: srv.engine_ready() and not srv._jobs and not srv._engine_held)
                t1 = time.monotonic()
                try:
                    eng = srv.lite()                    # before the hold: a failure here leaves nothing held
                except Exception as exc:                # said, as the desktop's runner says it, and on to the next
                    logger.exception("why it works now: no engine")
                    self._emit("move_why_now", {"key": job["key"], "error": str(exc)})
                    continue
                srv._engine_held = True
                try:
                    while True:
                        eng.pending_ok = True
                        try:
                            answer = present(RUN.judge(job["item"], self.search), job["item"])
                            break
                        except SearchPending:
                            pass
                        finally:
                            eng.pending_ok = False
                        yield None
                    self.keep(job["cache"], answer)
                    self._emit("move_why_now", {"key": job["key"], **answer})
                except Exception as exc:
                    logger.exception("why it works now failed")
                    self._emit("move_why_now", {"key": job["key"], "error": str(exc)})
                finally:
                    eng.settled()
                    srv._engine_held = False
                    now = time.monotonic()
                    self.timings.append((now - job["t0"], now - t1))
        finally:
            self._task_on = False

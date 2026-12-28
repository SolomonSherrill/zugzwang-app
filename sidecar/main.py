#!/usr/bin/env python3
"""
Zugzwang sidecar — exposes the existing Python core to the Tauri frontend.

Protocol: newline-delimited JSON over stdio (stdout = protocol, stderr = logs).

  Request   →  {"id": 1, "method": "new_game", "params": {...}}
  Response  ←  {"id": 1, "result": {...}}            (or {"id": 1, "error": {"message": ...}})
  Event     ←  {"event": "engine_move", "data": {...}}   (pushed, no id)

Threading mirrors the PyQt app's model:
  • app thread  — owns GameSession and the sqlite connection (the Qt "main
    thread" role); processes one inbox item at a time, so all state mutation
    and DB writes are serialized.
  • stdin thread — parses requests and enqueues them (never blocks on work).
  • engine thread — runs Stockfish searches; results re-enter the app thread
    through the inbox, like a queued signal. A generation counter discards
    stale results the same way StockfishWorker._skip does.

Layout (CLEAN-1 C, 2026-12-02): the RPC methods live in sidecar/features/, one module per feature, each a mixin of
Server below with the runners and helpers only it uses; this file keeps the start-up, the app thread's loop, the
dispatch and the state every feature shares (Server.__init__, _boot). A feature's change goes in its own file.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import sys
import threading
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import zugzwang.config as C
from zugzwang.config import DB_PATH, SKILL_DEFAULT
from zugzwang.core import backups  # noqa: E402
from zugzwang.core.database import Database
from zugzwang.core.engine_locator import find_stockfish
from zugzwang.core.game import GameSession
from zugzwang.core.openings import OpeningsBook
from zugzwang.core.friends.runner import FriendsRunner

# CLEAN-1 C: the features, one module each in sidecar/features/ (its folder on the path: a test loads this file by
# its path, not as a script)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import common  # noqa: E402
from features import app as F_app  # noqa: E402
from features import backups as F_backups  # noqa: E402
from features import books as F_books  # noqa: E402
from features import play as F_play  # noqa: E402
from features import games as F_games  # noqa: E402
from features import review as F_review  # noqa: E402
from features import records as F_records  # noqa: E402
from features import coach as F_coach  # noqa: E402
from features import insights as F_insights  # noqa: E402
from features import spar as F_spar  # noqa: E402
from features import maia as F_maia  # noqa: E402
from features import puzzles as F_puzzles  # noqa: E402
from features import trainer as F_trainer  # noqa: E402
from features import repertoire as F_repertoire  # noqa: E402
from features import explorer as F_explorer  # noqa: E402
from features import friends as F_friends  # noqa: E402
from features import check as F_check  # noqa: E402
from features import cost as F_cost  # noqa: E402
from features import whynow as F_whynow  # noqa: E402
from features import level as F_level  # noqa: E402
from features import reports as F_reports  # noqa: E402
from features import rules as F_rules  # noqa: E402
from features.books import BookRunner, RelabelRunner  # noqa: E402
from features.coach import CoachRunner  # noqa: E402
from features.common import PROTOCOL_VERSION, _log_path  # noqa: E402
from features.engine import EngineBudget, _analysis_engine_starter  # noqa: E402
from features.games import SyncRunner  # noqa: E402
from features.insights import InsightsRunner  # noqa: E402
from features.play import EngineWorker  # noqa: E402
from features.puzzles import PuzzleImportRunner  # noqa: E402
from features.review import AnalysisRunner, FenAnalysisRunner  # noqa: E402
from features.trainer import CoverageRunner, TrainerBookRunner  # noqa: E402

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="[sidecar] %(message)s")
logger = logging.getLogger(__name__)

#: Rotated at 1 MB, three old files kept: a month of ordinary use is well under that.
LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 3


def _setup_file_logging() -> Path | None:
    """W21: stderr reaches only the webview's `console.debug` (`sidecar.ts`), and the
    Tauri log file stayed 0 bytes while the sidecar reported a missing book. So the
    sidecar keeps its own log file, timestamped, for every build. Uncaught exceptions,
    on the main thread or a worker, go to it too. A log that cannot be opened is
    reported on stderr and is not fatal."""
    from logging.handlers import RotatingFileHandler
    path = _log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=LOG_MAX_BYTES,
                                      backupCount=LOG_BACKUPS, encoding="utf-8")
    except OSError as exc:
        logger.warning("cannot open the log file %s: %s", path, exc)
        return None
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(threadName)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    if root.getEffectiveLevel() > logging.INFO:     # basicConfig is a no-op if the root
        root.setLevel(logging.INFO)                 # already has a handler
    logging.captureWarnings(True)

    def log_uncaught(exc_type, exc, tb) -> None:
        logger.critical("uncaught exception", exc_info=(exc_type, exc, tb))

    def log_thread_uncaught(args) -> None:
        if args.exc_type is not SystemExit:
            logger.critical("uncaught exception in thread %s",
                            args.thread.name if args.thread else "?",
                            exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = log_uncaught
    threading.excepthook = log_thread_uncaught
    logger.info("sidecar starting: protocol %s, pid %s, python %s, log %s",
                PROTOCOL_VERSION, os.getpid(), sys.version.split()[0], path)
    return path


# Methods that reply from a worker thread instead of returning a result.
# _handle_request passes req_id through and does not reply on their behalf.
# CLEAN-1 C: each feature module lists its own (`DEFERRED`).
_DEFERRED_METHODS = frozenset().union(*(m.DEFERRED for m in (
    F_app, F_books, F_play, F_games, F_review, F_records, F_coach, F_insights, F_spar, F_maia, F_puzzles, F_trainer,
    F_repertoire, F_explorer, F_friends, F_backups, F_check, F_cost, F_level, F_whynow, F_reports, F_rules)))


class Server(F_app.AppMixin, F_books.BooksMixin, F_play.PlayMixin, F_games.GamesMixin, F_review.ReviewMixin,
             F_records.RecordsMixin, F_coach.CoachMixin, F_insights.InsightsMixin, F_spar.SparMixin, F_maia.MaiaMixin,
             F_puzzles.PuzzlesMixin, F_trainer.TrainerMixin, F_repertoire.RepertoireMixin, F_explorer.ExplorerMixin,
             F_friends.FriendsMixin, F_backups.BackupsMixin, F_check.CheckMixin, F_cost.CostMixin,
             F_level.LevelMixin, F_whynow.WhyNowMixin, F_reports.ReportsMixin, F_rules.RulesMixin):
    """Runs on the app thread; everything that touches the session or the DB
    goes through the inbox."""

    def __init__(self) -> None:
        common.report_for = self.report_for_exception     # REPORTS-1: deferred methods' errors carry a report too
        self._inbox: queue.Queue = queue.Queue()
        self._engine = EngineWorker()
        self._budget = EngineBudget()
        self._analysis = AnalysisRunner(self.post_call, self._budget)
        self._live = FenAnalysisRunner()
        # ANALYSIS-2 C: labels on dragged moves and Analysis's moves (core/label_runner.py), an engine of its own
        from zugzwang.core.label_runner import LabelRunner
        self._labels = LabelRunner(_analysis_engine_starter("Label engine"), common._emit, lambda: self._openings,
                                   self._label_background, on_busy=self._budget.labelling)
        self._user_rating: tuple[float, int | None] | None = None
        self._importer = PuzzleImportRunner(self.post_call, install=self._install_puzzles_file)
        self._coverage = CoverageRunner(self.post_call)
        self._sync = SyncRunner(self.post_call, self._budget)
        self._insights: InsightsRunner | None = None  # created in _boot, needs db_path
        self._relabel = RelabelRunner(
            on_done=lambda: self.post_call(self._after_relabel))
        self._books = BookRunner(self.post_call)
        self._trainer_book = TrainerBookRunner(self.post_call)
        # Friends (FRIENDS-1 C): created here, its threads start at the first friends_ call
        self._friends = FriendsRunner(self.post_call, common._emit, lambda: self._db_path)
        self._friends._app_db = lambda: self._db
        self._friends._save_friend_game = self._save_friend_game
        self._facts_refill_running = False
        # COACH-1 C: the coach's moments refill (analysis thread) and the overview (its own thread)
        self._coach: CoachRunner | None = None       # created in _boot, needs db_path
        self._sync.on_finished = self._after_sync
        # BRIL-3 C: the brilliant backfill (analysis thread); its reading for background_jobs (None: not running)
        self._brilliant_running = False
        self._brilliant_again = False
        self._brilliant_reading: dict | None = None
        self._coach_refill_running = False
        self._coach_again = False
        # COACH-2 D (ruling CB1): what background_jobs reports. A game analysis by its run id (the latest is
        # the one running: a new one cancels the one before), the coach's reading by runs done of runs to read.
        self._coach_reading = None
        # Runs a book switch relabelled while a refill was in flight: their facts are deleted
        # again and recomputed when that refill ends (it may have read the old labels).
        self._facts_dirty: set[int] = set()
        self._openings: OpeningsBook | None = None
        # The opening trainer's own book (OPEN-1): the book in use unless that is the elite book,
        # which is for Review's book moves only (`books.trainer_spec`). The same object as
        # `_openings` when both read one file.
        self._trainer_openings: OpeningsBook | None = None
        self._db: Database | None = None
        self._db_path: Path | None = None
        self._session: GameSession | None = None
        self._spar = None                 # COACH-3: the OpponentGame while Spar's coach or Humanlike plays
        self._skill = SKILL_DEFAULT
        self._running = True

    # ── app-thread loop ───────────────────────────────────────────────────────

    def run(self) -> None:
        self._boot()
        while self._running:
            kind, payload = self._inbox.get()
            if kind == "request":
                self._handle_request(payload)
            elif kind == "call":
                try:
                    payload()
                except Exception:
                    logger.exception("queued call failed")
            elif kind == "stop":
                self._running = False
        self._engine.shutdown()
        self._analysis.shutdown()
        self._live.shutdown()
        self._labels.shutdown()
        if self._line_check is not None:
            self._line_check.shutdown()
        if self._cost is not None:
            self._cost.shutdown()
        if self._why_now is not None:
            self._why_now.shutdown()
        if getattr(self, "_analysis_live", None) is not None:
            self._analysis_live.shutdown()
        self._sync.shutdown()
        self._relabel.shutdown()
        self._books.shutdown()
        self._trainer_book.shutdown()
        if self._maia_dl is not None:
            self._maia_dl.shutdown()
        if self._maia_rt is not None:
            self._maia_rt.shutdown()
        if self._default_timer is not None:
            self._default_timer.cancel()
        self._friends.shutdown()
        if self._insights:
            self._insights.shutdown()
        if self._coach:
            self._coach.shutdown()
        if self._trainer_openings and self._trainer_openings is not self._openings:
            self._trainer_openings.close()
        if self._openings:
            self._openings.close()
        if self._db:
            self._db.close()
        logger.info("sidecar stopped")

    def post_request(self, req: dict) -> None:
        self._inbox.put(("request", req))

    def post_call(self, fn) -> None:
        self._inbox.put(("call", fn))

    def post_stop(self) -> None:
        self._inbox.put(("stop", None))

    def _boot(self) -> None:
        db_path = Path(os.environ.get("ZUGZWANG_DB", DB_PATH))
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db_path = db_path
        # FIX-1 E4: a restore asked for before the restart puts its backup in the database's place before it is opened
        try:
            restored = backups.apply_pending_restore(db_path)
            if restored is not None:
                logger.info("restore: %s", restored)
        except Exception:
            logger.exception("restore failed")
        self._db = Database(db_path)
        # SYNC-FIX (S6): the copies Chess.com's new game links made are removed once, after a verified backup (-app-repair),
        # before anything reads games (the coach, Insights, the refills). A database with none is not written.
        try:
            from zugzwang.core import sync_repair
            repaired = sync_repair.run_at_start(self._db, db_path)
            if repaired is not None:
                logger.info("sync repair done: %d copies removed, backup %s", repaired["copies"], repaired["backup"])
        except Exception:
            logger.exception("sync repair failed")     # never a reason to fail boot; the backup, if made, is kept
        self._insights = InsightsRunner(db_path)
        self._coach = CoachRunner(db_path)
        self._coach.on_items = lambda items: self.post_call(lambda: self._save_practice_items(items))
        self._coach.on_retire = lambda plan: self.post_call(lambda: self._retire_practice_items(plan))
        # After the migrations (Database() ran them), before anything reads labels.
        try:
            self._relabel.check(db_path)
        except Exception:
            logger.exception("relabel check failed")
        # R6-REFILL: missing or stale pattern facts, in the background. A relabel in progress
        # would make them stale again; it starts the refill when it finishes.
        try:
            if self._relabel.state != "running":
                self._start_facts_refill()
        except Exception:
            logger.exception("pattern facts refill not started")   # never a reason to fail boot
        # COACH-1 C: the coach's moments for runs that have none, in the background; the overview
        # is built from what is there now and again when the refill ends.
        try:
            self._start_coach_refill()
        except Exception:
            logger.exception("coach refill not started")
        # LEVEL-1 C: Maia's probabilities for the runs that have none, only with the model installed
        try:
            self._start_level_fill()
        except Exception:
            logger.exception("level fill not started")
        # BRIL-3 C: the brilliant backfill of runs at this classifier version; a relabel in progress starts it when
        # it finishes (_after_relabel)
        try:
            if self._relabel.state != "running":
                self._start_brilliant_backfill()
        except Exception:
            logger.exception("brilliant backfill not started")
        # BOOK-DL: a book switch the app closed during resumes (its download is done; it
        # backs up again and relabels what is left). BOOK2 (FIX-B10): never beside the relabel on
        # update, which would label a run from flags the switch is rewriting; it waits for it.
        # CHECK-1 C: each download has its own part file; one the app was closed (or killed) during is removed here, before
        # any download of this run starts
        try:
            from zugzwang.core import books as core_books
            gone = core_books.remove_stale_parts()
            if gone:
                logger.info("removed %d unfinished book download(s): %s", len(gone), ", ".join(gone))
        except Exception:
            logger.exception("stale book parts not removed")
        try:
            self._book_resume_pending = True
            self._resume_book_switch()
        except Exception:
            logger.exception("opening book resume failed")
        # Before the engine, and unconditionally: nothing the book feeds —
        # opening labels, the whole trainer — needs Stockfish, so gating it on
        # the engine would take the trainer down with a missing binary.
        self._openings = OpeningsBook()
        self._load_trainer_book()
        # POLISH-1 D: the engine starts while requests are answered; `ready` follows when it is up. Waiting for it here
        # held every request of the app's start (Home's among them) for Stockfish's 1.2-1.3 s launch
        # (review/scratch/polish1/boot_profile.out)
        self._start_engine_in_background(find_stockfish())
        # ANALYSIS-2 B7: Your games read back (or built) in the background a few seconds after the start, so the explorer's
        # first open does not build it
        t = threading.Timer(5.0, lambda: self.post_call(self._explorer_games_refresh))
        t.daemon = True
        t.start()
        # FIX-1 E4: the weekly backup, a little after the start, on its own thread
        try:
            self._start_weekly_backup()
        except Exception:
            logger.exception("weekly backup not started")
    _db_path: Path | None = None

    def _start_engine(self, sf_path: Path | None) -> bool:
        """Bring the engine up and announce the outcome as `ready`.

        Shared by boot and `set_stockfish_path`, so a user who locates the binary
        after a failed boot lands in the state a successful boot would have left.
        """
        if sf_path is None:
            logger.warning("engine not found")
            common._emit("ready", {"ok": False, "error": "Stockfish not found"})
            return False
        self._engine.start(str(sf_path))
        self._engine.ready.wait(timeout=15)
        return self._announce_engine(sf_path)

    def _start_engine_in_background(self, sf_path: Path | None) -> None:
        """Boot's engine start (POLISH-1 D): the engine thread launches it, a waiter posts `_announce_engine` back to the
        app thread when it is up (or after 15 s, as `_start_engine` waits), and the request loop runs meanwhile. A
        request needing the engine queues on the engine thread behind its launch, as it did behind the boot."""
        if sf_path is None:
            self._start_engine(None)
            return
        self._engine.start(str(sf_path))
        engine = self._engine

        def wait() -> None:
            engine.ready.wait(timeout=15)
            self.post_call(lambda: self._announce_engine(sf_path))
        threading.Thread(target=wait, name="engine-ready", daemon=True).start()

    def _announce_engine(self, sf_path: Path) -> bool:
        """The engine's outcome as `ready` (and the log line the launch check reads)."""
        ok = self._engine.error is None
        # The launch check (packaging/launch_check.py) and a tester's log both read this.
        if ok:
            logger.info("engine ready: %s", sf_path)
        else:
            logger.warning("engine failed to start: %s (%s)", sf_path, self._engine.error)
        common._emit("ready", {
            "ok": ok,
            "error": self._engine.error,
            "protocol": PROTOCOL_VERSION,
            "stockfish": str(sf_path),
        })
        return ok

    # ── dispatch ──────────────────────────────────────────────────────────────

    def _handle_request(self, req: dict) -> None:
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        handler = getattr(self, f"rpc_{method}", None)
        if handler is None:
            common._reply_error(req_id, f"unknown method: {method}")
            return
        if method.startswith("friends_") and not C.FRIENDS_ENABLED:
            # ruling L4: kept out of packaged builds until the owner approves the legal texts
            common._reply_error(req_id, "Friends is not in this build of Zugzwang.")
            return
        if method in F_check.LINE_CHECK_METHODS and not C.LINE_CHECK_ENABLED:
            # CHECK-2 B's switch: on in every build since FIX-2 C (owner, 2026-12-06); off before it in a packaged build
            common._reply_error(req_id, F_check.NOT_AVAILABLE)
            return
        if method in F_cost.COST_METHODS and not C.COST_ENABLED:
            # COST-3 C (owner, 2026-12-07, "go"): the move's cost; COST-6 E: off only where no set is on (config.COST_SETS, one switch each)
            common._reply_error(req_id, F_cost.NOT_AVAILABLE)
            return
        if method in F_whynow.WHY_NOW_METHODS and not C.WHY_NOW_SETS:
            # WHY-NOW-2 E: "why it works now" for the sets in config.WHY_NOW_SETS (SHIP-1 Z4: good moves and missed chances in every build)
            common._reply_error(req_id, F_whynow.NOT_AVAILABLE)
            return
        try:
            if method in _DEFERRED_METHODS:
                common.deferred_methods[req_id] = method   # REPORTS-1: its catch-all's report names the method
                handler(req_id, **params)  # replies from its own thread
            else:
                common._reply(req_id, handler(**params))
        except Exception as exc:
            logger.exception("error in %s", method)
            # REPORTS-1 (R4): an exception that is not a deliberate one carries its report's text, for "Send a report"
            common._reply_error(req_id, str(exc), report=self.report_for_exception(method, exc))


#: The argument the app passes when it spawns the packaged sidecar (`src/lib/sidecar.ts`,
#: `capabilities/beta.json`). Nothing else passes it.
APP_LAUNCH_FLAG = "--app"

#: Exit status of a frozen sidecar that refused to open the default database.
EXIT_REFUSED_DEFAULT_DB = 2


def refuse_default_db(frozen: bool, argv: list[str], env) -> str | None:
    """The live-database guard (BETA-PUB, owner 2026-11-12): a packaged or frozen sidecar
    started by anything but the app — a test, a script, `--help` typed at a shell — must
    not open the user's database. It opens one only when given an explicit path
    (`ZUGZWANG_DB`, or a data folder in `ZUGZWANG_DATA_DIR`) or when the app launched it
    (`--app`). Returns why it refuses, or None to go ahead. A checkout (not frozen) is
    unchanged: the owner's dev run and the test suite pass paths as before.

    The incident it closes: an early BETA session ran a frozen build's `--help`; it opened
    `~/.zugzwang/zugzwang.db`, ran the migrations and waited on stdin (BETA.md, "Found
    while building")."""
    if not frozen:
        return None
    if env.get("ZUGZWANG_DB") or env.get("ZUGZWANG_DATA_DIR"):
        return None
    if APP_LAUNCH_FLAG in argv[1:]:
        return None
    return ("zugzwang-sidecar: refusing to open the default user database "
            f"({DB_PATH}) — this sidecar was not started by the app. Set ZUGZWANG_DB to a "
            "database file (or ZUGZWANG_DATA_DIR to a data folder) to run it by hand.")


def main() -> None:
    # The webview writes UTF-8; Windows' locale code page is not (BETA, M13). The packaged
    # build also runs in UTF-8 mode (packaging/sidecar.spec); this covers a dev run.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    # Before the log file: it lives beside the database, so even opening it would write
    # into the folder the guard protects.
    refusal = refuse_default_db(bool(getattr(sys, "frozen", False)), sys.argv, os.environ)
    if refusal:
        sys.stderr.write(refusal + "\n")
        sys.stderr.flush()
        raise SystemExit(EXIT_REFUSED_DEFAULT_DB)
    _setup_file_logging()
    server = Server()

    def read_stdin() -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except json.JSONDecodeError:
                logger.warning("bad json: %.120s", line)
                continue
            server.post_request(req)
        # stdin closed → frontend is gone; stop so chess.engine's non-daemon
        # asyncio threads don't block interpreter exit
        server.post_stop()

    # MAIA-1B E: on Windows, with Maia's switch on, numpy is imported now, before the stdin thread starts reading. Loading
    # its maths library initialises a C runtime that asks Windows about the standard handles, and that waits behind a
    # pending read on the stdin pipe: imported later, the first prediction hung until the next request came
    # (review/scratch/maia1/e_ci.md). With the switch off nothing of Maia's runs; elsewhere numpy stays loaded on first use.
    if sys.platform == "win32":
        from zugzwang import maia
        if maia.enabled():
            from zugzwang.maia.runtime import prepare
            prepare()
    threading.Thread(target=read_stdin, name="stdin", daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()

"""WEB-0 B2 (WEB.md W4): the sidecar in a browser's worker, under Pyodide.

The desktop's `Server` is reused whole: its dispatch (`_handle_request`), its `rpc_` methods and its persistence. What differs:

- **No threads.** A browser worker under Pyodide has none. Before `Server` is built every `Thread.start` is *parked* (the thread
  object is kept, never run), so the runners' constructors succeed. A `DEFERRED` method (one that replies from a thread) without a
  web twin is refused with `NOT_ON_THE_WEB` before it runs; any other method that parks a thread while it runs (sync, puzzle
  import, …: WEB-1's) has its reply replaced by `NOT_ON_THE_WEB` (`_refuse_parked`), and the play engine (its thread parked at
  start) refuses every request, so no screen waits for work that never runs.
- **A stepped job runner.** Analysing a game is a job: `step()` runs one slice of it (the searches behind one ply) and returns;
  the worker answers every queued request between steps (`handle`), so a click waits for one slice at most, never a game.
- **The engine** is Stockfish 18 lite in the same worker (`zugzwang/web/engine.py`), its run stored as `"Stockfish lite"` (never
  standard: `db.model.standard_run_sql`). WEB-0b X3, X5: or the full engine (`kind` "full", its runs stored as `"Stockfish web"`,
  never standard either), in a layout: `one` (in this worker), `shared:N` (a review's plies shared between N engine workers,
  `zugzwang/web/shared.py`) or `threads:N` (the multi-threaded build in its own worker at N threads). *engines* is the worker's
  bridge to engine workers (`run(cmd)`, `start(json)`, `poll(ms)`).
- **Output** goes to a list the worker posts on (`take_output`), not stdout.

WEB-1 B (WEB.md Y2-Y6): the layout `worker` is (a) in its own engine worker: a review's searches are started there and the
job's step yields while they run (`analysis.SearchPending`), so a click never waits for a search. The site boots with no
engine (`attach_engine` brings it when it has downloaded, or the lite fallback); a review asked for before then waits for it.
A run with the app's engine and options is stored as the app's own, "Stockfish" (`_run_engine_name`).

The worker (`desktop/web/core.worker.js`) calls `boot(db_path, engine_run)`, then `handle(line)` per message and `step()` while
`busy()`. Node runs the same calls in `tools/web0/pyodide_node.mjs`."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

#: The message a method gets when the web build cannot run it yet (it needs a thread or a process the browser does not have)
NOT_ON_THE_WEB = "This is not available on the website yet."

_parked: list[str] = []


def _park(self) -> None:
    """`Thread.start` on the web: the thread is kept and never runs (Pyodide has no threads)."""
    _parked.append(self.name)


def prepare(data_dir: str) -> None:
    """Before anything of the core is imported: the data folder (the browser's storage), no threads."""
    os.environ["ZUGZWANG_DATA_DIR"] = data_dir
    os.environ["ZUGZWANG_DB"] = str(Path(data_dir) / "zugzwang.db")
    os.environ.setdefault("ZUGZWANG_WEB", "1")
    threading.Thread.start = _park          # type: ignore[method-assign]
    here = Path(__file__).resolve().parent
    for p in (str(here.parent), str(here)):
        if p not in sys.path:
            sys.path.insert(0, p)


class _Outbox:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def send(self, obj: dict) -> None:
        self.lines.append(json.dumps(obj))


def build(engine_run=None, engines=None, kind: str = "lite", layout: str = "one", hash_mb: int | None = None,
          sha256: str | None = None):
    """The web server, booted. *engine_run* is the engine's synchronous `run(command) -> lines`; *kind* and *layout* as the
    module's docstring (WEB-0b X3, X5); *engines* the bridge for the layouts with engine workers; *hash_mb* (measurement only,
    WEB.md X9) each engine's hash instead of the app's."""
    import main as sidecar_main                       # sidecar/main.py
    from features import common
    from zugzwang.core.database import Database
    from zugzwang.core.openings import OpeningsBook
    from zugzwang.core import labelling, provenance
    from zugzwang.core.analysis import analyze_game_plies, configure_engine_for_analysis
    from zugzwang.web.engine import LiteEngine, engine_name
    from zugzwang.web.shared import SharedReview, _forget
    import web_runners                                # sidecar/web_runners.py (WEB-1 C)

    import zugzwang.config as _C
    from zugzwang.web.engine import FULL_SHA256, app_engine_name
    # WEB-1 B (WEB.md Y2, Y5): the engine may come after the boot (the site loads Python first and the engine when it is
    # wanted: `attach_engine`), so what it is lives in `state`, not in constants
    state = {"kind": kind, "layout": layout, "run": engine_run, "engines": engines, "sha256": sha256}

    def _layout_n(prefix: str) -> int:
        lay = state["layout"]
        return int(lay.split(":", 1)[1]) if lay.startswith(prefix + ":") else 0

    class _StepMeter:
        """The engine as the job sees it, counting searches per step (WEB-0b X10: what made a long step)."""

        def __init__(self, eng) -> None:
            self._e = eng
            self.searches = 0
            self.deep = 0

        def analyse(self, board, limit, **kw):
            self.searches += 1
            if (limit.depth or 0) >= _C.BRILLIANT_VERIFY_DEPTH:
                self.deep += 1
            return self._e.analyse(board, limit, **kw)

        def __getattr__(self, name):
            return getattr(self._e, name)

    outbox = _Outbox()
    common._send = outbox.send                         # every reply and event goes to the outbox

    class WebServer(sidecar_main.Server):
        """`Server` with the web's boot, engine and job runner."""

        def __init__(self) -> None:
            super().__init__()
            self._outbox = outbox
            self._refused: dict[str, list[str]] = {}       # method → the threads it parked (refused: _refuse_parked)
            self._jobs: deque = deque()
            self._step_log: list[dict] = []                 # WEB-0b X10: each step of the last review (ms, event, searches)
            self._lite: LiteEngine | None = None
            # The play engine's thread was parked when Server was built: work queued for it later would never run, so asking
            # it is refused (Play and Spar's engine moves are WEB-1's). The analysis runner's background refills (records
            # caches no screen waits on) stay queued and unrun.
            def _not_on_the_web(*_a, **_k):
                raise RuntimeError(NOT_ON_THE_WEB)
            for name in ("start", "request_move", "request_custom"):
                setattr(self._engine, name, _not_on_the_web)
            # WEB-1 C (WEB.md Y7): the stepped runners (sidecar/web_runners.py), each a task stepped beside the reviews
            self._tasks: list[dict] = []
            self._turn = 0
            self._engine_held = False                       # a why-now judgement is using the engine: reviews wait
            self._relabelling = False                       # BRIL-6 E1: the kept reviews' relabel is under way
            self._relabel_again = False                     # asked for again meanwhile (a library imported): another pass at its end
            self._sync = web_runners.WebSync(self)
            self._sync.on_finished = self._after_sync

        # ── boot: the parts of the desktop's that make sense in a tab ─────────────────────────────────────────────────

        def _boot(self) -> None:
            db_path = Path(os.environ["ZUGZWANG_DB"])
            db_path.parent.mkdir(parents=True, exist_ok=True)
            self._db_path = db_path
            self._db = Database(db_path)
            self._repair_accuracies("start")
            self._openings = OpeningsBook()
            self._trainer_openings = self._openings
            # WEB-1 C: the coach's overview and Practice items, built in steps (as main.py's _boot wires the desktop's)
            self._coach = web_runners.WebCoach(self, db_path)
            self._coach.on_items = lambda items: self.post_call(lambda: self._save_practice_items(items))
            self._coach.on_retire = lambda plan: self.post_call(lambda: self._retire_practice_items(plan))
            # Practice's probes draw from the puzzle table: on the site, a probe's theme is fetched when none is here
            orig_pick = self._db.pick_probe_puzzle
            self._db.pick_probe_puzzle = lambda tag, rating, rng: self._web_pick_probe(orig_pick, tag, rating, rng)
            # WEB-1: the site boots with no engine and says so in `ready` (ok: analysis waits for the engine, it is not
            # missing); the measurement pages boot with theirs
            common._emit("ready", {"ok": True, "error": None, "protocol": common.PROTOCOL_VERSION,
                                   "stockfish": engine_name(state["kind"]) if state["run"] else None, "web": True,
                                   "engine": state["kind"] if state["run"] else None, "layout": state["layout"]})
            self._start_relabel()

        def _start_relabel(self) -> None:
            """BRIL-6 E1: reviews of an older classifier version, kept in this browser or just imported, relabelled in steps in the
            background (`web_runners.relabel_reviews`). A failure here never stops the site."""
            try:
                from zugzwang.core import relabel
                if self._relabelling:
                    self._relabel_again = True
                    return
                if self._db is None or not (
                        relabel.stale_run_ids(self._db._conn) or web_runners.stale_facts(self._db._conn)):
                    return
                self._relabelling = True
                self.add_task("relabel", web_runners.relabel_reviews(self))
            except Exception:
                logging.getLogger(__name__).exception("relabel not started")

        def _after_library_import(self, out: dict) -> None:
            self._start_relabel()                           # an imported library's reviews may be older
            super()._after_library_import(out)

        def attach_engine(self, run, engines_=None, kind_: str = "full", layout_: str = "worker",
                          sha256: str | None = None) -> dict:
            """WEB-1 B: the engine, loaded after the boot (the full one, or the lite fallback). Reviews waiting for it start."""
            if self._lite is not None:
                self._lite.abort_pending()
            state.update(kind=kind_, layout=layout_, run=run, engines=engines_, sha256=sha256)
            self._lite = None
            common._emit("web_engine", {"state": "ready", "engine": kind_, "layout": layout_,
                                        "standard": self._run_engine_name() == "Stockfish"})
            return {"engine": kind_, "layout": layout_}

        def detach_engine(self) -> None:
            """WEB-1 B: the page asked for another engine. Reviews running on this one are cancelled (their screens hear so); a
            review asked after this waits for the new engine (WEB-1 B's checker, round 1, 3)."""
            for job in list(self._jobs):
                if job.get("gen") is not None:
                    self._on_analysis_event(job["gameId"], job["runId"], ("cancelled",))
            self._drop_jobs()
            state.update(run=None, engines=None, sha256=None)
            self._lite = None

        def _run_engine_name(self) -> str:
            """WEB-1 B4 (WEB.md Y5, D2): the name a review is stored with. The app's own ("Stockfish", standard at depth 14)
            when the engine and options are the app's: the full single-threaded build (its sha256 the one WEB-0b measured),
            one engine (in this worker or its own engine worker), the app's hash, and the app's book open; otherwise the
            web's names, never standard (lite; the full engine in any other layout or option, or without the book)."""
            from zugzwang.core import books as _books
            web_book = getattr(self, "_web_book", None)
            default_sha = next(b.sha256 for b in _books.MANIFEST if b.id == _books.DEFAULT_ID)
            app = (state["kind"] == "full" and state["layout"] in ("one", "worker") and not hash_mb
                   and state["sha256"] == FULL_SHA256 and self._openings is not None and self._openings.has_book
                   and web_book is not None and web_book["sha256"] == default_sha
                   and not getattr(self, "_web_book_failed", False))
            return app_engine_name() if app else engine_name(state["kind"])

        def engine_ready(self) -> bool:
            return state["run"] is not None

        def lite(self) -> LiteEngine:
            if self._lite is None:
                if state["run"] is None:
                    raise RuntimeError("The engine is not loaded.")
                bridge = state["engines"] if state["layout"] == "worker" else None
                eng = LiteEngine(state["run"], bridge=bridge)
                # kept only once configured (WEB-1 addendum 2: a configure that fails left an unconfigured engine for the
                # next call, which searched at the build's defaults without a word); the next call starts and configures again
                configure_engine_for_analysis(eng)
                if _layout_n("threads"):
                    eng.configure({"Threads": _layout_n("threads")})     # (c): the multi-threaded build at N threads
                if hash_mb:
                    eng.configure({"Hash": int(hash_mb)})
                self._lite = eng
            return self._lite

        # ── the dispatch, between steps ───────────────────────────────────────────────────────────────────────────────

        def handle(self, line: str) -> None:
            try:
                req = json.loads(line)
            except json.JSONDecodeError:
                return
            method = req.get("method", "")
            if method in sidecar_main._DEFERRED_METHODS and not hasattr(self, f"web_{method}"):
                common._reply_error(req.get("id"), NOT_ON_THE_WEB)
                return
            web = getattr(self, f"web_{method}", None)
            if web is not None and method in sidecar_main._DEFERRED_METHODS:
                # a DEFERRED method's twin replies itself, when its task has the answer (WEB-1 C)
                try:
                    web(req.get("id"), **(req.get("params") or {}))
                except Exception as exc:
                    logging.getLogger(__name__).exception("error in %s", method)
                    common._reply_error(req.get("id"), str(exc))
            elif web is not None:
                try:
                    common._reply(req.get("id"), web(**(req.get("params") or {})))
                except Exception as exc:
                    logging.getLogger(__name__).exception("error in %s", method)
                    common._reply_error(req.get("id"), str(exc))
            else:
                parked, mark = len(_parked), len(self._outbox.lines)
                self._handle_request(req)
                if len(_parked) > parked:
                    self._refuse_parked(req, mark, _parked[parked:])
            self._drain()

        def _refuse_parked(self, req: dict, mark: int, threads: list[str]) -> None:
            """The method handed its work to a thread, which never runs here: its reply becomes NOT_ON_THE_WEB, so the screen
            shows "not on the website yet" instead of waiting for work that never happens (sync, puzzle import, …: WEB-1's)."""
            rid = req.get("id")
            logging.getLogger(__name__).warning("%s parked %s: refused on the web", req.get("method"), threads)
            self._refused[req.get("method", "")] = threads
            for i in range(mark, len(self._outbox.lines)):
                try:
                    obj = json.loads(self._outbox.lines[i])
                except (TypeError, ValueError):
                    continue
                if obj.get("id") == rid and "id" in obj and ("result" in obj or "error" in obj):
                    self._outbox.lines[i] = json.dumps({"id": rid, "error": {"message": NOT_ON_THE_WEB}})
                    return
            common._reply_error(rid, NOT_ON_THE_WEB)          # a DEFERRED method that would have answered from its thread

        def _drain(self) -> None:
            """Calls the features posted for the app thread (`post_call`): run now, on this one thread."""
            while not self._inbox.empty():
                kind, payload = self._inbox.get_nowait()
                if kind == "call":
                    try:
                        payload()
                    except Exception:
                        logging.getLogger(__name__).exception("queued call failed")

        def _review_busy(self) -> bool:
            """A review to step: a job in front whose engine is here (a review waiting for the engine's download is not), and
            no why-now judgement holding the engine."""
            return (bool(self._jobs) and not self._engine_held
                    and (self._jobs[0].get("gen") is not None or state["run"] is not None))

        @staticmethod
        def _task_ready(task: dict) -> bool:
            w = task["wait"]
            return w is None or w.ready()

        def busy(self) -> bool:
            """Work to step: a review (`_review_busy`), or a task not waiting (for the network or a condition: the page pumps
            the server when a request ends)."""
            return self._review_busy() or any(self._task_ready(t) for t in self._tasks)

        def add_task(self, name: str, gen) -> None:
            """WEB-1 C: a runner's work (a generator: it yields None to go on, or a `net.Wait`/`net.When` to wait)."""
            self._tasks.append({"name": name, "gen": gen, "wait": None})

        def _step_task(self, task: dict) -> None:
            self._tasks.remove(task)
            try:
                task["wait"] = next(task["gen"])
                self._tasks.append(task)            # round robin: the others go first next time
            except StopIteration:
                pass
            except Exception:
                logging.getLogger(__name__).exception("task %s failed", task["name"])
            self._drain()

        def step(self) -> bool:
            """One slice: of a task, or of the review in front, in turn when both have work. True while work remains."""
            ready = [t for t in self._tasks if self._task_ready(t)]
            review = self._review_busy()
            self._turn += 1
            if ready and (not review or self._turn % 2):
                self._step_task(ready[0])
                return self.busy()
            if not review:
                return False
            self._step_review()
            return self.busy()

        def _start_coach_refill(self) -> None:
            """The coach's moments for new or stale runs (RecordsMixin's, on threads there): a task here (WEB-1 C)."""
            if self._db is None:
                return
            if self._coach_refill_running:
                self._coach_again = True
                return
            self._coach_refill_running = True
            self.add_task("coach-refill", web_runners.coach_refill(self))

        def _cost_runner(self):
            if self._cost is None:
                self._cost = web_runners.WebCost(self)
            return self._cost

        def _why_now_runner(self):
            if self._why_now is None:
                self._why_now = web_runners.WebWhyNow(self)
            return self._why_now

        # ── WEB-1 C (WEB.md Y7): puzzles on demand ──────────────────────────────────────────────────────────────────────
        # The site's set is Lichess's puzzle database split by rating band into small files (tools/web1/puzzle_data.py); the
        # puzzles a session needs are fetched into the puzzle table when asked for (each file checked against the manifest's
        # sha256), so the app's own selection, rating and attempts run on them unchanged.

        _data_base = "./data/"

        def set_data_base(self, base: str) -> None:
            self._data_base = str(base).rstrip("/") + "/"

        def _puzzle_file(self, path: str, sha: str | None = None) -> bytes:
            import js  # type: ignore[import-not-found]
            data = bytes(js.zugzwangGet(self._data_base + "puzzles/" + path).to_bytes())
            if sha is not None and hashlib.sha256(data).hexdigest() != sha:
                raise RuntimeError(f"puzzles/{path} is not the manifest's")
            return data

        def _puzzle_manifest(self) -> dict:
            if getattr(self, "_pz_man", None) is None:
                self._pz_man = json.loads(self._puzzle_file("manifest.json"))
            return self._pz_man

        def _puzzle_index(self, band: str) -> dict:
            cache = self.__dict__.setdefault("_pz_index", {})
            if band not in cache:
                man = self._puzzle_manifest()
                cache[band] = json.loads(self._puzzle_file(f"{band}/index.json", man["bands"][band]["index"]))
            return cache[band]

        def _puzzle_positions(self, lo: int, hi: int, themes: list[str] | None) -> dict[str, list[int]]:
            """Per band, the positions of the set's puzzles rated *lo*..*hi* with every one of *themes*."""
            man = self._puzzle_manifest()
            step = int(man["band"])
            out = {}
            for band in man["bands"]:
                if int(band) + step <= lo or int(band) > hi:
                    continue
                idx = self._puzzle_index(band)
                pos = {n for n, r in enumerate(idx["ratings"]) if lo <= r <= hi}
                for t in themes or []:
                    pos &= set(idx["themes"].get(t, []))
                if pos:
                    out[band] = sorted(pos)
            return out

        #: puzzle files fetched at most per request (about 150 KB each)
        PUZZLE_FILES_PER_ASK = 3

        def _fill_puzzles(self, target_rating: float, rating_range: int, themes: list[str] | None, want: int,
                          max_files: int | None = None, force: bool = False) -> int:
            """Fetch files of the set until *want* puzzles for this selection are here and not among the last attempts (the
            selection's own rule, `select_puzzles`), or none is left to fetch. Returns the files fetched. *force* fetches
            (up to *max_files*) whatever is here: a probe needs a puzzle never tried, which the count does not see."""
            import csv
            import io
            import random
            from zugzwang.core import puzzle_core
            lo, hi = int(target_rating - rating_range), int(target_rating + rating_range)
            conn = self._db._conn

            def have() -> int:
                q = ("SELECT COUNT(*) FROM puzzles p {join} WHERE {match} p.rating BETWEEN ? AND ? AND p.id NOT IN "
                     "(SELECT puzzle_id FROM puzzle_attempts ORDER BY attempted_at DESC LIMIT 200)")
                if themes:
                    m = " ".join(f'"{t}"' for t in themes)
                    return conn.execute(q.format(join="INNER JOIN puzzle_themes_fts ON p.rowid = puzzle_themes_fts.rowid",
                                                 match="puzzle_themes_fts MATCH ? AND"), (m, lo, hi)).fetchone()[0]
                return conn.execute(q.format(join="", match=""), (lo, hi)).fetchone()[0]

            if not force and have() >= want:
                return 0
            max_files = self.PUZZLE_FILES_PER_ASK if max_files is None else max_files
            man = self._puzzle_manifest()
            row = conn.execute("SELECT value FROM meta WHERE key='web_puzzle_files'").fetchone()
            done = set(json.loads(row[0])) if row else set()
            part = int(man["part"])
            # the files with the most puzzles for this selection first, at most PUZZLE_FILES_PER_ASK of them per request (a
            # click waits for those; the next request fetches more)
            counts: dict[str, int] = {}
            for band, pos in self._puzzle_positions(lo, hi, themes).items():
                for n in pos:
                    counts[f"{band}/{n // part}"] = counts.get(f"{band}/{n // part}", 0) + 1
            todo = [k for k in counts if k not in done]
            random.shuffle(todo)
            todo.sort(key=lambda k: -counts[k])
            todo = todo[:max_files]
            fetched = 0
            now = datetime.now(timezone.utc).isoformat()
            for key in todo:
                band, k = key.split("/")
                data = self._puzzle_file(f"{band}/{k}.csv", man["bands"][band]["parts"][int(k)])
                for rec in csv.reader(io.StringIO(data.decode("utf-8"))):
                    pid, fen, moves, rating, rd, pop, nb, th, url, tags = (rec + [""] * 10)[:10]
                    cur = conn.execute(puzzle_core._INSERT_SQL, (pid, fen, moves.strip(), int(rating), int(rd), int(pop),
                                                                 int(nb), th, url or None, tags or None, now))
                    if cur.rowcount:
                        conn.execute("INSERT INTO puzzle_themes_fts(rowid, themes) VALUES (?, ?)", (cur.lastrowid, th))
                done.add(key)
                fetched += 1
                meta = {"web_puzzle_files": json.dumps(sorted(done)), "puzzles_imported": "1", "puzzles_source": "website",
                        "puzzles_source_date": str(man.get("sourceDate") or ""), "puzzles_imported_at": now}
                conn.executemany("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", list(meta.items()))
                conn.commit()
                if not force and have() >= want:
                    break
            return fetched

        def rpc_next_puzzles(self, target_rating: float, rating_range: int, themes: list[str] | None = None,
                             limit: int = 10) -> dict:
            try:
                self._fill_puzzles(float(target_rating), int(rating_range), themes or None, max(int(limit) * 3, 30))
            except Exception:
                logging.getLogger(__name__).exception("puzzles: the site's files could not be read")
            return super().rpc_next_puzzles(target_rating, rating_range, themes, limit)

        def rpc_count_theme_puzzles(self, themes: list[str], rating_range: int) -> dict:
            """The site's set (every band's index), not only the puzzles fetched so far."""
            rating, _rd, _v = self._db.get_puzzle_rating()
            try:
                pos = self._puzzle_positions(int(rating - rating_range), int(rating + rating_range), list(themes or []))
                return {"count": sum(len(p) for p in pos.values())}
            except Exception:
                logging.getLogger(__name__).exception("puzzles: the site's index could not be read")
                return super().rpc_count_theme_puzzles(themes, rating_range)

        # ── WEB-1 D (WEB.md Y8): the library on this browser ──────────────────────────────────────────────────────

        def web_library_import(self, req_id, path: str) -> None:
            """Import a library on the site: the file the page handed the worker (`libraryPut`, in the browser's storage at
            *path*), merged as the app merges one (`_library_merge`), then removed. The site keeps no backups."""
            from zugzwang.web.sqlite_shim import vfs_name

            def drop() -> None:
                try:
                    import js
                    js.zugzwangSqlPool.unlink(vfs_name(str(path)))
                except Exception:
                    pass
            self._library_merge(req_id, path)
            drop()

        def _repair_accuracies(self, when: str) -> None:
            """ACC-FIX C3 (core/accuracy_repair.py): stored reviews whose accuracy is not a value in 0-100, worked out again from
            their stored moves; nothing is written when there is nothing to repair. A failure here never stops the site.
            REAL-FIX C3 (core/real_repair.py): with them, every other REAL: the puzzle rating replayed from the attempts where a bad
            read left its mark (never a clean library), the others recomputed or NULL when out of range."""
            from zugzwang.core import real_repair
            try:
                out = real_repair.repair(self._db, rating=True)
                acc = out.get("accuracies") or {}
                if acc.get("repaired") or acc.get("failed") or (out.get("rating") or {}).get("replayed"):
                    logging.getLogger(__name__).warning("REAL repair at %s: %s", when, out)
            except Exception:
                logging.getLogger(__name__).exception("REAL repair at %s failed", when)

        def library_flush(self) -> str:
            """Called by the worker before it copies the library out (Download my library): what this connection wrote is
            committed, so the file is whole; returns the file's name in the browser's storage."""
            from zugzwang.web.sqlite_shim import vfs_name
            if self._db is not None and self._db._conn.in_transaction:
                self._db._conn.commit()
            return vfs_name(str(self._db_path))

        def library_close(self) -> None:
            """Called by the worker before it deletes everything on this browser: no task or review runs on, and the
            database is closed (its files are let go)."""
            self._relabel_again = False                     # a relabel dropped here must not start its next pass
            self._tasks.clear()
            self._drop_jobs()
            if self._db is not None:
                try:
                    self._db.close()
                except Exception:
                    pass
                self._db = None

        def _probes_possible(self) -> bool:
            """Practice's probes (puzzles of a theme): the site's set is there whenever its manifest is."""
            try:
                return bool(self._puzzle_manifest()["count"])
            except Exception:
                return False

        def _web_pick_probe(self, orig, tag: str, rating: float, rng: int):
            """A probe of *tag*: from the puzzles here, else from a file of the set fetched for it; a Practice request
            fetches at most PUZZLE_FILES_PER_ASK files in all (`rpc_practice_session`'s budget), the next fetches more."""
            pz = orig(tag, rating, rng)
            budget = getattr(self, "_probe_budget", 0)
            if pz is None and budget > 0:
                try:
                    self._probe_budget = budget - self._fill_puzzles(float(rating), int(rng), [tag], 1, max_files=1,
                                                                     force=True)
                except Exception:
                    self._probe_budget = 0
                    logging.getLogger(__name__).exception("puzzles: no probe fetched")
                pz = orig(tag, rating, rng)
            return pz

        def rpc_practice_session(self, group: str | None = None) -> dict:
            self._probe_budget = self.PUZZLE_FILES_PER_ASK
            try:
                return super().rpc_practice_session(group)
            finally:
                self._probe_budget = 0

        def rpc_puzzle_status(self) -> dict:
            out = super().rpc_puzzle_status()
            try:
                man = self._puzzle_manifest()
            except Exception:
                return out
            # the site's set is always there (fetched as it is needed): its size, its date, and no download to offer
            out.update(imported=True, count=man["count"], source="website", sourceDate=man.get("sourceDate"),
                       csvPath=None, csvExists=False, web=True)
            return out

        def web_report_send(self, text: str) -> dict:
            """WEB-1 F (WEB.md Y13b): a report on the website, checked here as the app checks it (check_text: only a report Zugzwang
            makes, scrubbed); the page then posts it, as it is, to the address answered (the core cannot reach the network).
            {"ok": False, "post": <url>}: the page's to send."""
            from features.reports import NOT_SENT_DEV, reports_url
            from zugzwang.core import error_report as er
            url = reports_url()
            if url is None:
                raise RuntimeError(NOT_SENT_DEV)
            try:
                er.check_text(text, self._scrubber())
            except er.NotAReport as exc:
                raise RuntimeError(f"Not sent: this is not a report Zugzwang makes ({exc}).") from None
            return {"ok": False, "post": url + "/v1/reports"}

        def web_rules_status(self, req_id, fetch: bool = False, raw: str | None = None) -> None:
            """WEB-1 F (WEB.md Y13): the rules file on the website. The page fetches it (the core cannot reach the network) and hands
            it in as *raw*; it is checked and kept as the desktop's fetch is (signature, schema, serial, expiry). *fetch* alone
            fetches nothing here. Answered at once, on the dispatch."""
            from zugzwang.core import rules as core_rules
            if raw is not None:
                core_rules.store().take(raw.encode("utf-8"))
            common._reply(req_id, core_rules.status())

        def web_check_usernames(self, req_id, chesscom: str = "", lichess: str = "") -> None:
            """Settings' check on the website (WEB-1 C): the reply comes when both sites have answered."""
            self.add_task("usernames", web_runners.check_usernames(req_id, {
                "chesscom": chesscom if isinstance(chesscom, str) else "",
                "lichess": lichess if isinstance(lichess, str) else ""}))

        def _start_job(self, job: dict) -> None:
            """WEB-1: a review queued before the engine came gets its engine, its stored name and its generator now."""
            eng = self.lite()
            eng.settled()                                   # nothing kept from an earlier review
            job["eng"] = eng
            job["bookEpoch"] = getattr(self, "_book_epoch", 0)  # any book opened or failing after this: not the app's run
            meter = _StepMeter(eng)
            name = self._run_engine_name()
            prov = provenance.engine_run(engine_name=eng.id.get("name"), engine_path=None, depth=job["depth"],
                                         has_book=self._openings is not None and self._openings.has_book)
            if getattr(self, "_web_book", None):
                prov["book"] = dict(self._web_book)          # the book served to the site (WEB-1 B3), as the app records its own
            prov["web"] = {"engine": state["kind"], "layout": state["layout"], "sha256": state["sha256"],
                           "hash_mb": int(hash_mb) if hash_mb else _C.ANALYSIS_HASH_MB}
            self._db._conn.execute("UPDATE analysis_runs SET engine_name=?, provenance_json=? WHERE id=?",
                                   (name, json.dumps(prov), job["runId"]))
            self._db._conn.commit()
            rec = self._db.get_game(job["gameId"])
            ratings = labelling.game_ratings(rec.source, rec.pgn)
            shared_n = _layout_n("shared")
            if shared_n > 1:
                eng_ = state["engines"]
                job["gen"] = SharedReview(meter, rec.pgn, job["depth"], shared_n, openings=self._openings, ratings=ratings,
                                          start=lambda lists: eng_.start(json.dumps(lists)), poll=lambda ms: eng_.poll(ms),
                                          options={"Hash": int(hash_mb)} if hash_mb else None)
            else:
                job["gen"] = analyze_game_plies(meter, rec.pgn, job["depth"], openings=self._openings, ratings=ratings)
            job["meter"] = meter
            job["engine"] = name

        def _step_review(self) -> bool:
            """One slice of the job in front: the searches behind one ply event. True while work remains."""
            if not self._jobs:
                return False
            job = self._jobs[0]
            if job.get("gen") is None:
                if state["run"] is None:
                    return False
                try:
                    self._start_job(job)
                except Exception as exc:
                    self._jobs.popleft()
                    self._on_analysis_event(job["gameId"], job["runId"], ("error", str(exc)))
                    return bool(self._jobs)
            meter = job.get("meter")
            s0, d0 = (meter.searches, meter.deep) if meter else (0, 0)
            t0 = time.perf_counter()
            eng = job.get("eng")
            if eng is not None:
                eng.pending_ok = True                        # WEB-1 B1: the job's searches run on the engine worker
            try:
                ev = next(job["gen"])
                if ev[0] == "searching":                      # (b): the engine workers are still on their ranges
                    self._step_log.append({"ms": round((time.perf_counter() - t0) * 1000, 1), "event": "searching"})
                    return True
            except StopIteration:
                self._jobs.popleft()
                return bool(self._jobs)
            except Exception as exc:
                self._jobs.popleft()
                self._on_analysis_event(job["gameId"], job["runId"], ("error", str(exc)))
                return bool(self._jobs)
            finally:
                if eng is not None:
                    eng.pending_ok = False
            # at its end, a run started as the app's is the app's only if it still would be (its book read whole, the same book)
            if ev[0] == "done" and job.get("engine") == app_engine_name() and (
                    self._run_engine_name() != app_engine_name()
                    or getattr(self, "_book_epoch", 0) != job.get("bookEpoch", 0)):
                self._db._conn.execute("UPDATE analysis_runs SET engine_name=? WHERE id=?", (engine_name(state["kind"]), job["runId"]))
                self._db._conn.commit()
            if ev[0] == "ply":
                job["plies"] += 1
            if meter is not None:
                self._step_log.append({"ms": round((time.perf_counter() - t0) * 1000, 1), "event": ev[0],
                                       "ply": ev[1] if ev[0] == "ply" else None, "searches": meter.searches - s0,
                                       "deep": meter.deep - d0})
            self._on_analysis_event(job["gameId"], job["runId"], ev)
            if ev[0] != "ply":
                self._jobs.popleft()
            self._drain()
            return bool(self._jobs)

        def take_output(self) -> list[str]:
            out, self._outbox.lines = self._outbox.lines, []
            return out

        # ── the web's own versions of the methods that ran on a thread ───────────────────────────────────────────────

        def rpc_analyze_game(self, game_id: int, depth: int | None = None) -> dict:
            import zugzwang.config as C
            rec = self._db.get_game(game_id)
            if rec is None:
                raise RuntimeError(f"no game with id {game_id}")
            depth = int(depth) if depth else int(C.ANALYSIS_STANDARD_DEPTH)
            if not (C.ANALYSIS_DEPTH_MIN <= depth <= C.ANALYSIS_AGAIN_DEPTH_MAX):
                raise ValueError(f"depth {depth} is outside {C.ANALYSIS_DEPTH_MIN}..{C.ANALYSIS_AGAIN_DEPTH_MAX}")
            # a new analysis replaces the one in flight, as on the desktop; its screen hears so (WEB-1 C's checker)
            for old in list(self._jobs):
                self._on_analysis_event(old["gameId"], old["runId"], ("cancelled",))
            self._drop_jobs()
            self._step_log = []
            # stored at once (the screen follows its id); its engine's name and provenance are set when its engine starts it
            # (`_start_job`): at once when the engine is here, else when its download ends (WEB-1 B2)
            run_id = self._db.save_analysis_run(game_id=game_id, engine_name=engine_name(state["kind"] or "full"),
                                                depth=depth)
            self._analysis_jobs[run_id] = {"gameId": game_id, "runId": run_id, "depth": depth, "done": 0, "total": 0}
            job = {"gameId": game_id, "runId": run_id, "gen": None, "plies": 0, "t0": time.monotonic(), "depth": depth}
            self._jobs.append(job)
            if state["run"] is not None:
                self._start_job(job)
            else:
                common._emit("web_engine", {"state": "waiting", "gameId": game_id, "runId": run_id})
            return {"runId": run_id, "depth": depth, "engine": job.get("engine") or engine_name(state["kind"] or "full"),
                    "waitingForEngine": state["run"] is None}

        def rpc_cancel_analysis(self) -> dict:
            for job in self._jobs:
                self._on_analysis_event(job["gameId"], job["runId"], ("cancelled",))
            self._drop_jobs()
            return {"ok": True}

        def _drop_jobs(self) -> None:
            """The jobs dropped; for (b), the engine workers' ranges in flight aborted (WEB-0b: their answers are never read)."""
            if state["engines"] is not None and any(isinstance(j.get("gen"), SharedReview) for j in self._jobs):
                state["engines"].abort()
                _forget(self.lite())        # engine 1's options as its aborted range left them are not known: sent again next time
            elif self._lite is not None and self._jobs:
                self._lite.abort_pending()  # WEB-1 B1: the running search's answer is never read
            self._jobs.clear()

        def _explorer_games_refresh(self) -> None:
            pass

        def _start_level_fill(self) -> None:
            pass

        # ── WEB-1 B5 (WEB.md Y6): a lite run (the fallback) shows the board, the graph and the engine's lines, no labels ──────

        def _lite_run(self, game_id: int, run_id: int | None):
            from zugzwang.core.db.model import is_lite_engine
            run = self._db.load_review_run(game_id, run_id)
            return run if run is not None and is_lite_engine(run.engine_name) else None

        def rpc_get_game(self, game_id: int, run_id: int | None = None) -> dict:
            out = super().rpc_get_game(game_id, run_id)
            a = out.get("analysis")
            if a is not None:
                from zugzwang.core.db.model import is_lite_engine
                eng = next((r["engine"] for r in out.get("runs", []) if r["id"] == a["runId"]), None)
                a["labels"] = not is_lite_engine(eng)
                if not a["labels"]:
                    for m in a["moves"]:
                        m["classification"] = ""
                    a["whiteAccuracy"] = a["blackAccuracy"] = None
                    a["summary"] = {}
            return out

        def rpc_game_report(self, game_id: int, run_id: int | None = None) -> dict:
            if self._lite_run(game_id, run_id) is None:
                return super().rpc_game_report(game_id, run_id)
            db = self._db
            real = db.load_review_run
            db.load_review_run = lambda *_a, **_k: None          # the report of a game with no labelled run
            try:
                out = super().rpc_game_report(game_id, run_id)
            finally:
                db.load_review_run = real
            out["lite"] = True
            return out

        def rpc_explain_move(self, game_id: int, ply: int, run_id: int | None = None) -> dict:
            if self._lite_run(game_id, run_id) is not None:
                raise RuntimeError("No labels in a lite review.")
            return super().rpc_explain_move(game_id, ply, run_id)

        def rpc_review_extras(self, game_id: int, run_id: int | None = None) -> dict:
            if self._lite_run(game_id, run_id) is not None:
                raise RuntimeError("No labels in a lite review.")
            return super().rpc_review_extras(game_id, run_id)

        def web_web_has_games(self) -> dict:
            """WEB-1 B2: whether games are already here (a computer then starts the full engine's download at once); WEB-1 E: and
            how many reviews have finished ("Get the app" shows only after the first)."""
            c = self._db._conn
            return {"games": c.execute("SELECT COUNT(*) FROM games").fetchone()[0],
                    "reviews": c.execute("SELECT COUNT(*) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0]}

        def web_web_measure_store(self, pgn: str, source: str, external_id: str) -> dict:
            """WEB-1 B3 (measurement only): a game stored as sync stores it (its source and id), so its review reads its ratings
            as the app's does (`labelling.game_ratings` by source)."""
            out = self.rpc_import_pgn(pgn)
            gid = out.get("gameId") or (out.get("gameIds") or [None])[0]
            self._db._conn.execute("UPDATE games SET source=?, external_id=? WHERE id=?", (source, external_id, gid))
            self._db._conn.commit()
            return {"gameId": gid}

        def web_web_steps(self) -> dict:
            """WEB-0b X10: the last review's steps: each one's milliseconds, its event, its searches and deep checks."""
            return {"steps": list(self._step_log), "engine": state["kind"], "layout": state["layout"]}

        def web_web_bench(self, depth: int = 16) -> dict:
            """The engine alone, on three fixed positions at a fixed depth (fresh hash): its nodes are the build's identity,
            its milliseconds the speed of this device (the throttling checks read it)."""
            import chess
            import chess.engine
            eng = self.lite()
            fens = [chess.STARTING_FEN, "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
                    "r2q1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R w KQ - 0 9"]
            t0 = time.perf_counter()
            nodes = 0
            for fen in fens:
                info = eng.analyse(chess.Board(fen), chess.engine.Limit(depth=int(depth)), game=object())
                nodes += int(info.get("nodes") or 0)
            return {"depth": int(depth), "nodes": nodes, "ms": round((time.perf_counter() - t0) * 1000, 1),
                    "engine": eng.id.get("name")}

        # ── storage measurements (WEB.md W12): copies of one reviewed game, written as a review writes them ───────────

        def _db_bytes(self) -> dict:
            import sqlite3
            if sqlite3.__name__ != "sqlite3":            # storage B: the files are SQLite WASM's (OPFS), not Python's
                c = self._db._conn
                out = {}
                for name, label in (("main", "db"), ("pz", "db-puzzles")):
                    pc = c.execute(f"PRAGMA {name}.page_count").fetchone()[0]
                    ps = c.execute(f"PRAGMA {name}.page_size").fetchone()[0]
                    out[label] = pc * ps
                return out
            self._db._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            p = Path(self._db_path)
            files = {s: (p.parent / (p.name + s)) for s in ("", "-wal", "-shm")}
            return {("db" + s): (f.stat().st_size if f.exists() else 0) for s, f in files.items()}

        def web_web_storage_bench(self, n: int = 20, lines: bool = True, run_id: int | None = None) -> dict:
            """*n* copies of a complete run's game and its review, each written as the app writes a review (the game, the run,
            one commit per ply, the completion). *lines* False stores no MultiPV lines (`lines` empty, `lines_json` NULL: the best line only).
            The milliseconds per game are the database's (Python's sqlite3 on the worker's file system); the sync to the
            browser's storage follows in the worker and is timed there."""
            import dataclasses
            import uuid
            conn = self._db._conn
            src = run_id or conn.execute("SELECT MAX(id) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0]
            if src is None:
                raise RuntimeError("no complete run to copy: review a game first")
            run = conn.execute("SELECT game_id, engine_name, depth, payload_json, white_accuracy, black_accuracy, "
                               "final_lines_json FROM analysis_runs WHERE id=?", (src,)).fetchone()
            rec = self._db.get_game(run[0])
            mas = self._db.load_move_analyses(src)
            before = self._db_bytes()
            ms = []
            for i in range(int(n)):
                t0 = time.perf_counter()
                gid = self._db.save_game(played_at=f"2026-01-01T00:{(i // 60) % 60:02d}:{i % 60:02d}+00:00",
                                         player_color=rec.player_color, skill_level=0, result=rec.result,
                                         termination=rec.termination, move_count=rec.move_count, pgn=rec.pgn,
                                         final_fen=rec.final_fen, opening_eco=rec.opening_eco, opening_name=rec.opening_name,
                                         source="lichess", external_id="bench-" + uuid.uuid4().hex[:12])
                rid = self._db.save_analysis_run(game_id=gid, engine_name=run[1], depth=run[2])
                for ma in mas:
                    self._db.save_move_analysis(rid, ma if lines else dataclasses.replace(ma, lines=[]))
                summary = json.loads(run[3] or "{}")
                self._db.complete_analysis_run(rid, summary, white_accuracy=run[4], black_accuracy=run[5],
                                               final_lines=json.loads(run[6]) if run[6] else None)
                ms.append(round((time.perf_counter() - t0) * 1000, 2))
            after = self._db_bytes()
            return {"games": int(n), "lines": bool(lines), "plies": len(mas), "ms": ms, "before": before, "after": after,
                    "bytesPerGame": round((sum(after.values()) - sum(before.values())) / max(1, int(n)))}

        def web_web_storage_game_begin(self, run_id: int | None = None) -> dict:
            """A review's writes without the engine (WEB.md W6): a copy of a complete run's game and run, its plies written
            one by one by `web_storage_game_ply` (each committed, as the analysis loop does), then completed."""
            import uuid
            conn = self._db._conn
            src = run_id or conn.execute("SELECT MIN(id) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0]
            run = conn.execute("SELECT game_id, engine_name, depth FROM analysis_runs WHERE id=?", (src,)).fetchone()
            rec = self._db.get_game(run[0])
            gid = self._db.save_game(played_at="2026-02-01T00:00:00+00:00", player_color=rec.player_color, skill_level=0,
                                     result=rec.result, termination=rec.termination, move_count=rec.move_count,
                                     pgn=rec.pgn, final_fen=rec.final_fen, source="lichess",
                                     external_id="bench-" + uuid.uuid4().hex[:12])
            rid = self._db.save_analysis_run(game_id=gid, engine_name=run[1], depth=run[2])
            self._bench_src = (src, self._db.load_move_analyses(src))
            return {"runId": rid, "plies": len(self._bench_src[1])}

        def web_web_storage_game_ply(self, run_id: int, i: int) -> dict:
            t0 = time.perf_counter()
            self._db.save_move_analysis(run_id, self._bench_src[1][i])
            return {"ms": round((time.perf_counter() - t0) * 1000, 2)}

        def web_web_storage_game_end(self, run_id: int) -> dict:
            conn = self._db._conn
            src = self._bench_src[0]
            run = conn.execute("SELECT payload_json, white_accuracy, black_accuracy, final_lines_json FROM analysis_runs "
                               "WHERE id=?", (src,)).fetchone()
            t0 = time.perf_counter()
            self._db.complete_analysis_run(run_id, json.loads(run[0] or "{}"), white_accuracy=run[1],
                                           black_accuracy=run[2], final_lines=json.loads(run[3]) if run[3] else None)
            return {"ms": round((time.perf_counter() - t0) * 1000, 2)}

        def web_web_storage_count(self) -> dict:
            c = self._db._conn
            return {"games": c.execute("SELECT COUNT(*) FROM games").fetchone()[0],
                    "runs": c.execute("SELECT COUNT(*) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0],
                    "plies": c.execute("SELECT COUNT(*) FROM move_analyses").fetchone()[0],
                    "integrity": c.execute("PRAGMA integrity_check").fetchone()[0], **self._db_bytes()}

        def web_web_storage_rows(self, run_id: int | None = None) -> dict:
            """What storage B's measurement writes (WEB.md W6): the schema as created here and one reviewed game's rows,
            with the statements a review runs, so B writes exactly A's data."""
            c = self._db._conn
            src = run_id or c.execute("SELECT MAX(id) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0]
            schema = [r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE "
                                              "'sqlite_%' ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END, rowid")]

            def rows(sql, args):
                cur = c.execute(sql, args)
                cols = [d[0] for d in cur.description]
                return {"columns": cols, "rows": [list(r) for r in cur.fetchall()]}
            run = rows("SELECT * FROM analysis_runs WHERE id=?", (src,))
            gid = run["rows"][0][run["columns"].index("game_id")]
            return {"schema": schema, "game": rows("SELECT * FROM games WHERE id=?", (gid,)), "run": run,
                    "moves": rows("SELECT * FROM move_analyses WHERE run_id=? ORDER BY ply", (src,))}

        # ── data on demand (WEB.md W7) ───────────────────────────────────────────────────────────────────────────────

        def _open_range(self, url: str):
            import js                                     # the worker's zugzwangRange / zugzwangSize
            from zugzwang.web.remote import RangeFile
            size = int(js.zugzwangSize(url))
            if size < 0:
                return None
            return RangeFile(lambda a, b: js.zugzwangRange(url, a, b).to_bytes(), size, name=url)

        def _open_chunked(self, folder: str):
            """WEB-1 B3: a file served as chunk files (`remote.chunked_fetch`): its RangeFile and its manifest."""
            import js
            from zugzwang.web.remote import CHUNK_DIR, RangeFile, chunked_fetch
            base = folder.rstrip("/") + "/"
            man = json.loads(bytes(js.zugzwangGet(base + "manifest.json").to_bytes()).decode())
            sums = man.get("chunks") or []

            def get(k: int) -> bytes:
                try:
                    data = bytes(js.zugzwangGet(f"{base}{CHUNK_DIR}/{k}").to_bytes())
                except Exception:
                    self._web_book_failed = True     # not read: the review in flight is not the app's (checker, round 3)
                    self._book_epoch = getattr(self, "_book_epoch", 0) + 1
                    raise
                # each chunk checked against the manifest's sha256 for it (the whole file's was checked when it was built)
                if k >= len(sums) or hashlib.sha256(data).hexdigest() != sums[k]:
                    # the book read is not the book recorded: the review in flight is not the app's (WEB-1 B's checker, round 2)
                    self._web_book_failed = True
                    self._book_epoch = getattr(self, "_book_epoch", 0) + 1
                    raise OSError(f"{man['file']}: chunk {k} is not the manifest's")
                return data
            return RangeFile(chunked_fetch(get, man["bytes"], man["chunk"]), man["bytes"], block=man["chunk"],
                             name=man["file"]), man

        def web_web_book_open(self, folder: str) -> dict:
            """WEB-1 B3 (WEB.md Y4): the app's book in use, served as chunks under *folder* with its ZBI1 index
            (`<folder>/index.zbi`), opened as the review's book. Its name and sha256 go on every run's provenance."""
            import js
            from zugzwang.web import remote
            rf, man = self._open_chunked(folder)
            index = bytes(js.zugzwangGet(folder.rstrip("/") + "/index.zbi").to_bytes())
            # the manifest names every chunk's and the index's sha256; a manifest without them, or an index that is not the
            # manifest's, opens no book (its runs are then not the app's: _run_engine_name)
            if len(man.get("chunks") or []) != man.get("count") or hashlib.sha256(index).hexdigest() != man.get("index_sha256"):
                raise RuntimeError(f"{folder}: the book's manifest does not describe it (chunks or index)")
            self._openings._reader = remote.RemoteBookReader(rf, index)
            self._book_file = rf
            self._web_book = {"file": man["file"], "sha256": man["sha256"]}
            self._web_book_failed = False
            self._book_epoch = getattr(self, "_book_epoch", 0) + 1     # a review running now did not read this book whole
            return {"entries": len(self._openings._reader), "bytes": rf.size, "file": man["file"]}

        def web_web_data_open(self, book: str | None = None, explorer: str | None = None) -> dict:
            """The opening book (*book*: its URL; its ZBI1 index at *book* + ".zbi") and the explorer's files (*explorer*:
            the folder URL the manifest's file names are under), read over range requests."""
            from zugzwang.web import remote
            out = {}
            if book:
                self._web_book = None               # a book with no record of which: its runs are never the app's (WEB-1 B5)
                self._book_epoch = getattr(self, "_book_epoch", 0) + 1
                rf = self._open_range(book)
                ix = self._open_range(book + ".zbi")
                if rf is None or ix is None:
                    raise RuntimeError(f"no book at {book}")
                self._openings._reader = remote.RemoteBookReader(rf, ix.read())
                self._book_file = rf
                out["book"] = {"entries": len(self._openings._reader), "indexBytes": ix.size, "bytes": rf.size}
            if explorer:
                self._explorer()["lib"] = remote.RemoteLibrary(explorer, self._open_range)
                out["explorer"] = explorer
            return out

        def web_web_data_bench(self, fens: list[str]) -> dict:
            """C6: each position looked up in the book and the elite explorer, as Review and the explorer panel do: requests,
            bytes and milliseconds per lookup (the first lookups open the files: counted apart)."""
            import chess
            from zugzwang.core import explorer as E
            lib = self._explorer()["lib"]
            out = {"book": [], "explorer": []}
            for fen in fens:
                board = chess.Board(fen)
                if self._openings.reader is not None:
                    st = dict(self._book_file.stats)
                    t0 = time.perf_counter()
                    n = len(self._openings.book_moves(board))
                    ms = (time.perf_counter() - t0) * 1000
                    out["book"].append({"ms": round(ms, 2), "moves": n,
                                        "requests": self._book_file.stats["requests"] - st["requests"],
                                        "bytes": self._book_file.stats["bytes"] - st["bytes"]})
                if hasattr(lib, "stats"):
                    st = lib.stats()
                    t0 = time.perf_counter()
                    r = E.lookup(board, "elite", library=lib)
                    ms = (time.perf_counter() - t0) * 1000
                    s2 = lib.stats()
                    out["explorer"].append({"ms": round(ms, 2), "rows": len(r["rows"]), "missing": r.get("missing"),
                                            "requests": s2["requests"] - st["requests"], "bytes": s2["bytes"] - st["bytes"]})
            return out

        def web_web_status(self) -> dict:
            """The web build's own state: the engine, the parked threads, the job in flight."""
            return {"engine": self._lite.id.get("name") if self._lite else None, "parkedThreads": list(_parked), "refused": dict(self._refused),
                    "jobs": [{"gameId": j["gameId"], "runId": j["runId"], "plies": j["plies"]} for j in self._jobs],
                    "db": str(self._db_path)}

    server = WebServer()
    server._boot()
    server._drain()
    return server

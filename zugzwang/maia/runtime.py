"""Maia loaded only while in use (MAIA-1B D; MAIA.md; owner, 2026-12-01: "load the model only while a Maia feature is
in use").

One `Runtime` per sidecar, created on the first Maia request (never with the switch off). Its own thread does every
load, prediction and unload, one at a time, so the dispatch loop never waits on Maia and the engine's threads are never
shared with it. One model is in memory at a time: asking for the other unloads the first. A model is loaded on the first
prediction that needs it (its sha256 checked against the manifest the first time in a process) and unloaded after
`IDLE_S` seconds with no prediction.

Threads (`THREADS`): numpy's maths library starts its own pool; Maia asks for THREADS threads, set before numpy is first
imported (net.limit_threads). Measured and chosen in MAIA-1B D (review/scratch/maia1/d_threads.out).
"""
from __future__ import annotations

import gc
import os
import logging
import queue
import threading
import time
from typing import Any, Callable

from zugzwang.maia import models
from zugzwang.maia.net import limit_threads

logger = logging.getLogger(__name__)

#: MAIA-1B D: the threads Maia's maths may use (review/scratch/maia1/d_threads.out, d_engine.out): 1. More bought no
#: speed on this Mac (23M one position 9.32 / 9.87 / 9.26 ms at 1 / 2 / 4 threads, d_speed.out), and beside one engine they took more
#: of it (Maia busy without a pause: the engine's nodes per second -11.6 % at 1 thread, -13.9 % at 2, -18.8 % at 4; beside
#: four engines -26.4 %, -18.3 %, -17.5 %, noisy). Even 1 thread slows an engine while Maia works without a pause; one
#: prediction a move (about 9 ms for 23M) is too short to show. Scheduling Maia's batch work when no engine searches is
#: left to the feature that uses it (COACH-3; MAIA-1B report).
THREADS = 1
#: MAIA-1B D: seconds without a prediction before the model is unloaded (d_memory.out)
IDLE_S = 120.0
#: MAIA-1B D: positions per forward pass inside a request (a request may ask for any number): 16 keeps the batch's
#: working memory (which the allocator keeps after an unload) to about a third of 64's for 7 to 13 % less throughput
#: (d_memory.out)
BATCH = 16


#: MAIA-1B D: the scheduling class of Maia's thread: "" leaves it as the sidecar's; "utility" or "background" lower it
#: (macOS QoS classes, run mostly on the efficiency cores; on Windows below-normal / lowest priority). Left unchanged:
#: measured on a loaded machine, a lowered thread starved (79M's one position 511 ms median, 1.4 s p90, d_engine.out)
#: while the engine's gain could not be told from the load's noise. The measurement tools set it (ZUGZWANG_MAIA_PRIORITY).
PRIORITY = ""


def lower_priority(kind: str) -> str:
    """Lower the calling thread's scheduling class; returns what was set (or why not). macOS: its QoS class (Apple
    silicon runs utility and background work mostly on the efficiency cores); Windows: below-normal priority."""
    import ctypes
    import sys
    if not kind:
        return "unchanged"
    try:
        if sys.platform == "darwin":
            qos = {"utility": 0x11, "background": 0x09}[kind]
            libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            libc.pthread_set_qos_class_self_np.argtypes = [ctypes.c_uint, ctypes.c_int]
            rc = libc.pthread_set_qos_class_self_np(qos, 0)
            return f"qos {kind}" if rc == 0 else f"qos failed ({rc})"
        if sys.platform == "win32":
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentThread.restype = ctypes.c_void_p
            k32.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
            ok = k32.SetThreadPriority(k32.GetCurrentThread(), -1 if kind == "utility" else -2)
            return f"priority {'below normal' if kind == 'utility' else 'lowest'}" if ok else "priority failed"
        return "unchanged (no call on this platform)"
    except Exception as exc:
        return f"unchanged ({exc})"


def release_memory() -> None:
    """Hand the memory the model and its batches used back to the system. The C allocator keeps large freed blocks
    for reuse (macOS's footprint stayed at its peak after an unload without this, d_memory.out); each platform has a
    call that returns them: macOS malloc_zone_pressure_relief, glibc malloc_trim, the Windows CRT's _heapmin."""
    import ctypes
    import sys
    try:
        if sys.platform == "darwin":
            libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            libc.malloc_zone_pressure_relief.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            libc.malloc_zone_pressure_relief(None, 0)
        elif sys.platform == "win32":
            ctypes.CDLL("ucrtbase")._heapmin()
        else:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception as exc:                       # a missing call costs memory, never the unload
        logger.info("maia: could not return memory to the system: %s", exc)


#: the thread count numpy was first imported with by prepare(), if it was
_PREPARED: int | None = None


def prepare(threads: int | None = None) -> None:
    """Import numpy now, its threads limited (the sidecar on Windows, before its stdin thread starts: sidecar/main.py)."""
    global _PREPARED
    n = int(threads or os.environ.get("ZUGZWANG_MAIA_THREADS") or THREADS)
    if limit_threads(n):
        _PREPARED = n
    logger.info("maia: importing numpy at start (%d thread%s)", n, "" if n == 1 else "s")
    import numpy  # noqa: F401


class Runtime:
    def __init__(self, threads: int = THREADS, idle_s: float = IDLE_S, clock: Callable[[], float] = time.monotonic,
                 path_for: Callable[[models.ModelSpec], Any] | None = None, batch: int = BATCH,
                 priority: str = PRIORITY) -> None:
        self.threads = threads
        self.batch = batch
        self.priority = priority
        self.priority_set: str | None = None
        self.threads_applied = limit_threads(threads) or _PREPARED == threads
        # numpy (and its maths library's DLL) is first imported here, on the thread that makes the runtime (the
        # sidecar's dispatch thread), not on Maia's own: on Windows the frozen sidecar's first prediction never answered
        # when numpy was first imported on Maia's thread (MAIA-1B E, review/scratch/maia1/e_ci.md)
        # the tools only (tools/maia1/speed.py): an import or load slower than this many seconds dumps every thread's stack
        self._watchdog = float(os.environ.get("ZUGZWANG_MAIA_WATCHDOG") or 0)
        logger.info("maia: importing numpy (%d thread%s)", threads, "" if threads == 1 else "s")
        if self._watchdog:
            import faulthandler
            faulthandler.dump_traceback_later(self._watchdog, repeat=True, exit=False)
        try:
            import numpy  # noqa: F401
        finally:
            if self._watchdog:
                import faulthandler
                faulthandler.cancel_dump_traceback_later()
        logger.info("maia: numpy %s imported", numpy.__version__)
        self.idle_s = idle_s
        self._clock = clock
        self._path_for = path_for or models.model_path
        self._q: queue.Queue = queue.Queue()
        self._net = None
        self.model_id: str | None = None
        self.loaded_at: float | None = None
        self.last_used: float | None = None
        self.load_seconds: float | None = None
        self.loads = 0
        self.unloads = 0
        self._verified: set[tuple] = set()
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="maia", daemon=True)
        self._thread.start()

    # ── the thread ──
    def _run(self) -> None:
        self.priority_set = lower_priority(self.priority)
        while not self._stop:
            timeout = None
            if self._net is not None and self.last_used is not None:
                timeout = max(0.0, self.idle_s - (self._clock() - self.last_used))
            try:
                job = self._q.get(timeout=timeout)
            except queue.Empty:
                if self._net is not None and self._clock() - (self.last_used or 0) >= self.idle_s:
                    self._unload("idle")
                continue
            if job is None:
                break
            job()
        self._unload("shutdown")

    def _load(self, model_id: str) -> None:
        if self.model_id == model_id and self._net is not None:
            return
        self._unload("another model")
        m = models.spec(model_id)
        path = self._path_for(m)
        if not models.installed(m) and path == models.model_path(m):
            raise models.MaiaError(f"{m.label} is not downloaded")
        from pathlib import Path
        st = Path(path).stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
        t0 = time.perf_counter()
        if self._watchdog:
            import faulthandler
            faulthandler.dump_traceback_later(self._watchdog, exit=False)
        try:
            if key not in self._verified and path == models.model_path(m):
                logger.info("maia: %s: checking its sha256", model_id)
                models.verify(m)
                self._verified.add(key)
            from zugzwang.maia.net import Net
            logger.info("maia: %s: mapping %s", model_id, path)
            self._net = Net(path)
        finally:
            if self._watchdog:
                import faulthandler
                faulthandler.cancel_dump_traceback_later()
        self.load_seconds = round(time.perf_counter() - t0, 3)
        self.model_id = model_id
        self.loaded_at = self._clock()
        self.loads += 1
        logger.info("maia: %s loaded in %.2f s (%d threads%s)", model_id, self.load_seconds, self.threads,
                    "" if self.threads_applied else ", numpy was already imported: its own default")

    def _unload(self, why: str) -> None:
        if self._net is None:
            return
        self._net = None
        logger.info("maia: %s unloaded (%s)", self.model_id, why)
        self.model_id = None
        self.loaded_at = None
        self.unloads += 1
        gc.collect()
        release_memory()

    # ── the work ──
    def _predict(self, model_id: str, start_fen: str | None, moves: list[str], plies: list[int] | None,
                 white_elo: int, black_elo: int, value: bool, top: int | None) -> list[dict]:
        import chess
        import numpy as np

        from zugzwang.maia import encode
        self._load(model_id)
        boards = encode.game_positions(start_fen, moves)
        want = [len(moves)] if plies is None else list(plies)
        for p in want:
            if not 0 <= p < len(boards):
                raise ValueError(f"ply {p} is outside the game (0 to {len(boards) - 1})")
        need = sorted(set(want))
        lo = max(0, need[0] - encode.HISTORY + 1)
        pl = {i: encode.planes(boards[i]) for i in range(lo, need[-1] + 1)}
        items = []
        for p in need:
            b = boards[p]
            mv, idx = encode.legal(b)
            hist = [pl[i] for i in range(max(0, p - encode.HISTORY + 1), p + 1)]
            me, them = (white_elo, black_elo) if b.turn == chess.WHITE else (black_elo, white_elo)
            items.append((p, b, mv, idx, encode.stack(hist), me, them))
        out: dict[int, dict] = {}
        live = [it for it in items if len(it[2])]
        for it in items:
            if not len(it[2]):
                out[it[0]] = {"ply": it[0], "fen": it[1].fen(), "moves": [], **({"value": None} if value else {})}
        for s in range(0, len(live), self.batch):
            chunk = live[s:s + self.batch]
            x = np.stack([it[4] for it in chunk])
            se = np.array([it[5] for it in chunk])
            oe = np.array([it[6] for it in chunk])
            res = self._net.forward(x, se, oe, value=value)
            logits, vals = (res if value else (res, None))
            for k, (p, b, mv, idx, _x, _me, _them) in enumerate(chunk):
                z = logits[k, idx].astype(np.float64)
                z = np.exp(z - z.max())
                pr = z / z.sum()
                order = np.argsort(-pr, kind="stable")
                if top:
                    order = order[:top]
                row = {"ply": p, "fen": b.fen(), "moves": [[mv[j].uci(), float(pr[j])] for j in order]}
                if value:
                    row["value"] = [float(v) for v in vals[k]]
                out[p] = row
        self.last_used = self._clock()
        return [out[p] for p in want]

    # ── the API (any thread) ──
    def predict(self, *, model: str | None = None, start_fen: str | None = None, moves: list[str] | None = None,
                plies: list[int] | None = None, white_elo: int = 1500, black_elo: int = 1500, value: bool = False,
                top: int | None = None, on_done: Callable[[list[dict]], None],
                on_error: Callable[[Exception], None]) -> None:
        """Maia's move probabilities at each position *plies* (index i = before move i; default: after the last move)
        of the game *moves* (UCI) from *start_fen*, each side at its rating; the side to move's rating is Maia's
        "self", the other its "opponent". Calls *on_done* (or *on_error*) on Maia's thread."""
        args = (model or models.DEFAULT_ID, start_fen, list(moves or []), plies, int(white_elo), int(black_elo),
                bool(value), top)

        def job() -> None:
            try:
                res = self._predict(*args)
            except Exception as exc:
                logger.exception("maia: prediction failed")
                on_error(exc)
                return
            on_done(res)
        self._q.put(job)

    def predict_sync(self, timeout: float | None = 120.0, **kw) -> list[dict]:
        box: dict = {}
        ev = threading.Event()
        self.predict(on_done=lambda r: (box.update(r=r), ev.set()), on_error=lambda e: (box.update(e=e), ev.set()), **kw)
        if not ev.wait(timeout):
            raise TimeoutError("maia: no answer")
        if "e" in box:
            raise box["e"]
        return box["r"]

    def unload_now(self) -> None:
        """Unload on Maia's thread (a model about to be removed)."""
        ev = threading.Event()
        self._q.put(lambda: (self._unload("asked"), ev.set()))
        ev.wait(30)

    def status(self) -> dict:
        net = self._net
        return {"loaded": self.model_id, "loadSeconds": self.load_seconds, "bytes": net.nbytes if net else None,
                "threads": self.threads, "threadsApplied": self.threads_applied, "idleSeconds": self.idle_s,
                "batch": self.batch, "priority": self.priority_set,
                "loads": self.loads, "unloads": self.unloads}

    def shutdown(self) -> None:
        self._stop = True
        self._q.put(None)
        self._thread.join(timeout=5)

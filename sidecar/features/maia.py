"""Maia: its runtime, its models' download and removal, and its predictions.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED = frozenset({'maia_predict'})


class MaiaDownloadRunner:
    """MAIA-1B D: one Maia model download at a time on its own thread (`zugzwang.maia.models.download`: the books'
    pattern, resumable), with `maia_progress` events ({id, done, total}, once per percent), then `maia_done` ({id}) or
    `maia_error` ({id, message}). Made only with Maia's switch on."""

    def __init__(self) -> None:
        self._cancel = False
        self._thread: threading.Thread | None = None
        self.job: dict | None = None
        self.last: dict | None = None
        #: LEVEL-1 C: called (on the download's thread) once a model is in place: the Server's level fill starts
        self.on_done = None

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, model_id: str) -> None:
        from zugzwang.maia import models
        models.spec(model_id)
        if self.running():
            raise RuntimeError("A Maia model is already being downloaded.")
        self._cancel = False
        self.job = {"id": model_id, "done": 0, "total": 0}
        self._thread = threading.Thread(target=self._run, args=(model_id,), name="maia-download", daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._cancel = True

    def _run(self, model_id: str) -> None:
        from zugzwang.maia import models
        m = models.spec(model_id)
        last = {"pct": -1}

        def progress(got: int, total: int) -> None:
            pct = got * 100 // total
            if pct != last["pct"]:
                last["pct"] = pct
                self.job = {"id": m.id, "done": got, "total": total}
                common._emit("maia_progress", dict(self.job))

        try:
            models.download(m, progress=progress, cancelled=lambda: self._cancel)
        except Exception as exc:
            logger.warning("maia: download of %s stopped: %s", model_id, exc)
            self.job = None
            self.last = {"id": model_id, "ok": False, "message": str(exc)}
            common._emit("maia_error", {"id": model_id, "message": str(exc)})
            return
        logger.info("maia: %s downloaded", m.id)
        self.job = None
        self.last = {"id": model_id, "ok": True}
        common._emit("maia_done", {"id": model_id})
        if self.on_done is not None:
            try:
                self.on_done()
            except Exception:
                logger.exception("maia: after the download")

    def shutdown(self) -> None:
        self._cancel = True


class MaiaMixin:
    """Maia: Server's methods for it, mixed into sidecar/main.py's Server."""

    #: MAIA-1B D: Maia's runtime and its download, made on the first Maia request with the switch on (never otherwise)
    _maia_rt = None

    _maia_dl = None

    # ── Maia (MAIA-1B D; MAIA.md): behind a switch, off ────────────────────────
    # With the switch off (zugzwang.maia.enabled()), each method answers that Maia is off before anything else: no model,
    # download or runtime is made and numpy is never imported. Nothing about Maia's use is sent anywhere.

    @staticmethod
    def _maia_on() -> bool:
        from zugzwang import maia
        return maia.enabled()

    def _maia_runtime(self):
        if self._maia_rt is None:
            import os as _os

            from zugzwang.maia.runtime import BATCH, PRIORITY, THREADS, Runtime
            # the speed runs only (tools/maia1): the thread count, batch and priority measured against the chosen ones
            env = _os.environ
            self._maia_rt = Runtime(threads=int(env.get("ZUGZWANG_MAIA_THREADS") or THREADS),
                                    batch=int(env.get("ZUGZWANG_MAIA_BATCH") or BATCH),
                                    priority=env.get("ZUGZWANG_MAIA_PRIORITY", PRIORITY))
        return self._maia_rt

    def _maia_downloader(self) -> MaiaDownloadRunner:
        if self._maia_dl is None:
            self._maia_dl = MaiaDownloadRunner()
            self._maia_dl.on_done = lambda: self.post_call(self._start_level_fill)    # LEVEL-1 C
        return self._maia_dl

    def rpc_maia_status(self) -> dict:
        """The models (downloaded or not), the one in memory, a download in flight; {"enabled": false} when off."""
        if not self._maia_on():
            return {"enabled": False}
        from zugzwang.maia import models
        self._maia_downloader()
        from zugzwang import maia
        av = maia.availability()
        return {
            "enabled": True,
            # COACH-3 C: whether Maia runs on this machine (Apple silicon before macOS 14: no), and the model that plays
            "available": av["available"],
            "reason": av["reason"],
            "plays": models.playing_id(),
            "models": [{"id": m.id, "label": m.label, "bytes": m.bytes, "sha256": m.sha256, "url": m.url,
                        "default": m.default, "licence": m.licence, "installed": models.installed(m)}
                       for m in models.MANIFEST],
            "defaultId": models.DEFAULT_ID,
            "runtime": self._maia_rt.status() if self._maia_rt is not None else None,
            "job": dict(self._maia_dl.job) if self._maia_dl.running() and self._maia_dl.job else None,
            "last": self._maia_dl.last,
        }

    def rpc_maia_download(self, id: str | None = None) -> dict:
        """Download (resuming any part) and verify model *id* (default: 23M); progress as maia_progress events."""
        if not self._maia_on():
            raise RuntimeError("Maia is off in this build.")
        from zugzwang import maia
        av = maia.availability()
        if not av["available"]:
            raise RuntimeError(av["reason"])
        from zugzwang.maia import models
        m = models.spec(id or models.DEFAULT_ID)
        if models.installed(m):
            return {"started": False, "id": m.id, "installed": True}
        self._maia_downloader()
        self._maia_dl.start(m.id)
        return {"started": True, "id": m.id}

    def rpc_maia_cancel(self) -> dict:
        """Stops a download; its part stays, and the next download resumes it."""
        if not self._maia_on():
            return {"cancelled": False}
        if self._maia_dl is not None and self._maia_dl.running():
            self._maia_dl.cancel()
            return {"cancelled": True}
        return {"cancelled": False}

    def rpc_maia_remove(self, id: str) -> dict:
        """Deletes model *id* (and any part of it), unloading it first if it is in memory."""
        if not self._maia_on():
            raise RuntimeError("Maia is off in this build.")
        from zugzwang.maia import models
        m = models.spec(id)
        if self._maia_dl is not None and self._maia_dl.running() and self._maia_dl.job \
                and self._maia_dl.job["id"] == m.id:
            raise RuntimeError("This model is being downloaded; cancel the download first.")
        if self._maia_rt is not None and self._maia_rt.model_id == m.id:
            self._maia_rt.unload_now()
        models.remove(m)
        return {"removed": m.id}

    def rpc_maia_unload(self) -> dict:
        """Frees the model now (a feature that is done with Maia), instead of after the idle time."""
        if not self._maia_on() or self._maia_rt is None:
            return {"unloaded": False}
        self._maia_rt.unload_now()
        return {"unloaded": True, "runtime": self._maia_rt.status()}

    def rpc_maia_predict(self, req_id, moves: list | None = None, start_fen: str | None = None,
                         plies: list | None = None, white_elo: int = 1500, black_elo: int = 1500,
                         model: str | None = None, value: bool = False, top: int | None = None) -> None:
        """Maia's move probabilities (deferred: replies from Maia's thread). The game is *moves* (UCI) from *start_fen*
        (default the standard start); *plies* are the positions asked for (index i = before move i; default: after the
        last move); each side plays at its rating (Maia's own rating is the side to move's). Loads *model* (default
        23M) on first use; unloads it after the idle time. Replies {"model", "positions": [{"ply", "fen", "moves":
        [[uci, p], ...] most likely first, "value"?: [loss, draw, win] for the side to move}]}."""
        if not self._maia_on():
            common._reply_error(req_id, "Maia is off in this build.")
            return
        from zugzwang.maia import models
        try:
            # COACH-3 C: by default the model that plays (the larger one when both are installed)
            m = models.spec(model or models.playing_id() or models.DEFAULT_ID)
            rt = self._maia_runtime()
        except Exception as exc:
            common._reply_error(req_id, str(exc))
            return
        rt.predict(model=m.id, start_fen=start_fen, moves=list(moves or []), plies=plies, white_elo=white_elo,
                   black_elo=black_elo, value=value, top=top,
                   on_done=lambda rows: common._reply(req_id, {"model": m.id, "positions": rows}),
                   on_error=lambda exc: common._reply_error(req_id, str(exc)))

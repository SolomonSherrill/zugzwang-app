"""The explorer: its files, the user's place in the bands, Your games by position, lookups and downloads.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading

import chess.pgn

from features import common

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


class ExplorerMixin:
    """The explorer: Server's methods for it, mixed into sidecar/main.py's Server."""

    # ── the explorer (ANALYSIS-1 B; OPENING_DATA.md "Explorer slices"): one block of its own ─────────────────────

    def _explorer(self) -> dict:
        """The explorer's state, made on first use: the opened files, the user's games by position, a download job."""
        st = getattr(self, "_explorer_st", None)
        if st is None:
            from zugzwang.core import explorer
            cache = (self._db_path.parent / "cache" / "explorer_games.bin") if self._db_path else None
            st = {"lib": explorer.Library(), "games": explorer.GamesIndex(cache), "games_thread": None,
                  "games_error": None, "job": None, "job_thread": None, "cancel": False, "last": None}
            self._explorer_st = st
        return st

    def _explorer_place(self, speed: str | None, band: int | None) -> dict:
        from zugzwang.core import explorer
        ratings = explorer.user_ratings(self._db_path) if self._db_path else []
        return explorer.place_user(ratings, speed=speed, band=band)

    def rpc_explorer_status(self, speed: str | None = None, band: int | None = None) -> dict:
        """The explorer's files (installed or not), where "Your level" draws from, and any download in flight."""
        from zugzwang.core import explorer
        st = self._explorer()
        info = explorer.manifest_info()
        files = [{"id": s.id, "kind": s.kind, "band": s.band, "speed": s.speed, "bytes": s.bytes,
                  "installed": explorer.installed(s)} for s in explorer.manifest()]
        g = st["games"]
        return {"files": files, "release": info.get("release"), "sources": info.get("sources", {}),
                "placement": self._explorer_place(speed, band), "job": dict(st["job"]) if st["job"] else None,
                "last": st["last"], "gamesReady": bool(self._db_path) and g.ready(self._db_path)}

    def _explorer_games_refresh(self) -> None:
        """ANALYSIS-1 gap 5 (ANALYSIS-2 B7): "Your games" indexed in the background after a sync, an analysis or an
        import, and once after the start, so the explorer's panel opens at once (it says so while one is built)."""
        try:
            if self._db_path is not None:
                self._explorer_games_start()
        except Exception:
            logger.exception("explorer: indexing your games not started")

    def _explorer_games_start(self) -> None:
        st = self._explorer()
        t = st["games_thread"]
        if t is not None and t.is_alive():
            return

        def run(db=self._db_path) -> None:
            try:
                st["games"].ensure(db)
                st["games_error"] = None
                logger.info("explorer: your games indexed in %s s (%s games walked)", st["games"].build_seconds,
                            st["games"].walked)
                common._emit("explorer_games_ready", {"seconds": st["games"].build_seconds})
            except Exception as exc:                # a broken database must not kill the sidecar
                logger.exception("explorer: indexing your games failed")
                st["games_error"] = str(exc)
                common._emit("explorer_games_ready", {"error": str(exc)})

        st["games_thread"] = threading.Thread(target=run, name="explorer-games", daemon=True)
        st["games_thread"].start()

    def rpc_explorer_lookup(self, fen: str, source: str, speed: str | None = None, band: int | None = None) -> dict:
        """The explorer's rows at *fen* from one source: "elite", "level" (the bands around the user, or *band*'s, at
        *speed*) or "games". A file not downloaded: `missing` names it. Your games while being indexed: `pending`."""
        import chess

        from zugzwang.core import explorer
        st = self._explorer()
        board = chess.Board(fen)
        if source == "games":
            if not self._db_path:
                return {"source": source, "rows": [], "total": 0, "white": 0, "draws": 0, "black": 0, "asWhite": 0}
            if not st["games"].ready(self._db_path):
                self._explorer_games_start()
                return {"source": source, "rows": [], "total": 0, "white": 0, "draws": 0, "black": 0,
                        "pending": True, "error": st["games_error"]}
            return {"source": source, **explorer.lookup(board, "games", library=st["lib"], games=st["games"])}
        placement = self._explorer_place(speed, band) if source == "level" else None
        out = explorer.lookup(board, source, library=st["lib"],
                              level_files=placement["files"] if placement else ())
        out["source"] = source
        if placement:
            out["placement"] = placement
        return out

    def rpc_explorer_download(self, ids: list[str]) -> dict:
        """Download explorer files, verified against the manifest; only on the user's click (never in the background
        without the user). Progress as `explorer_progress`, then `explorer_done` or `explorer_error`."""
        from zugzwang.core import explorer
        st = self._explorer()
        if st["job_thread"] is not None and st["job_thread"].is_alive():
            raise RuntimeError("Explorer files are already being downloaded.")
        specs = [explorer.spec(i) for i in ids]
        todo = [s for s in specs if not explorer.installed(s)]
        if not todo:
            return {"started": False}
        total = sum(s.bytes for s in todo)
        st["cancel"] = False
        st["job"] = {"ids": [s.id for s in todo], "done": 0, "total": total}

        def run() -> None:
            base = 0
            last = {"pct": -1}

            def prog(got: int, _n: int) -> None:
                done = base + got
                pct = done * 100 // max(1, total)
                if pct != last["pct"]:
                    last["pct"] = pct
                    st["job"].update(done=done)
                    common._emit("explorer_progress", dict(st["job"]))

            try:
                for s in todo:
                    explorer.download(s, progress=prog, cancelled=lambda: st["cancel"])
                    base += s.bytes
            except Exception as exc:
                logger.warning("explorer download failed: %s", exc)
                st["job"], st["last"] = None, {"ok": False, "message": str(exc)}
                common._emit("explorer_error", {"message": str(exc)})
                return
            st["job"], st["last"] = None, {"ok": True, "ids": [s.id for s in todo]}
            logger.info("explorer: downloaded %s (%s bytes)", [s.id for s in todo], total)
            common._emit("explorer_done", {"ids": [s.id for s in todo]})

        st["job_thread"] = threading.Thread(target=run, name="explorer-download", daemon=True)
        st["job_thread"].start()
        return {"started": True, "total": total}

    def rpc_explorer_cancel(self) -> dict:
        self._explorer()["cancel"] = True
        return {"ok": True}

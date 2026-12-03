"""The app itself: ping, what this build is, the engine's state and path, the background jobs, flags and client errors,
the active screen.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import zugzwang.config as C
from zugzwang.core.engine_locator import find_stockfish, persist_path, popen_engine, stockfish_source
from zugzwang.core.explain import RULE_VERSION

from features.common import PROTOCOL_VERSION, _log_path
from features.games import _game_names

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

#: its RPC methods that answer from a thread of their own (the dispatch passes them the request's id)
DEFERRED: frozenset[str] = frozenset()


class AppMixin:
    """The app itself: Server's methods for it, mixed into sidecar/main.py's Server."""

    # ── methods ───────────────────────────────────────────────────────────────

    def rpc_ping(self) -> dict:
        return {"pong": True, "protocol": PROTOCOL_VERSION}

    def rpc_app_info(self) -> dict:
        """What this build is and where it keeps things (BETA items 2 and 4): the
        Settings "About this build" card and the "flag this" record read it."""
        from zugzwang.build_info import info
        from zugzwang.core.classification import CLASSIFIER_VERSION
        b = info()
        sf = find_stockfish()
        return {
            "version": b["version"], "beta": b["beta"], "commit": b["commit"],
            "builtAt": b["built_at"], "target": b["target"], "frozen": C.FROZEN,
            "dataDir": str(self._db_path.parent if self._db_path else C.USER_DIR),
            "dbPath": str(self._db_path) if self._db_path else None,
            "logPath": str(_log_path()),
            "flagsPath": str(self._flags_path()),
            "flagsDir": str(self._flags_dir_ready()),
            "classifierVersion": CLASSIFIER_VERSION, "ruleVersion": RULE_VERSION,
            "stockfish": str(sf) if sf else None,
            "stockfishSource": C.STOCKFISH_SOURCE_URL,
            "source": C.source_url(b["version"]),
            "licence": "GPL-3.0-or-later",
        }

    # ── "flag this" (BETA item 4) ─────────────────────────────────────────────

    def _flags_path(self) -> Path:
        base = self._db_path.parent if self._db_path else C.USER_DIR
        return base / "flags" / "zugzwang-flags.jsonl"

    def _flags_dir_ready(self) -> Path:
        """The flags folder, created so "Show in folder" has something to reveal."""
        d = self._flags_path().parent
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        return d

    def rpc_flag_item(self, kind: str, shown: str, note: str = "",
                      game_id: int | None = None, ply: int | None = None,
                      label: str | None = None, context: str | None = None) -> dict:
        """Append one tester flag to `<data>/flags/zugzwang-flags.jsonl` and return its path.

        Keyed the house way (platform game id + ply, CLAUDE.md "Measurement house rule"),
        so the owner can find the ply whatever the tester's database ids are. Written
        locally only: nothing is sent anywhere (BETA scope 4). `kind` is what was flagged
        — label, claim, description, report line, report moment — and `shown` the exact
        text on screen."""
        from zugzwang.build_info import info
        from zugzwang.core.classification import CLASSIFIER_VERSION
        kind = str(kind or "").strip()[:40]
        shown = str(shown or "").strip()
        if not kind or not shown:
            raise RuntimeError("Nothing to flag.")
        rec: dict = {
            "flagged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kind": kind, "shown": shown[:2000], "label": label,
            "note": " ".join(str(note or "").split())[:500],
            "context": context,
            "app_version": info()["version"], "build_commit": info()["commit"],
            "classifier_version_app": CLASSIFIER_VERSION, "rule_version": RULE_VERSION,
            "source": None, "platform_game_id": None, "game_id": game_id,
            "ply": ply, "move": None, "fen_before": None, "played_uci": None,
            "run_classifier_version": None, "run_depth": None,
        }
        if game_id is not None and self._db is not None:
            g = self._db.get_game(int(game_id))
            if g is not None:
                rec["source"] = g.source
                rec["platform_game_id"] = g.external_id
                rec["played_at"] = g.played_at
                rec["white"], rec["black"], _, _ = _game_names(g.pgn)
            run = self._db.load_latest_run(int(game_id))
            if run is not None:
                row = self._db._conn.execute(
                    "SELECT classifier_version, depth FROM analysis_runs WHERE id=?",
                    (run.id,)).fetchone()
                if row is not None:
                    rec["run_classifier_version"], rec["run_depth"] = row[0], row[1]
                if ply is not None:
                    ma = next((m for m in self._db.load_move_analyses(run.id)
                               if m.ply == int(ply)), None)
                    if ma is not None:
                        rec["fen_before"], rec["played_uci"] = ma.fen_before, ma.played_uci
                        rec["move"] = f"{int(ply) // 2 + 1}{'.' if int(ply) % 2 == 0 else '...'}"
        path = self._flags_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        with path.open(encoding="utf-8") as fh:
            count = sum(1 for line in fh if line.strip())
        logger.info("flag saved: %s ply %s (%s)", rec["platform_game_id"], ply, kind)
        return {"path": str(path), "count": count}

    def rpc_client_error(self, screen: str = "", message: str = "", stack: str = "") -> dict:
        """FIX-B7 (ruling HF2): a screen that failed while drawing reports here, so the next stuck screen can be
        diagnosed from logs/sidecar.log alone. Logged at ERROR with the error and its stack; never raises."""
        cap = 8000
        logger.error("screen %r failed while drawing: %s\n%s", str(screen)[:80], str(message)[:cap],
                     str(stack)[:cap] or "(no stack)")
        return {"ok": True}

    def rpc_set_active_screen(self, screen: str | None = None) -> dict:
        """The screen the user is looking at, so the engine budget reserves live play
        and the FEN path only while their screens are open (ENG-ALLOC)."""
        self._budget.set_screen(screen)
        return {"screen": screen, "bulkSlots": self._budget.bulk_slots(),
                "cores": self._budget.cores, "ceiling": self._budget.ceiling}

    def rpc_engine_status(self) -> dict:
        """Where Stockfish was resolved from, for the settings screen. Recomputed
        rather than cached because `set_stockfish_path` can change the answer.

        *source* is how it was found (`stockfish_source`: env, bundled, path, chosen);
        *name* is the version the running engine reports over UCI ("Stockfish 18"), given
        only when the running engine is that same binary, else None."""
        path = find_stockfish()
        name = None
        worker = getattr(self, "_engine", None)
        if path is not None and worker is not None and getattr(worker, "_path", None) == str(path):
            name = self._live_engine_version()
        return {"ok": path is not None, "path": None if path is None else str(path),
                "source": stockfish_source(path), "name": name}

    def rpc_set_stockfish_path(self, path: str) -> dict:
        """Adopt a user-picked Stockfish binary, persist it, and re-announce `ready`.

        Validation is a real UCI handshake, not an executable-bit check as the
        PyQt picker does: the mistake worth catching is picking the wrong
        *program*, and only starting it can tell that from a working engine. The
        handshake runs on a throwaway process so a rejected pick leaves the
        currently-running engine, if any, untouched.
        """
        p = Path(path).expanduser()
        try:
            probe = popen_engine(p)
        except Exception as exc:
            raise RuntimeError(f"Not a usable UCI engine: {exc}") from exc
        name = probe.id.get("name", "")
        probe.quit()
        # Persisted before the restart so the choice survives even if starting
        # the real engine then fails for an unrelated reason.
        persist_path(p)
        ok = self._start_engine(p)
        return {"ok": ok, "path": str(p), "name": name}

    def rpc_background_jobs(self) -> dict:
        """COACH-2 D (ruling CB1): everything running in the background, for the sidebar's activity line, the
        Review header and the Games rows; the webview's store reads it at start and keeps it from the events.
        Each has the run id its events carry, so a snapshot never revives a run whose end was announced."""
        analysis = max(self._analysis_jobs.values(), key=lambda j: j["runId"], default=None)
        sync = self._sync
        imp = self._importer
        return {
            "sync": {"running": sync.running(), "run": sync.run_id, "kind": sync.kind,
                     "progress": sync.last_progress if sync.running() else None},
            "analysis": dict(analysis) if analysis else None,
            "coach": dict(self._coach_reading) if self._coach_reading else None,
            # BRIL-3 C: the brilliant backfill's reading by runs done of runs to read
            "brilliant": dict(self._brilliant_reading) if getattr(self, "_brilliant_reading", None) else None,
            "puzzles": {"running": imp.running(), "run": imp.run_id, "kind": imp.kind if imp.running() else None,
                        "progress": imp.last_progress if imp.running() else None},
            # BOARD-1 C11: a book being installed or switched (download, backup, relabel), for the activity line
            "book": dict(self._books.job) if getattr(self, "_books", None) and self._books.running() and self._books.job
            else None,
            # MAIA-1B D: a Maia model being downloaded (never with Maia's switch off: nothing starts one)
            "maia": dict(self._maia_dl.job) if self._maia_dl is not None and self._maia_dl.running() and self._maia_dl.job
            else None,
        }

"""Check my line (CHECK-1 B; CHECK.md): the checker's worker, its RPC methods, and the kept checks.

Part of the sidecar: sidecar/main.py dispatches to it. The checker (`zugzwang/core/line_check.py`) runs on a thread and
an engine of its own ("Line-check engine", opened on first use with the analysis engines' configuration): Review's live
engine streams the position's lines up to depth 24 without pause, and a check sharing it would either stop those lines
or wait behind them; the label worker's engine is busy with every dragged move. So a check, like a label line, never
delays the live lines. A newer check supersedes an older one (between two searches); "Let them answer" goes first.

Each finished check is kept on this computer (`line_checks`, schema v34): never sent anywhere (Friends, shared PGNs,
reports and uploads read none of it), and Settings' data section can delete them all.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone

from features import common
from features.engine import _analysis_engine_starter

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it)
logger = logging.getLogger("__main__")

DEFERRED: frozenset = frozenset()

#: Check my line's RPC methods: each answers "not available" where it is off (config.LINE_CHECK_ENABLED False; on in every
#: build since FIX-2 C, off in packaged builds before it, CHECK-2 B; sidecar/main.py's dispatch)
LINE_CHECK_METHODS: frozenset = frozenset({"check_line", "check_answer", "check_cancel", "line_checks_status",
                                           "line_checks_delete"})
#: what each of them answers there
NOT_AVAILABLE = "Check my line is not available in this build of Zugzwang."

#: the engine is closed after this many seconds without a check (it is reopened on the next)
IDLE_S = 300.0


def _stable_engine_starter():
    """CHECK-2: setting B's engine, as the analysis engines are opened, with line_check.STABLE_HASH_MB of hash."""
    start = _analysis_engine_starter("Line-check engine (setting B)")

    def go():
        from zugzwang.core import line_check as LC
        eng = start()
        eng.configure({"Hash": LC.STABLE_HASH_MB})
        return eng
    return go


class LineCheckRunner:
    """One thread, one engine. `check(...)` and `answer(...)` return a token; the result arrives as a `line_checked`
    or `line_answer` event carrying it. A newer check supersedes the one before (it stops between two searches)."""

    def __init__(self, engine_starter=None, emit=common._emit, on_done=None, engine_starter_b=None) -> None:
        self._start_engine = engine_starter or _analysis_engine_starter("Line-check engine")
        # CHECK-2 S1/S3: setting B's engine (its own hash), opened only when line_check.TWO_SEARCHES is on
        self._start_engine_b = engine_starter_b or _stable_engine_starter()
        self._engine_b = None
        self._emit = emit
        self._on_done = on_done or (lambda _job, _result: None)
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._check: dict | None = None
        self._answer: dict | None = None
        self._generation = 0
        self._engine = None
        self._thread: threading.Thread | None = None
        self._quit = False
        self.busy = False

    def _ensure_thread(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="line-check", daemon=True)
            self._thread.start()

    def check(self, job: dict) -> int:
        with self._cond:
            self._generation += 1
            job["token"] = self._generation
            self._check = job
            self._ensure_thread()
            self._cond.notify_all()
            return job["token"]

    def answer(self, job: dict) -> int:
        with self._cond:
            self._generation += 1
            job["token"] = self._generation
            self._answer = job
            self._ensure_thread()
            self._cond.notify_all()
            return job["token"]

    def cancel(self) -> None:
        with self._cond:
            self._generation += 1
            self._check = None
            self._answer = None

    def shutdown(self) -> None:
        with self._cond:
            self._quit = True
            self._cond.notify_all()

    def _engine_now(self):
        if self._engine is None:
            self._engine = self._start_engine()
        return self._engine

    def _engine_b_now(self):
        if self._engine_b is None:
            self._engine_b = self._start_engine_b()
        return self._engine_b

    def _bury(self) -> None:
        for name in ("_engine", "_engine_b"):
            eng = getattr(self, name)
            if eng is not None:
                try:
                    eng.quit()
                except Exception:
                    pass
                setattr(self, name, None)

    def _run(self) -> None:
        from zugzwang.core import line_check as LC
        while True:
            with self._cond:
                if not self._quit and self._check is None and self._answer is None:
                    self._cond.wait(timeout=IDLE_S)
                    if not self._quit and self._check is None and self._answer is None:
                        self._bury()
                        continue
                if self._quit:
                    break
                job, kind = (self._answer, "answer") if self._answer is not None else (self._check, "check")
                if kind == "answer":
                    self._answer = None
                else:
                    self._check = None
                self.busy = True
            try:
                search = LC.engine_search(self._engine_now())
                if kind == "answer":
                    out = LC.best_reply(search, job["fen"])
                    maia = job.get("maia")
                    out["maia"] = maia(job["fen"]) if maia is not None else None
                    self._emit("line_answer", {"token": job["token"], **out})
                else:
                    token = job["token"]
                    # CHECK-2: setting B's search when the kept reading searches twice (S1, S3)
                    search_b = LC.engine_search(self._engine_b_now()) if LC.TWO_SEARCHES else None
                    res = LC.check_line(search, job["startFen"], job["moves"], job["expect"], maia=job.get("maiaLine"),
                                        ratings=job.get("ratings") or (None, None),
                                        is_cancelled=lambda: self._newer(token), search_b=search_b)
                    if res is None or self._newer(token):
                        continue
                    res["token"] = token
                    self._emit("line_checked", res)
                    self._on_done(job, res)
            except Exception as exc:
                logger.exception("Check my line: the %s failed", kind)
                self._bury()
                self._emit("line_checked" if kind == "check" else "line_answer",
                           {"token": job["token"], "error": str(exc)})
            finally:
                with self._lock:
                    self.busy = False
        self._bury()

    def _newer(self, token: int) -> bool:
        with self._lock:
            return self._quit or (self._check is not None and self._check["token"] > token)


class CheckMixin:
    """Check my line: Server's methods for it, mixed into sidecar/main.py's Server."""

    _line_check: LineCheckRunner | None = None

    def _line_checker(self) -> LineCheckRunner:
        if self._line_check is None:
            self._line_check = LineCheckRunner(on_done=lambda job, res: self.post_call(lambda: self._keep_check(job, res)))
        return self._line_check

    # ── their level ──

    def _check_ratings(self, screen: str, game_id: int | None) -> tuple[int | None, int | None]:
        """(White's, Black's) rating on Maia's scale (Lichess's): Review, the game's own ratings (a Chess.com rating
        converted at the game's speed); Analysis, the user's rating as Analysis's labels read it, converted alike."""
        from zugzwang.core.explorer import chesscom_to_lichess

        def to_maia(rating: int | None, platform: str | None, speed: str | None) -> int | None:
            if rating is None:
                return None
            if platform == "chesscom":
                li, _w = chesscom_to_lichess(int(rating), speed if speed in ("bullet", "blitz", "rapid", "classical")
                                             else "blitz")
                return int(li) if li else None
            return int(rating)

        if screen == "review" and game_id is not None and self._db is not None:
            from zugzwang.core import labelling
            from zugzwang.core.db.model import speed_from_pgn
            g = self._db._conn.execute("SELECT source, pgn FROM games WHERE id=?", (int(game_id),)).fetchone()
            if g is None:
                return (None, None)
            r = labelling.game_ratings(g[0], g[1]) or (None, None)
            try:
                speed = speed_from_pgn(g[1])
            except Exception:
                speed = None
            plat = "chesscom" if g[0] == "chesscom" else ("lichess" if g[0] == "lichess" else None)
            return (to_maia(r[0], plat, speed), to_maia(r[1], plat, speed))
        if self._db_path is None:
            return (None, None)
        try:
            from zugzwang.core.explorer import user_ratings
            rows = user_ratings(self._db_path)
        except Exception:
            logger.exception("Check my line: the user's rating")
            return (None, None)
        best = max(rows, key=lambda r: r.get("games", 0) or 0, default=None)
        if not best or not best.get("rating"):
            return (None, None)
        r = to_maia(int(best["rating"]), best.get("platform"), best.get("speed"))
        return (r, r)

    def _check_maia(self):
        """Maia's callable for the checker, or None (Maia off, unavailable or not downloaded: the sentence is left
        out, never guessed)."""
        try:
            from zugzwang import maia
            if not maia.enabled() or not maia.availability()["available"]:
                return None
            from zugzwang.maia import models
            mid = models.playing_id()
            if mid is None:
                return None
            rt = self._maia_runtime()
        except Exception:
            return None

        def predict(start_fen, moves, plies, white_elo, black_elo):
            return rt.predict_sync(timeout=60.0, model=mid, start_fen=start_fen, moves=moves, plies=plies,
                                   white_elo=white_elo, black_elo=black_elo, top=None)
        return predict

    # ── the RPC methods ──

    def rpc_check_line(self, startFen: str, moves: list, expect: str, note: str = "", screen: str = "review",
                       gameId: int | None = None, ply: int | None = None) -> dict:
        """Check the line *moves* (UCI) from *startFen* against *expect* ("material", "mate", "better", "unsure").
        Returns {token}; the verdict arrives as a `line_checked` event (core/line_check.check_line's result, or
        {token, error}). The check is kept on this computer (`line_checks`) with the optional *note*."""
        from zugzwang.core import line_check as LC
        LC.parse_line(startFen, [str(m) for m in moves])           # an illegal move or position raises here
        if expect not in LC.EXPECTS:
            raise ValueError(f"unknown expectation {expect!r}")
        screen = "review" if screen == "review" else "analysis"
        ratings = self._check_ratings(screen, gameId)
        job = {"startFen": startFen, "moves": [str(m) for m in moves], "expect": expect,
               "note": (note or "").strip()[:2000], "screen": screen,
               "gameId": int(gameId) if gameId is not None else None, "ply": int(ply) if ply is not None else None,
               "ratings": ratings, "maiaLine": self._check_maia()}
        return {"token": self._line_checker().check(job)}

    def rpc_check_answer(self, fen: str, screen: str = "review", gameId: int | None = None) -> dict:
        """"Let them answer": their best defence at *fen* (Stockfish 18, depth 14) and what most players at their level
        play there (Maia; None when Maia is off or not downloaded). Returns {token}; the answer arrives as a
        `line_answer` event {token, fen, move, san, pv, maia: {move, san, p} | None}."""
        import chess

        from zugzwang.core.positions import legal_board
        board = legal_board(fen)
        ratings = self._check_ratings("review" if screen == "review" else "analysis", gameId)
        predict = self._check_maia()
        maia = None
        if predict is not None and all(ratings):
            def maia(f, _p=predict, _r=ratings, _b=board):
                try:
                    rows = _p(f, [], None, int(_r[0]), int(_r[1]))
                    top = rows[0]["moves"][0] if rows and rows[0].get("moves") else None
                    if not top:
                        return None
                    mv = chess.Move.from_uci(top[0])
                    return {"move": top[0], "san": _b.san(mv), "p": round(float(top[1]), 4)}
                except Exception:
                    logger.exception("Check my line: Maia's reply")
                    return None
        return {"token": self._line_checker().answer({"fen": board.fen(), "maia": maia})}

    def rpc_check_cancel(self) -> dict:
        if self._line_check is not None:
            self._line_check.cancel()
        return {"ok": True}

    def _keep_check(self, job: dict, res: dict) -> None:
        """On the app thread: the finished check into `line_checks` (this computer only)."""
        if self._db is None:
            return
        try:
            self._db.save_line_check(
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"), screen=job["screen"],
                game_id=job.get("gameId"), ply=job.get("ply"), start_fen=job["startFen"], moves=job["moves"],
                expect=job["expect"], note=job.get("note") or None, verdict=res.get("verdict"),
                result=json.dumps({k: res.get(k) for k in ("verdict", "title", "sentences", "rows", "at")}))
        except Exception:
            logger.exception("Check my line: keeping the check")

    def rpc_line_checks_status(self) -> dict:
        """How many checks are kept (Settings' data section)."""
        return {"count": self._db.count_line_checks() if self._db is not None else 0}

    def rpc_line_checks_delete(self) -> dict:
        """Delete every kept check (Settings' "Delete all", after it asks)."""
        n = self._db.delete_line_checks() if self._db is not None else 0
        return {"deleted": n}

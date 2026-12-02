"""The analysis board's live engine lines (ANALYSIS-1 C; DESIGN.md ANALYSIS-1 ruling 3): lines that deepen as the engine
searches, until paused or until the maximum depth set in Settings.

One worker thread and one engine of its own (opened on first use with the bulk engines' configuration, so a search here
never waits behind Review's FEN path or a game analysis). A new position supersedes the one in flight; `stop` pauses.
Each completed depth is reported through `emit` as an `analysis_live` event: the FEN, the depth, up to three lines
(cp / mate from the side to move's view, the principal variation in UCI and SAN, six half-moves), `final` when the
maximum depth is reached. Depths below `MIN_REPORT_DEPTH` are not reported (their lines flicker).
"""
from __future__ import annotations

import logging
import threading
from typing import Callable

import chess
import chess.engine

logger = logging.getLogger(__name__)

MIN_REPORT_DEPTH = 8
#: the depth the labels read (ANALYSIS_STANDARD_DEPTH); this search's answer there is kept for them (ANALYSIS-2 C)
LABEL_DEPTH = 14
MULTIPV = 3
PV_LEN = 6


def _line(board: chess.Board, info: dict) -> dict | None:
    pv = info.get("pv") or []
    if not pv:
        return None
    score = info.get("score")
    pov = score.pov(board.turn) if score is not None else None
    cp = pov.score() if pov is not None and not pov.is_mate() else None
    mate = pov.mate() if pov is not None and pov.is_mate() else None
    uci, san = [], []
    probe = board.copy()
    for mv in pv[:PV_LEN]:
        try:
            san.append(probe.san(mv))
        except Exception:
            break
        uci.append(mv.uci())
        probe.push(mv)
    return {"cp": cp, "mate": mate, "uci": uci, "san": san}


class LiveStream:
    def __init__(self, engine_starter: Callable[[], chess.engine.SimpleEngine],
                 emit: Callable[[str, dict], None], live14=None) -> None:
        self._start_engine = engine_starter
        self._emit = emit
        # ANALYSIS-2 C: the depth-14 answers the labels take (label_runner.Live14), and brilliant's depth-22 checks,
        # run on this engine only while it has no live search to do
        self._live14 = live14
        from zugzwang.core.label_runner import Background
        self.bg = Background()
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._gen = 0
        self._job: tuple[int, str, int] | None = None
        self._quit = False
        self._thread: threading.Thread | None = None
        self._searching = False         # OPEN-6 D4: a live search is running (the trainer's background check yields)

    def request(self, fen: str, max_depth: int) -> int:
        """Search *fen* to *max_depth*, superseding what is in flight. Returns the request's generation."""
        chess.Board(fen)            # a malformed FEN raises here, before the thread sees it
        with self._lock:
            self._gen += 1
            self._job = (self._gen, fen, max(MIN_REPORT_DEPTH, int(max_depth)))
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="analysis-live", daemon=True)
                self._thread.start()
        self._wake.set()
        return self._gen

    def stop(self) -> None:
        """Pause: the search in flight stops; nothing more is reported for it."""
        with self._lock:
            self._gen += 1
            self._job = None

    def background(self, fn) -> None:
        """A brilliant check (label_runner), run while no live search waits."""
        self.bg.submit(fn)
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="analysis-live", daemon=True)
                self._thread.start()

    def _bg_busy(self) -> bool:
        with self._lock:
            return self._quit or self._job is not None

    def busy(self) -> bool:
        """A live search is asked for or running (OPEN-6 D4: what the trainer's background check yields to)."""
        with self._lock:
            return self._job is not None or self._searching

    def shutdown(self) -> None:
        with self._lock:
            self._quit = True
            self._gen += 1
        self._wake.set()

    def _superseded(self, gen: int) -> bool:
        with self._lock:
            return self._quit or gen != self._gen

    def _run(self) -> None:
        while True:
            if not self._bg_busy() and self.bg.pending():
                try:
                    if self._engine is None:
                        self._engine = self._start_engine()
                    self.bg.run_one(self._engine, self._bg_busy)
                except Exception:
                    logger.exception("a brilliant check on the analysis board's engine failed")
                    self._bury()
                continue
            self._wake.wait(0.2)
            if not self._wake.is_set():
                continue
            with self._lock:
                self._wake.clear()
                if self._quit:
                    break
                job, self._job = self._job, None
            if job is None:
                continue
            try:
                self._search(*job)
            except Exception as exc:
                logger.exception("analysis-board search failed")
                self._bury()
                self._emit("analysis_live", {"fen": job[1], "error": str(exc)})
        self._bury()

    def _bury(self) -> None:
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None

    def _search(self, gen: int, fen: str, max_depth: int) -> None:
        board = chess.Board(fen)
        if board.is_game_over():
            return
        with self._lock:
            self._searching = True
        try:
            if self._engine is None:
                self._engine = self._start_engine()
            want = min(MULTIPV, board.legal_moves.count())
            reported = 0
            if self._live14 is not None:
                self._live14.searching(fen)
            try:
                self._stream(gen, fen, board, max_depth, want, reported)
            finally:
                if self._live14 is not None:
                    self._live14.searching(None)
        finally:
            with self._lock:
                self._searching = False

    def _stream(self, gen: int, fen: str, board: chess.Board, max_depth: int, want: int, reported: int) -> None:
        kept14 = False
        with self._engine.analysis(board, chess.engine.Limit(depth=max_depth), multipv=want) as stream:
            for _info in stream:
                if self._superseded(gen):
                    stream.stop()
                    return
                infos = [i for i in stream.multipv if i.get("pv")]
                if len(infos) < want:
                    continue
                depth = min(int(i.get("depth") or 0) for i in infos)
                if (not kept14 and self._live14 is not None
                        and all(int(i.get("depth") or 0) == LABEL_DEPTH for i in infos)):
                    # every line at depth 14: the labels' search of this position (ANALYSIS-2 C)
                    from zugzwang.core.analysis import _lines_from_info
                    self._live14.put(fen, _lines_from_info(infos, board))
                    kept14 = True
                if depth <= reported or depth < MIN_REPORT_DEPTH:
                    continue
                reported = depth
                self._report(board, fen, infos, depth, final=False)
            if self._superseded(gen):
                return
            infos = [i for i in stream.multipv if i.get("pv")]
        if infos:
            self._report(board, fen, infos, max(reported, min(int(i.get("depth") or 0) for i in infos)), final=True)

    def _report(self, board: chess.Board, fen: str, infos: list, depth: int, final: bool) -> None:
        lines = [ln for ln in (_line(board, i) for i in infos) if ln is not None]
        top = lines[0] if lines else None
        self._emit("analysis_live", {
            "fen": fen, "depth": depth, "final": final, "lines": lines,
            "bestUci": top["uci"][0] if top and top["uci"] else None,
            "cp": top["cp"] if top else None, "mate": top["mate"] if top else None})

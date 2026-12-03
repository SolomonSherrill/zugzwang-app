"""The engines' shared pieces: the core budget every bulk engine asks, how a bulk engine is opened, and the message
when one dies.

Part of the sidecar: sidecar/main.py dispatches to it (CLEAN-1 C moved this code here unchanged).
"""
from __future__ import annotations

import logging
import threading

import chess.pgn

import zugzwang.config as C
from zugzwang.core.analysis import configure_engine_for_analysis
from zugzwang.core.engine_locator import find_stockfish, popen_engine

#: the sidecar's one logger, named as main.py's ("__main__" when the app runs it): the log reads as before
logger = logging.getLogger("__main__")

def _analysis_engine_starter(label: str):
    """How every bulk engine is opened — and reopened after a death, so a respawned
    engine has exactly the configuration of the one it replaces."""
    def start() -> chess.engine.SimpleEngine:
        path = find_stockfish()
        if path is None:
            raise RuntimeError("Stockfish not found — cannot run analysis.")
        engine = popen_engine(path)
        configure_engine_for_analysis(engine)
        logger.info("%s started: %s", label, path)
        return engine
    return start


def _move_label(fen: str) -> str:
    """'23.' or '23...' — the move a ply's position is waiting for."""
    board = chess.Board(fen)
    return f"{board.fullmove_number}{'.' if board.turn == chess.WHITE else '...'}"


def _death_message(fen: str, exc: BaseException) -> str:
    if getattr(exc, "poison", False):
        return (f"The engine crashed twice on the position before {_move_label(fen)}, "
                "so this game was skipped.")
    return f"The engine stopped and could not be restarted ({exc})."


class EngineBudget:
    """How many single-threaded engines bulk analysis may run at once (ENG-ALLOC,
    ENGINE-BUDGET-M4B).

    Two numbers. With an interactive screen open, the budget is `ENGINE_BUDGET_CORES`,
    the performance cores, and interactive engines are reserved from it first: live
    play while the Play screen is showing, the FEN path while Review or a puzzle is. A
    running Re-analyse takes a slot too. Bulk sync gets what is left, and never fewer
    than one engine, so a sync always makes progress. With **no** interactive screen
    open, bulk may use up to `ENGINE_BUDGET_IDLE_CEILING` engines (8 on the 10-core M4),
    less any running Re-analyse.

    On the M4 (4 performance cores): sync runs two engines while the user reviews a
    game with a Re-analyse running, three on Play or Review alone, eight otherwise.
    The screen comes from the frontend (`set_active_screen`); the sidecar cannot see
    it, and an engine that is merely *started* is no evidence anyone is using it. A
    worker already in a game finishes it, so after switching to Play the extra engines
    stop at their next game boundary, not at once.
    """

    PLAY_SCREENS = frozenset({"play"})
    # ANALYSIS-1: the analysis board searches live too (its own engine, core/live_stream.py)
    FEN_SCREENS = frozenset({"review", "puzzles", "analysis"})

    def __init__(self, cores: int = C.ENGINE_BUDGET_CORES,
                 idle_ceiling: int = C.ENGINE_BUDGET_IDLE_CEILING) -> None:
        self._cores = max(1, cores)
        self._ceiling = max(self._cores, idle_ceiling)
        self._screen: str | None = None
        self._reanalysing = 0
        self._labelling = 0
        self._lock = threading.Lock()

    def labelling(self, busy: bool) -> None:
        """ANALYSIS-2 C: the label engine (dragged moves, Analysis's moves) takes a slot while it searches."""
        with self._lock:
            self._labelling = max(0, self._labelling + (1 if busy else -1))

    def set_screen(self, screen: str | None) -> None:
        with self._lock:
            self._screen = screen

    def reanalysis(self, running: bool) -> None:
        with self._lock:
            self._reanalysing = max(0, self._reanalysing + (1 if running else -1))

    def _interactive(self) -> bool:
        return self._screen in self.PLAY_SCREENS or self._screen in self.FEN_SCREENS

    def screen_name(self) -> str | None:
        """The interactive screen open, as the activity line names it (BOARD-2 E1), or None."""
        with self._lock:
            s = self._screen
        return ({"play": "Play", "review": "Review", "puzzles": "Puzzles", "analysis": "Analysis"}.get(s or "")
                if self._interactive() else None)

    def reserved(self) -> int:
        with self._lock:
            return (
                (self._screen in self.PLAY_SCREENS)
                + (self._screen in self.FEN_SCREENS)
                + self._reanalysing
                + self._labelling
            )

    def bulk_slots(self) -> int:
        with self._lock:
            interactive = self._interactive()
        if not interactive:
            return max(1, self._ceiling - self.reserved())
        return max(1, self._cores - self.reserved())

    @property
    def cores(self) -> int:
        return self._cores

    @property
    def ceiling(self) -> int:
        """The most engines bulk can ever run: how many workers a sync starts."""
        return self._ceiling

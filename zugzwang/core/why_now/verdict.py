"""WHY-NOW W3 (moved from `tools/whynow/test.py`, WHY-NOW-2 Y2): the move tried in the position before the opponent's last move.

P_now is the board before his move; P_before the board before their move with the move given to him (a null move, the en passant square
cleared): their move taken back. The searches are the caller's (`search(board, move=None) -> {"cp", "mate", "pv"}`, the side to move's
view; the study and the app search at depth 14, one thread, 16 MB). Round 2's rules: "now" holds only where the move itself scores worse
before their move.
"""
from __future__ import annotations

from typing import Callable

import chess

from zugzwang.core.classification import WPL_GOOD, WPL_INACCURACY, win_prob

Search = Callable[..., dict]


def pawns(s: dict) -> float | None:
    if s["mate"] is not None:
        return float("inf") if s["mate"] > 0 else float("-inf")
    return None if s["cp"] is None else s["cp"] / 100.0


def wp(s: dict) -> float:
    return win_prob(s["cp"], s["mate"])


def pair(search: Search, board: chess.Board, m: chess.Move) -> tuple[dict, dict]:
    """The best move's search and *m*'s (one search when the best move is m)."""
    best = search(board)
    mm = best if best["pv"] and best["pv"][0] == m.uci() else search(board, m)
    return best, mm


def verdict(loss_before: float, loss_now: float, mate_now: bool, mate_before: bool, gain_now: int, gain_before: int,
            wp_now: float | None = None, wp_before: float | None = None) -> str:
    """W3 with round 2's fix 1, for a move legal in P_before: "fails", "less" or "already"."""
    if wp_now is not None and wp_before is not None and wp_before >= wp_now - WPL_GOOD:
        return "already"
    if mate_before:
        gain_now = gain_before
    d = loss_before - loss_now
    if loss_before > WPL_INACCURACY and d > WPL_GOOD:
        return "fails"
    if d > WPL_GOOD or (mate_now and not mate_before) or gain_now - gain_before >= 2:
        return "less"
    return "already"


def null_board(prev_fen: str) -> chess.Board | None:
    """P_before: the board before their move with the move given to him; None when not valid (the opponent in check)."""
    b = chess.Board(prev_fen)
    if b.is_check():
        return None
    b.push(chess.Move.null())
    b = chess.Board(b.fen())
    b.ep_square = None
    return b if b.is_valid() else None


def test(p_now: chess.Board, m: chess.Move, prev_fen: str, search: Search) -> dict:
    """W3: {"verdict": illegal / fails / less / already / untestable, "now": {best, m}, "before": {...}, ...}."""
    from zugzwang.core.cost import events1 as EV1

    from . import tactic as TC
    out: dict = {}
    x = p_now.turn
    pb = null_board(prev_fen)
    if pb is None:
        out["verdict"] = "untestable"
        out["why"] = "the opponent in check before their move"
        return out
    if m not in pb.legal_moves:
        bn, mn = pair(search, p_now, m)
        out.update({"verdict": "illegal", "now": {"best": bn, "m": mn}, "before": {"fen": pb.fen()}})
        return out
    bn, mn = pair(search, p_now, m)
    bb, mb = pair(search, pb, m)
    loss_now = max(0.0, wp(bn) - wp(mn))
    loss_before = max(0.0, wp(bb) - wp(mb))
    ln = EV1.make_line(p_now.fen(), mn["pv"], x)
    lb = EV1.make_line(pb.fen(), mb["pv"], x)
    g_now, _ = TC.best_gain(ln, pawns(mn))
    g_before, _ = TC.best_gain(lb, pawns(mb))
    mate_now = mn["mate"] is not None and mn["mate"] > 0
    mate_before = mb["mate"] is not None and mb["mate"] > 0
    out.update({"now": {"best": bn, "m": mn}, "before": {"best": bb, "m": mb, "fen": pb.fen()},
                "loss_now": round(loss_now, 4), "loss_before": round(loss_before, 4), "gain_now": g_now,
                "gain_before": g_before, "mate_now": mate_now, "mate_before": mate_before,
                "verdict": verdict(loss_before, loss_now, mate_now, mate_before, g_now, g_before, wp(mn), wp(mb))})
    return out

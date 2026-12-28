"""CHAIN-1 G: the chain's sentence in the app (EXPLANATIONS.md "CHAIN-1"). On in every build since SHIP-3: config.CHAIN.

Its place in the order: today's card, then the move's cost, then this. `read` gives an item only where there is no card, and the cost's runner
(sidecar/features/cost.py) asks for it only where the cost says nothing either, so one capture never has two sentences.
"""
from __future__ import annotations

import chess

from zugzwang import config as C
from zugzwang.core.chain import item as IT

LABELS = frozenset({"mistake", "blunder"})


def read(by_ply: dict, ply: int, final_lines: list | None, side: str | None, card: str | None) -> dict | None:
    """The stored move at *ply* as an item with something to prove, or None: the switch off, a card, not his move, not a mistake, no tactic on its lines."""
    m = by_ply.get(ply)
    if not C.CHAIN or card or m is None or m.is_book or not m.played_uci or m.classification not in LABELS:
        return None
    if side != ("white" if chess.Board(m.fen_before).turn else "black"):
        return None
    it = item(by_ply, ply, final_lines)
    return it if IT.drafts(it) else None


def item(by_ply: dict, ply: int, final_lines: list | None) -> dict:
    from zugzwang.core.move_effects.line import stored_after
    m, prev, nxt, own = by_ply[ply], by_ply.get(ply - 1), by_ply.get(ply + 1), by_ply.get(ply + 2)
    return {"fen": m.fen_before, "uci": m.played_uci, "best": m.best_uci, "pv": (m.pv_uci or "").split(), "after": list(stored_after(by_ply, ply, final_lines) or []),
            "sb": [m.score_before_cp, m.score_before_mate], "sa": [m.score_after_cp, m.score_after_mate], "prev": [prev.fen_before, prev.played_uci] if prev else None,
            "reply": nxt.played_uci if nxt else None, "reply_label": nxt.classification if nxt else None, "reply_best": nxt.best_uci if nxt else None,
            "next": own.played_uci if own else None}


def texts(it: dict, many, test) -> dict | None:
    """The sentence as the cost's texts go to the frontend (`features.cost.present`), or None where nothing holds."""
    out = IT.judge(it, many, test)
    if "sentence" not in out:
        return None
    return {"sentence": out["sentence"], "line": None, "lineBody": None, "form": f"chain {out['span']} {out['kind']}", "marks": out["marks"], "instead": False}

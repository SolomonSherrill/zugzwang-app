"""WHY-NOW-2 E (EXPLANATIONS.md "WHY-NOW-2", Y1 and Y7): one move's item from the stored rows, as the population reads it
(`tools/whynow2/population.py`; checked equal on the copy by `tools/whynow2/app_check.py`): his good move (G: labelled best, excellent,
great or brilliant) or his missed chance (C: after their mistake or blunder, his move an inaccuracy, miss, mistake or blunder, the stored
best line read), with the stored line, the tactic that wins on it, his stored score and the stored mate (`run.stored_mate`). No engine.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV1

from . import run as RUN
from . import tactic as TC

GOOD = frozenset({"best", "excellent", "great", "brilliant"})
MISTAKES = frozenset({"mistake", "blunder"})
BAD = frozenset({"inaccuracy", "miss", "mistake", "blunder"})


def his_pawns(cp, mate) -> float | None:
    """His score in pawns (the stored rows are the mover's view); a mate +-inf."""
    if mate is not None:
        return float("inf") if mate > 0 else float("-inf")
    return None if cp is None else cp / 100.0


def kind_of(row, prev) -> str | None:
    """G, C or None for a move of his (the population's rule; a move is never both)."""
    if row.classification in GOOD:
        return "G"
    if prev is not None and prev.classification in MISTAKES and row.classification in BAD:
        return "C"
    return None


def after_line(by_ply: dict, ply: int, final_lines: list | None) -> list[str]:
    """The stored line after his played move: ply N+1's stored line, the final position's on the game's last ply."""
    nxt = by_ply.get(ply + 1)
    if nxt is not None:
        return (nxt.pv_uci or "").split()
    if final_lines:
        u = final_lines[0].get("uci")
        return list(u) if isinstance(u, list) else (u.split() if u else [])
    return []


def read_item(by_ply: dict, ply: int, final_lines: list | None, side: str | None, kinds: frozenset) -> dict | None:
    """The item for his move at *ply*, or None: not his move, a book move, no move before it, a kind not in *kinds*, no stored line,
    no tactic that wins on it."""
    m = by_ply.get(ply)
    if m is None or m.is_book or not m.played_uci or side not in ("white", "black"):
        return None
    want = chess.WHITE if side == "white" else chess.BLACK
    if chess.Board(m.fen_before).turn != want:
        return None
    prev = by_ply.get(ply - 1)
    kind = kind_of(m, prev)
    if kind is None or kind not in kinds or prev is None or not prev.played_uci:
        return None
    if kind == "G":
        ucis = [m.played_uci, *after_line(by_ply, ply, final_lines)]
        sc = his_pawns(m.score_after_cp, m.score_after_mate)
        uci = m.played_uci
    else:
        pv = (m.pv_uci or "").split()
        if not pv or pv[0] != m.best_uci or m.best_uci == m.played_uci:
            return None
        ucis, uci = pv, m.best_uci
        sc = his_pawns(m.score_before_cp, m.score_before_mate)
    line = EV1.make_line(m.fen_before, ucis, want)
    t, g = TC.winning(line, sc)
    if t is None:
        return None
    after = chess.Board(m.fen_before)
    after.push(chess.Move.from_uci(uci))
    mate = m.score_after_mate if kind == "G" else m.score_before_mate
    return {"kind": kind, "ply": ply, "fen": m.fen_before, "uci": uci, "played": m.played_uci, "label": m.classification,
            "prev_fen": prev.fen_before, "prev_uci": prev.played_uci, "prev_label": prev.classification,
            "line": [mv.uci() for mv in line.moves], "tactic": TC.to_json(t), "gain": g,
            "sc": None if sc is None else (sc if abs(sc) != float("inf") else (1e9 if sc > 0 else -1e9)),
            "after": after_line(by_ply, ply, final_lines) if kind == "C" else None,
            "stored_mate": RUN.stored_mate(kind, mate, after.is_checkmate())}

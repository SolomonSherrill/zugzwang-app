"""CAUSE-0 U5, U7a: the legal edits of the board after the move, and which of the listed changes each undoes. No engine.

Classes: A the moved man on another square its own quiet move could have reached; B one more quiet move of another M man; C one O man taken one
quiet step back; T a free move for M after r1 and M's answer (tempo); S the other side to move after r1 (opposition). Class R (a castling right given
back) never came up: a right is lost only by moving the king or rook, and then it cannot be given back without the edit that is the pass.
"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from zugzwang.positional.context import see  # noqa: E402

EACH, PLACEBOS = 2, 6


def wins(b: chess.Board) -> set[tuple]:
    """(side, square) of every man that can be taken for a point or more, each side put on move."""
    out = set()
    for c in (True, False):
        t = CH.turned(b, c)
        out |= {(c, m.to_square) for m in t.generate_legal_captures() if see(t, m) >= 1}
    return out


def fine(e: chess.Board, base: set[tuple], o: bool) -> bool:
    """Valid, nobody in check (either side put on move), no man newly to be won."""
    return e.is_valid() and not e.is_check() and not CH.turned(e, not o).is_check() and wins(e) <= base


def fresh(b: chess.Board, o: bool) -> chess.Board:
    e = b.copy(stack=False)
    e.turn, e.ep_square, e.halfmove_clock = o, None, 0
    return e


def quiet(b: chess.Board, m: chess.Move) -> bool:
    return not b.is_capture(m) and not m.promotion


def pool(p0: chess.Board, u: chess.Move, best: chess.Move) -> list[dict]:
    """Every edit: {"cls", "from", "to", "b": the board, O to move}."""
    c, o = p0.turn, not p0.turn
    bp, bb = CH.after(p0, u), CH.after(p0, best)
    base, same = wins(bp), {bp.board_fen(), bb.board_fen(), p0.board_fen()}
    out = []

    def add(cls: str, f: int, t: int, b: chess.Board) -> None:
        e = fresh(b, o)
        if e.board_fen() not in same and fine(e, base, o):
            same.add(e.board_fen())
            out.append({"cls": cls, "from": f, "to": t, "b": e})

    if not p0.is_castling(u):
        for m in p0.generate_legal_moves(chess.BB_SQUARES[u.from_square]):
            if quiet(p0, m) and not p0.is_castling(m):
                add("A", u.to_square, m.to_square, CH.after(p0, m))
    t = CH.turned(bp, c)
    for m in t.legal_moves:
        if m.from_square == u.to_square or not quiet(t, m) or t.piece_type_at(m.from_square) == chess.PAWN and abs(m.to_square - m.from_square) != 8:
            continue
        add("B", m.from_square, m.to_square, CH.after(t, m))
    for s in chess.scan_forward(bp.occupied_co[o]):
        pc = bp.piece_at(s)
        if pc.piece_type == chess.PAWN:
            d = -8 if o else 8
            back = [s + d] if 0 <= s + d < 64 and chess.square_rank(s + d) not in (0, 7) and bp.piece_at(s + d) is None else []
        else:
            back = [q for q in chess.scan_forward(bp.attacks_mask(s) & ~bp.occupied)]
        for q in back:
            e = bp.copy(stack=False)
            e.remove_piece_at(s)
            e.set_piece_at(q, pc)
            if pc.piece_type in (chess.KING, chess.ROOK):
                e.castling_rights = e.clean_castling_rights()
            add("C", s, q, e)
    return out


def squares_touched(bp: chess.Board, e: chess.Board) -> int:
    """The squares where the number of either side's guards differs."""
    n = 0
    for s in chess.SQUARES:
        for c in (True, False):
            n += chess.popcount(bp.attackers_mask(c, s)) != chess.popcount(e.attackers_mask(c, s))
    return n


def plan(p0: chess.Board, u: chess.Move, best: chess.Move, ats: list[dict], line: list[str], ident: str) -> tuple[list[dict], dict[str, list[dict]]]:
    """For each atom its edits, and per class the placebo edits. Each edit: {"cls", "from", "to", "fen", "squares", "atoms": how many of the listed
    changes it undoes}. The edit that touches the least comes first."""
    bp = CH.after(p0, u)
    es = pool(p0, u, best)
    for e in es:
        e["undoes"] = [i for i, t in enumerate(ats) if CH.gone(t, p0, u, e["b"], line)]
        e["squares"] = squares_touched(bp, e["b"])
        e["h"] = C.sha(f"cause0-edit:{ident}:{e['cls']}{e['from']}-{e['to']}")

    def slim(e: dict) -> dict:
        return {"cls": e["cls"], "from": e["from"], "to": e["to"], "fen": e["b"].fen(), "squares": e["squares"], "atoms": len(e["undoes"])}

    got = []
    for i, t in enumerate(ats):
        mine = sorted((e for e in es if i in e["undoes"]), key=lambda e: (len(e["undoes"]), e["squares"], e["h"]))
        got.append({"n": len(mine), "edits": [slim(e) for e in mine[:EACH]]})
    placebo = {}
    for cls in "ABC":
        q = sorted((e for e in es if e["cls"] == cls and not e["undoes"]), key=lambda e: e["h"])
        placebo[cls] = [slim(e) for e in q[:PLACEBOS]]
    return got, placebo

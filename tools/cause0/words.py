"""CAUSE-0 C, D: a change in plain words. No engine. reason(...) is a whole true sentence about the move ("It ..."), used on his page;
clause(...) is what the move did, used after the move's name in D's sentence."""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from zugzwang.core.why_now.change import direction  # noqa: E402

NAME = {i: chess.PIECE_NAMES[i] for i in range(1, 7)}
SQ = chess.square_name


# one wording for every reply that hits something: "allows" was wrong where the hit was there before the move, "does nothing about" where the move
# took a guard away (check-C.md, rounds 2 and 3); this is true in both
LEAVES = "leaves them"


def foils(p0: chess.Board, u: chess.Move, line: list[str], taken: set[int]) -> list[tuple[int, str]]:
    """Other replies that would hit a man of his, in the same words as a tempo's or a break's: without them the form gives the pick away."""
    bp, out = CH.after(p0, u), []
    for r in sorted(bp.legal_moves, key=lambda m: C.sha(f"cause0-foil:{p0.fen()}:{m.uci()}")):
        if r.uci() == line[0] or bp.is_capture(r) or bp.gives_check(r):
            continue
        a, v = CH.after(bp, r), bp.piece_type_at(r.from_square)
        loose = a.is_attacked_by(p0.turn, r.to_square)
        for s in chess.scan_forward(a.attacks_mask(r.to_square) & a.occupied_co[p0.turn] & ~bp.attacks_mask(r.from_square)):
            man = a.piece_type_at(s)
            if man != chess.KING and s not in taken and (man > max(v, chess.PAWN) and {man, v} != {chess.KNIGHT, chess.BISHOP} or not a.is_attacked_by(p0.turn, s)):
                out.append((loose, s, f"It {LEAVES} {C.san(bp, r)}, which hits your {NAME[man]} on {SQ(s)}."))
                break
    return [x[1:] for x in sorted(out, key=lambda x: x[0])]                 # the replies that cannot be taken first


def clause(t: dict, p0: chess.Board, u: chess.Move, line: list[str], your: str = "your") -> str:
    k, s = t["kind"], SQ(t["s"]) if isinstance(t.get("s"), int) else None
    bp = CH.after(p0, u)
    if k == "hole":
        if t.get("by") == chess.PAWN:
            return f"gives up the {s} square: no pawn of {your}s can cover it any more" if your == "your" else f"gives up the {s} square: no pawn can cover it any more"
        return f"stands in the way of the pawn that could cover {s}"
    if k == "guard":
        return f"stops guarding {your} {NAME[t['man']]} on {s}" if t["man"] else f"stops guarding {s}"
    if k == "outpost":
        return f"lets their pieces stand safely on {s}"
    if k == "line_open":
        to = f" to {your} {NAME[t['man']]} on {s}" if t["man"] else ""
        return f"opens the {direction(t['q'], t['s'])} for their {NAME[t['slider']]} on {SQ(t['q'])}{to}"
    if k == "shut_in":
        n = t["now"]
        left = "no safe square" if n == 0 else "one safe square" if n == 1 else f"{n} safe squares"
        return (f"leaves {your} {NAME[t['man']]} on {SQ(t['z'])} with {left}" if t["z"] != u.to_square else f"puts {your} {NAME[t['man']]} where it has {left}") + f" (it had {t['was']})"
    if k == "line_shut":
        return f"blocks {your} {NAME[t['man']]} on {SQ(t['z'])}"
    if k == "break":
        a = CH.turned(bp, not p0.turn)
        return f"{LEAVES} {C.san(a, chess.Move(t['p'], t['t']))}, which hits {your} {NAME[t['man']]} on {s}"
    if k == "own_break":
        return f"gives up {your} own push {SQ(t['p'])}-{SQ(t['t'])}, which would hit their {NAME[t['man']]} on {s}"
    if k == "castle":
        return "gives up the right to castle" if t["lost"] else "puts off castling, which their reply now stops"
    if k == "cover":
        return f"takes a pawn away from in front of {your} king" if p0.piece_type_at(u.from_square) == chess.PAWN else f"takes {your} king away from the pawns that cover it"
    if k == "tempo":
        r = chess.Move.from_uci(line[0])
        direct = CH.after(bp, r).attacks_mask(r.to_square) & chess.BB_SQUARES[t["s"]]
        return f"{LEAVES} {C.san(bp, r)}, which {'hits' if direct else 'uncovers an attack on'} {your} {NAME[t['man']]} on {s}"
    if k == "king_step":
        return f"takes {your} king further from the pawns"
    if k == "opposition":
        return f"gives them the opposition ({C.san(bp, line[0])})"
    if k == "passer":
        return f"leaves the way of their passed pawn on {SQ(t['p'])} less well guarded" if t["side"] == "o" else f"stands in the way of {your} own passed pawn on {SQ(t['p'])}"
    raise ValueError(k)


def reason(t: dict, p0: chess.Board, u: chess.Move, line: list[str]) -> str:
    """One true sentence, in one form for every kind: what uses it is not said, or the form would give the pick away (check-C.md)."""
    return f"It {clause(t, p0, u, line)}."

"""SHIP-2 D (EXPLANATIONS.md "SHIP-2", S7 to S9): everything of value the opponent's allowed move hits, and the board's marks for it.

`all_hit` reads the board after the move: the pieces it newly attacks itself, and the pieces a line it opened attacks; only where the static exchange on the
square wins something there, and did not before the move. No engine.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV1
from zugzwang.core.why_now import sentence as SE

NAME, VALUE = SE.NAME, SE.VALUE

#: the pieces named, the most valuable first
AT_MOST = 3


def _order(found: list[tuple[int, int]]) -> list[tuple[int, int]]:
    return sorted(found, key=lambda q: (-VALUE[q[1]], q[0]))


def all_hit(line: EV1.Line) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(what the line's first move hits itself, what it uncovers an attack on): (square, piece type), the most valuable first, no king."""
    x, before, r, after = line.x, line.boards[0], line.moves[0], line.boards[1]
    direct, uncovered = [], []
    for s in chess.SquareSet(after.occupied_co[not x]):
        p = after.piece_type_at(s)
        if p == chess.KING or SE.exchange(after, s, x) <= 0:
            continue
        if before.attackers(x, s) and SE.exchange(before, s, x) > 0:
            continue                                   # it could be won there before the move
        now, then = after.attackers(x, s), before.attackers(x, s)
        if r.to_square in now and r.from_square not in then:
            direct.append((s, p))
        elif any(q != r.to_square and q not in then for q in now):
            uncovered.append((s, p))
    return _order(direct), _order(uncovered)


def pieces(found: list[tuple[int, int]], own: str = "your") -> str:
    return SE._and([f"{own} {NAME[p]} on {chess.square_name(s)}" for s, p in found])


def one(board: chess.Board, s: int, p: int, own: str = "your") -> str:
    """"your rook", or "your rook on e8" where two of the kind stand on the board."""
    if p == chess.KING or len(board.pieces(p, board.color_at(s) if board.piece_at(s) else chess.WHITE)) < 2:
        return f"{own} {NAME[p]}"
    return f"{own} {NAME[p]} on {chess.square_name(s)}"


def skewered(t: dict, line: EV1.Line) -> list[int]:
    """A skewer's two pieces where they stand after its move: the front one, which moves away next, and the one behind it."""
    i = t["capture"]
    return [line.moves[i - 1].from_square, line.moves[i].to_square]


def checks_too(t: dict, line: EV1.Line) -> tuple[str, list[int]]:
    """A discovered check with what its move takes and hits besides ("a discovered check that takes your bishop and hits your rook on h8"): the check alone does
    not say what is lost (the checker's 13... Bg6)."""
    before, r = line.boards[0], line.moves[0]
    does, more = [], []
    if before.is_capture(r) and before.piece_at(r.to_square) is not None and (
            SE.exchange(before, r.to_square, line.x) > 0 or not any(m.to_square == r.to_square for m in line.boards[1].legal_moves)):       # in check, nothing can take back
        does.append(f"takes your {NAME[before.piece_type_at(r.to_square)]}")
        more = [r.to_square]
    direct = all_hit(line)[0][:AT_MOST - len(does)]
    if direct:
        does.append("hits " + pieces(direct))
        more += [s for s, _ in direct]
    return "a discovered check" + (" that " + SE._and(does) if does else ""), more


def name_all(how: str, t: dict, w: dict | None, line: EV1.Line, words: str, hit: int | None = None) -> tuple[str, list[int]]:
    """The tactic's words with every piece of value the move hits (at most three), and the squares named beyond the tactic's own. *words* unchanged where the
    move hits nothing more. *hit*: the piece a plain capture's words already hit."""
    if how == "discovered" and t.get("check") and not t.get("i"):
        return checks_too(t, line)
    if how not in ("fork", "hits", "discovered", "takes and hits", "pin", "skewer", "hanging") or t.get("check") or t.get("i") or w is None:
        return words, []
    direct, uncovered = all_hit(line)
    after = line.boards[1]
    if how in ("fork", "hits"):
        mine = [(int(s), int(p)) for s, p in t["targets"]]
    elif how == "discovered":
        mine = [(t["victim_square"], after.piece_type_at(t["victim_square"]) or t["victim"])] if t.get("victim_square") is not None else []
    elif how == "takes and hits":
        mine = [(w["sq"], w["type"])]
    elif how == "hanging":
        mine = [(hit, after.piece_type_at(hit))] if hit is not None else []
    else:
        mine = [(s, after.piece_type_at(s)) for s in ([t["square"]] if how == "pin" else skewered(t, line)) if after.piece_at(s) is not None]
    have = {s for s, _ in mine}
    more = [q for q in direct if q[0] not in have]
    under = [q for q in uncovered if q[0] not in have]
    room = max(0, AT_MOST - len(mine))
    picked = _order(more + under)[:room]
    if not picked:
        return words, []
    add, low = [q for q in more if q in picked], [q for q in under if q in picked]
    tail = f" and uncovering an attack on {pieces(low)}" if low else ""
    if how == "fork":
        king = [q for q in mine if q[1] == chess.KING]
        rest = _order([q for q in mine if q[1] != chess.KING] + add)
        words = "forking " + SE._and(["your king"] * len(king) + [pieces([q]) for q in rest]) + tail if add else words + tail
    elif how == "hits":
        words = "hitting " + pieces(_order(mine + add)) + tail
    elif how == "takes and hits":
        took = line.boards[0].piece_type_at(line.moves[0].to_square)
        words = f"taking your {NAME[took]} and hitting " + pieces(_order(mine + add)) + tail
    elif how == "hanging":
        words = words.split(" and hitting ")[0] + (" and hitting " + pieces(_order(mine + add)) if mine + add else "") + tail
    elif how == "discovered":
        words = (f"hitting {pieces(add)} and " if add else "") + "uncovering an attack on " + pieces(_order(mine + low))
    else:
        words += (f" and hitting {pieces(add)}" if add else "") + tail
    return words, [s for s, _ in picked]


def red_squares(t: dict | None, line: EV1.Line) -> list[int]:
    """COST-3's texts: the pieces the named tactic hits, still standing after its move (the piece taken there is the arrow's end)."""
    if t is None:
        return []
    after = line.boards[t["i"] + 1]
    k = t["kind"]
    if k == "fork":
        out = [int(s) for s, _ in t["targets"]]
    elif k in ("pin", "attack"):
        out = [t["square"]]
    elif k == "discovered":
        out = [t["victim_square"]] if t.get("victim_square") is not None else []
    elif k in ("removed", "overloaded"):
        out = [t["square"]]
    elif k == "skewer":
        out = skewered(t, line)
    else:
        out = []
    return [s for s in out if after.piece_at(s) is not None and after.color_at(s) != line.x and after.piece_type_at(s) != chess.KING]

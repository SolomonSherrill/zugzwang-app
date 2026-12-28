"""CHAIN-1 H2, H3: which tactic a move plays, read off the board it is played on. No engine.

*x* is the side that wins. A line is `cost.events1.Line`: x to move at index 0. `find` gives the tactics of x's move at one index, each with its *targets*: the
squares, on the board after that move, of the pieces it wins one of. Whether one really falls is `prove.py`'s to say.
"""
from __future__ import annotations

from types import SimpleNamespace

import chess

from zugzwang.core import themes as TH
from zugzwang.core.cost import events as CE
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import hits as HI
from zugzwang.core.why_now import sentence as SE

VALUE = SE.VALUE
P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
#: the least piece that counts as a target (H7: pawns do not)
LEAST = 3


def worth(p: int | None) -> int:
    return 0 if p in (None, K) else VALUE[p]


def need(piece: int) -> int:
    """H4 as amended on half A: what x must be up when the piece is lost, to call it lost: half its value, two at least (a knight or bishop 2, a rook 3, a
    queen 5: a queen for a knight or a bishop, never for a rook)."""
    return max(2, (worth(piece) + 1) // 2)


def _hits(line: EV1.Line, i: int) -> tuple[list[int], list[int]]:
    """The pieces x's move *i* newly wins something from: those it attacks itself, those a line it opened attacks."""
    d, u = HI.all_hit(SimpleNamespace(x=line.x, moves=line.moves[i:i + 1], boards=line.boards[i:i + 2]))
    return [s for s, p in d if worth(p) >= LEAST], [s for s, p in u if worth(p) >= LEAST]


def _pinned(after: chess.Board, s: int, x: bool) -> bool:
    """Pinned to its king, and with no move along the pin that takes the piece pinning it."""
    if not after.is_pinned(not x, s) or after.is_check():
        return False
    return not any(m.from_square == s for m in after.legal_moves)


def _trapped(after: chess.Board, s: int) -> bool:
    """No move of the piece is safe (`themes._trapped`), read by the static exchange too: wherever it goes it can be won."""
    if after.is_check() or not TH._trapped(after, s):
        return False
    least = need(after.piece_type_at(s))
    for m in after.legal_moves:
        if m.from_square != s:
            continue
        t = after.copy(stack=False)
        got = worth(t.piece_type_at(m.to_square))
        t.push(m)
        if SE.exchange(t, m.to_square, t.turn) - got < least:
            return False
    return True


def _skewer(after: chess.Board, to: int, x: bool) -> list[tuple[int, int]]:
    """(front, back): the slider on *to* attacks the front piece, and the piece behind it falls when it moves."""
    out = []
    if after.piece_type_at(to) not in (B, R, Q):
        return out
    for f in chess.SquareSet(after.attacks(to)):
        pf = after.piece_at(f)
        if pf is None or pf.color == x or pf.piece_type == P:
            continue
        t = after.copy(stack=False)
        t.remove_piece_at(f)
        for s in chess.SquareSet(t.attacks(to)) - chess.SquareSet(after.attacks(to)):
            pb = t.piece_at(s)
            if pb is None or pb.color == x or pb.piece_type == K or worth(pb.piece_type) < LEAST or SE.exchange(t, s, x) <= 0:
                continue
            if pf.piece_type == K or (worth(pf.piece_type) > worth(pb.piece_type) and SE.exchange(after, f, x) > 0):
                out.append((f, s))
    return out


def _mate_next(after: chess.Board) -> chess.Move | None:
    if after.is_check() or after.is_game_over():
        return None
    t = after.copy(stack=False)
    t.push(chess.Move.null())
    return EV1._mate_in_one(t)


def _guard_gone(before: chess.Board, after: chess.Board, m: chess.Move, x: bool) -> list[tuple[int, int]]:
    """(the guard's square, the piece it guarded): x's capture of a guard makes a piece winnable that was not."""
    g = m.to_square
    if before.piece_at(g) is None or not before.is_capture(m) or SE.exchange(before, g, x) >= 2:
        return []                                         # a guard won outright is the piece lost, not a guard
    out = []
    for s in chess.SquareSet(before.attacks(g)):
        p = before.piece_at(s)
        if p is None or p.color == x or worth(p.piece_type) < LEAST or not after.attackers(x, s):
            continue
        if SE.exchange(before, s, x) <= 0 < SE.exchange(after, s, x):
            out.append((g, s))
    return out


def _lured(line: EV1.Line, i: int) -> int | None:
    """x's move *i* takes a piece whose guard its own last move (a check or a capture) drew off: the guard's new square."""
    if i < 2:
        return None
    b1, v, b2, s = line.boards[i - 1], line.moves[i - 1], line.boards[i], line.moves[i].to_square
    if b2.piece_at(s) is None or v.to_square == s or not (b1.is_check() or line.boards[i - 2].is_capture(line.moves[i - 2])):
        return None
    if s in b1.attacks(v.from_square) and s not in b2.attacks(v.to_square) and SE.exchange(b1, s, line.x) <= 0 < SE.exchange(b2, s, line.x):
        return v.to_square
    return None


def find(line: EV1.Line, i: int) -> list[dict]:
    """The tactics of x's move *i*, the plainest first: {"kind", "i", "targets": squares after the move, "king": it checks, …}."""
    if i >= len(line.moves) or line.boards[i].turn != line.x:
        return []
    x, b, m, after = line.x, line.boards[i], line.moves[i], line.boards[i + 1]
    out: list[dict] = []
    fell = b.piece_type_at(m.to_square) if b.is_capture(m) else None
    if fell and worth(fell) >= LEAST and SE.exchange(b, m.to_square, x) >= 2:
        lure = _lured(line, i)
        kind = "lure" if lure is not None else "takes"
        out.append({"kind": kind, "i": i, "targets": [m.to_square], "loose": not after.attackers(not x, m.to_square), "guard": lure})
    direct, uncovered = _hits(line, i)
    check = after.is_check()
    mover_checks = check and m.to_square in after.checkers()
    if len(direct) > 1 or (direct and mover_checks):
        out.append({"kind": "fork", "i": i, "targets": direct + [s for s in uncovered if s not in direct], "king": mover_checks, "mover": True})
    elif uncovered and (direct or check):
        out.append({"kind": "discovered", "i": i, "targets": direct + uncovered, "king": check, "uncovered": uncovered, "direct": direct})
    hit = direct + uncovered
    for s in hit:
        if _pinned(after, s, x):
            out.append({"kind": "pin", "i": i, "targets": [s]})
        elif s in direct and _trapped(after, s):
            out.append({"kind": "trap", "i": i, "targets": [s]})
    for f, s in _skewer(after, m.to_square, x):
        out.append({"kind": "skewer", "i": i, "targets": [s], "front": f})
    for g, s in _guard_gone(b, after, m, x):
        out.append({"kind": "guard", "i": i, "targets": [s], "guard": g})
    if hit and (mate := _mate_next(after)) is not None and mate.to_square not in hit:
        out.append({"kind": "mate threat", "i": i, "targets": hit, "mate": mate.to_square})
    for t in out:
        t["pieces"] = [(b if t["kind"] in ("takes", "lure") else after).piece_type_at(s) for s in t["targets"]]
    return out


def wins_outright(line: EV1.Line) -> bool:
    """x's first move already wins a piece where it lands: the plain step, so no chain is said over it."""
    b, m = line.boards[0], line.moves[0]
    return b.piece_at(m.to_square) is not None and worth(b.piece_type_at(m.to_square)) >= LEAST and SE.exchange(b, m.to_square, line.x) >= 2


def forcing(line: EV1.Line, i: int) -> bool:
    """H2: a check, a capture or a direct threat."""
    return CE.forcing(line, i)


def falls_at(line: EV1.Line, t: dict) -> tuple[int, int] | None:
    """(index, target): where the line takes one of the tactic's targets, with x's next move after it (H2), or None."""
    if t["kind"] in ("takes", "lure"):
        return t["i"], t["targets"][0]
    now = {s: s for s in t["targets"]}
    for j in range(t["i"] + 1, min(len(line.moves), t["i"] + (5 if t["i"] == 0 else 3))):
        m, b = line.moves[j], line.boards[j]
        if b.turn == line.x:
            for unit, s in now.items():
                if m.to_square == s and b.piece_at(s) is not None and b.color_at(s) != line.x:
                    return j, unit
            if not forcing(line, j):
                return None
        else:
            now = {u: (m.to_square if s == m.from_square else s) for u, s in now.items()}
    return None

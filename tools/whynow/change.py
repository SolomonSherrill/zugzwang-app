"""W4 and W6: the change their last move made, named from the two boards. No engine.

b0 is the board before their move u (they are to move), b1 the board after it (his move first in `line`, X him), t the W2 tactic read on
`line`. Every kind that fits is returned, in W4's order; the sentence names the first.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV1

from tools.whynow import tactic as TC

K, B, R, Q = chess.KING, chess.BISHOP, chess.ROOK, chess.QUEEN
ORDER = ("king", "cleared", "put", "unprotected", "defender", "line")


def window(line: EV1.Line) -> list[int]:
    """X's moves in the tactic window (indices 0, 2, 4)."""
    return list(range(0, min(len(line.moves), TC.WINDOW), 2))


def piece_squares(t: dict, line: EV1.Line) -> list[int]:
    """W4 (i): the tactic's pieces."""
    k, x = t["kind"], line.x
    if k == "fork":
        return [int(s) for s, _ in t["targets"]]
    if k == "pin":
        return [t["square"]]
    if k == "skewer":
        c = t["capture"]
        return [line.moves[c - 1].from_square, line.moves[c].to_square]
    if k == "discovered":
        if t.get("check"):
            return [line.boards[t["i"] + 1].king(not x)]
        return [t["victim_square"]]
    if k == "hanging":
        return [t["square"]]
    if k == "mate":
        out = [line.boards[0].king(not x)]
        j = TC.mate_index(line, t)
        if j is not None:
            out.append(line.boards[j + 1].king(not x))
        return list(dict.fromkeys(s for s in out if s is not None))
    return []


def mate_ring(t: dict, line: EV1.Line) -> list[int]:
    """W4 (iii): for a mate, the squares next to the mated king."""
    if t["kind"] != "mate":
        return []
    j = TC.mate_index(line, t)
    b = line.boards[j + 1] if j is not None else line.boards[0]
    ksq = b.king(not line.x)
    return [] if ksq is None else sorted(chess.SquareSet(chess.BB_KING_ATTACKS[ksq]))


def last_index(t: dict, line: EV1.Line) -> int:
    """WHY-NOW B (decided on half A's sample): the tactic's last move of X's: the mating move, the capture, or the tactic's move."""
    if t["kind"] == "mate":
        j = TC.mate_index(line, t)
        return j if j is not None else t["i"]
    return max(t["i"], t.get("capture", t["i"]))


def squares(t: dict, line: EV1.Line) -> tuple[list[int], list[int], list[int]]:
    """W4's S: (i) the pieces; (ii) the squares X's moves land on, up to the tactic's last move (decided on half A's sample: a square
    X lands on after the tactic is not one it uses); (iii) the mate's ring."""
    s1 = piece_squares(t, line)
    last = last_index(t, line)
    s2 = [line.moves[j].to_square for j in window(line) if j <= last]
    return s1, s2, mate_ring(t, line)


def _aligned(pt: int, q: int, s: int) -> bool:
    ortho = chess.square_file(q) == chess.square_file(s) or chess.square_rank(q) == chess.square_rank(s)
    return pt == Q or (pt == R and ortho) or (pt == B and not ortho)


def recapture(b0: chess.Board, u: chess.Move, m: chess.Move) -> bool:
    """W6: their move captured on b and m captures on b."""
    return b0.is_capture(u) and m.to_square == u.to_square


def exchange(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> bool:
    """WHY-NOW B (decided on half A's sample, W6 widened): their move captured, the tactic is not a mate, and what he wins on the
    tactic's window (as `tactic.gain` cuts it, settled), counted from the board before their move, is not more than 0: he only wins
    back what they took."""
    if not b0.is_capture(u) or t["kind"] == "mate":
        return False
    from zugzwang.core.cost import events as CE
    end = max(t["i"] + 4, t.get("capture", t["i"]) + 2)
    w = CE.cut_line(line, min(end, len(line.moves) - 1))
    return EV1.balance(EV1.settled(w), line.x) - EV1.balance(b0, line.x) <= 0


#: WHY-NOW C round 2 (the markers' round-1 notes): the order of the kinds (`name_r2`). False keeps round 1's (`name` as B built it).
ROUND2 = True


def name(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> list[dict]:
    """W4: every kind that fits, in order (round 2's order when ROUND2 is on)."""
    return name_r2(b0, u, line, t) if ROUND2 else name_r1(b0, u, line, t)


def name_r2(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> list[dict]:
    """WHY-NOW C round 2 (fixes named from round 1's partly and false items, EXPLANATIONS.md "WHY-NOW C"): the square their piece left
    and the guard it gave up come before the square it reached (round 1's 40, 46: "put the king on f7" where the king left e6, d5's
    guard). The order: (1) their piece stood on his move's own path (a line, the move not legal before); (2) it stood on his move's
    square ("cleared"); (3) it was the only guard of a piece the tactic wins ("unprotected"); (4) it guarded the square his move lands on
    ("defender"); (5) it blocked a line of his to that square or to a piece the tactic uses ("line"); (6) it is itself a piece the tactic
    uses, or the one his move takes ("put"); (7) the king put on a checking square; (8) it guarded another square the tactic uses
    ("defender"); (9) it blocked a line to another such square ("line")."""
    b1 = b0.copy(stack=False)
    b1.push(u)
    their = b0.turn
    x = line.x
    a, b = u.from_square, u.to_square
    pu = b0.piece_at(a)
    s1, s2, s3 = squares(t, line)
    allsq = list(dict.fromkeys(s1 + s2 + s3))
    win = window(line)
    m0 = line.moves[0]
    pt_m = line.boards[0].piece_type_at(m0.from_square)
    from_a, from_b = b0.attacks(a), b1.attacks(b)
    fits: list[dict] = []
    have = set()

    def add(d: dict) -> None:
        if d["kind"] not in have:
            have.add(d["kind"])
            fits.append(d)

    def guards(s: int) -> bool:
        return s != b and s in from_a and s not in from_b and b1.piece_at(s) != chess.Piece(K, their)

    def opened(targets: list[int]) -> dict | None:
        sliders = [(sq, p.piece_type) for sq, p in b1.piece_map().items() if p.color == x and p.piece_type in (B, R, Q)]
        for j in win:
            pt = line.boards[j].piece_type_at(line.moves[j].from_square)
            if pt in (B, R, Q):
                sliders.append((line.moves[j].from_square, pt))
        for q, pt in sliders:
            for s in targets:
                bt = chess.SquareSet(chess.between(q, s))
                if a in bt and _aligned(pt, q, s) and not (bt & b1.occupied):
                    return {"kind": "line", "slider": pt, "q": q, "s": s, "a": a}
        return None

    # 1. his move's own path
    if pt_m in (B, R, Q) and a in chess.SquareSet(chess.between(m0.from_square, m0.to_square)):
        add({"kind": "line", "slider": pt_m, "q": m0.from_square, "s": m0.to_square, "a": a, "path": True})
    # 2. his move's square
    if m0.to_square == a:
        add({"kind": "cleared", "piece": pu.piece_type, "a": a})
    # 3. the only guard of a piece the tactic wins
    for ts in s1:
        p = b1.piece_at(ts)
        if ts != b and p is not None and p.color == their and p.piece_type != K and ts in from_a and ts not in from_b \
                and not b1.attackers(their, ts):
            add({"kind": "unprotected", "piece": p.piece_type, "t": ts})
            break
    # 4. the square his move lands on
    if guards(m0.to_square):
        p = b1.piece_at(m0.to_square)
        add({"kind": "defender", "piece": pu.piece_type, "a": a, "s": m0.to_square,
             "guarded": p.piece_type if p is not None and p.color == their else None})
    # 5. a line to that square or to a piece the tactic uses
    got = opened(list(dict.fromkeys([m0.to_square] + s1)))
    if got:
        add(got)
    # 6. the piece itself
    if pu.piece_type != K and (b in s1 or m0.to_square == b):
        add({"kind": "put", "piece": b1.piece_type_at(b), "b": b})
    # 7. the king
    if pu.piece_type == K and any(line.boards[j + 1].is_check() for j in win):
        add({"kind": "king", "b": b})
    # 8. another square the tactic uses
    for s in allsq:
        if guards(s):
            p = b1.piece_at(s)
            add({"kind": "defender", "piece": pu.piece_type, "a": a, "s": s,
                 "guarded": p.piece_type if p is not None and p.color == their else None})
            break
    # 9. a line to another such square
    got = opened(allsq)
    if got:
        add(got)
    return fits


def name_r1(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> list[dict]:
    """W4 as B built it (round 1): every kind that fits, in order."""
    b1 = b0.copy(stack=False)
    b1.push(u)
    their = b0.turn
    x = line.x
    a, b = u.from_square, u.to_square
    pu = b0.piece_at(a)
    s1, s2, s3 = squares(t, line)
    allsq = list(dict.fromkeys(s1 + s2 + s3))
    win = window(line)
    fits: list[dict] = []
    # 1. the king put on a checking square
    if pu.piece_type == K and any(line.boards[j + 1].is_check() for j in win):
        fits.append({"kind": "king", "b": b})
    # 1b. WHY-NOW B (decided on half A's sample): their piece left the square his move goes to ("10. e5" after 9... exd4)
    if line.moves and line.moves[0].to_square == a:
        fits.append({"kind": "cleared", "piece": pu.piece_type, "a": a})
    # 2. a piece put where it can be forked or taken (the piece as it stands on b: a promoted pawn is the new piece)
    takes_b = any(line.boards[j].is_capture(line.moves[j]) and line.moves[j].to_square == b for j in win)
    if pu.piece_type != K and (b in s1 or takes_b):
        fits.append({"kind": "put", "piece": b1.piece_type_at(b), "b": b})
    # 3. a piece left unprotected (pu guarded it from a, not from b, and nothing guards it now)
    from_a, from_b = b0.attacks(a), b1.attacks(b)
    for ts in s1:
        p = b1.piece_at(ts)
        if ts != b and p is not None and p.color == their and p.piece_type != K and ts in from_a and ts not in from_b \
                and not b1.attackers(their, ts):
            fits.append({"kind": "unprotected", "piece": p.piece_type, "t": ts})
            break
    # 4. a defender moved away
    for s in allsq:
        # WHY-NOW B (decided on half A's sample): their own king's square is not a square a piece "guarded" (the back-rank mate's
        # rook on c8 guarded e8, the landing square, not "the king on h8")
        if s != b and s in from_a and s not in from_b and b1.piece_at(s) != chess.Piece(K, their):
            p = b1.piece_at(s)
            fits.append({"kind": "defender", "piece": pu.piece_type, "a": a, "s": s,
                         "guarded": p.piece_type if p is not None and p.color == their else None})
            break
    # 5. a line opened
    sliders = [(sq, p.piece_type) for sq, p in b1.piece_map().items() if p.color == x and p.piece_type in (B, R, Q)]
    for j in win:
        pt = line.boards[j].piece_type_at(line.moves[j].from_square)
        if pt in (B, R, Q):
            sliders.append((line.moves[j].from_square, pt))
    found = None
    for q, pt in sliders:
        for s in allsq:
            bt = chess.SquareSet(chess.between(q, s))
            if a in bt and _aligned(pt, q, s) and not (bt & b1.occupied):
                found = {"kind": "line", "slider": pt, "q": q, "s": s, "a": a}
                break
        if found:
            break
    if found:
        fits.append(found)
    return fits

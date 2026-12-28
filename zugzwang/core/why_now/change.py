"""WHY-NOW W4 and W6 (moved from `tools/whynow/change.py`, WHY-NOW-2 Y2): the change their last move made, named from the two boards.
No engine.

b0 is the board before their move u (they are to move), b1 the board after it (his move first in `line`, X him), t the tactic the
sentence names. Every kind that fits is returned, in round 2's order; the sentence names the first. WHY-NOW-2's fixes (`rules.FIXES`):
fix 1, a slider is named only as it stands after their move; fix 5, "put" carries the slider of his already on the line; fix 6,
"defender" says whether the square is left with no guard.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV1

from . import rules
from . import tactic as TC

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


def name(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> list[dict]:
    """W4: every kind that fits, in round 2's order."""
    return name_r2(b0, u, line, t)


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
        if not rules.FIXES:
            # round 2: also a slider by the square it moves from later in the line (WHY-NOW-2 fix 1 drops it: round 2's item 28)
            for j in win:
                pt = line.boards[j].piece_type_at(line.moves[j].from_square)
                if pt in (B, R, Q):
                    sliders.append((line.moves[j].from_square, pt))
        for q, pt in sliders:
            for s in targets:
                bt = chess.SquareSet(chess.between(q, s))
                if a in bt and _aligned(pt, q, s) and not (bt & b1.occupied) and not (s == b and rules.LINE_KEEPS):
                    return {"kind": "line", "slider": pt, "q": q, "s": s, "a": a}
        return None

    # 1. his move's own path
    # (EXPLAIN-FIX, round 1: not where it only moved along that line to the square taken on: it opened nothing)
    if pt_m in (B, R, Q) and a in chess.SquareSet(chess.between(m0.from_square, m0.to_square)) \
            and not (m0.to_square == b and rules.LINE_KEEPS):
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
             "guarded": p.piece_type if p is not None and p.color == their else None,
             "alone": not b1.attackers(their, m0.to_square)})
    # 5. a line to that square or to a piece the tactic uses
    got = opened(list(dict.fromkeys([m0.to_square] + s1)))
    if got:
        add(got)
    # 6. the piece itself
    if pu.piece_type != K and (b in s1 or m0.to_square == b):
        d = {"kind": "put", "piece": b1.piece_type_at(b), "b": b}
        h = holder(b1, m0, pt_m, b)
        if h is not None and rules.LINE_KEEPS and a in chess.SquareSet(chess.between(h, b)):
            h = None                                     # it stood on that line already, where 1 is held back: not put there (the checker)
        if h is not None:
            d["holder"] = h
            d["holder_piece"] = pt_m
        add(d)
    # 7. the king
    if pu.piece_type == K and any(line.boards[j + 1].is_check() for j in win):
        add({"kind": "king", "b": b})
    # 8. another square the tactic uses
    for s in allsq:
        if guards(s):
            p = b1.piece_at(s)
            add({"kind": "defender", "piece": pu.piece_type, "a": a, "s": s,
                 "guarded": p.piece_type if p is not None and p.color == their else None, "alone": not b1.attackers(their, s)})
            break
    # 9. a line to another such square
    got = opened(allsq)
    if got:
        add(got)
    return fits


#: fix 5's least distance. Y3 said two; decided for the owner: four, because the prompt gives his #20 (a bishop three squares away,
#: "also could be simpler") the short clause of fix 7 and his #16 (four squares away) these words.
HOLD_MIN = 4


def holder(b1: chess.Board, m0: chess.Move, pt_m: int | None, b: int) -> int | None:
    """WHY-NOW-2 fix 5 (his WHY-NOW read #16): his move takes on b with a bishop, rook or queen that already stood on the same diagonal,
    file or rank as b, HOLD_MIN or more squares away, nothing between after their move: its square, else None."""
    q = m0.from_square
    if m0.to_square != b or pt_m not in (B, R, Q) or not _aligned(pt_m, q, b) or chess.square_distance(q, b) < HOLD_MIN:
        return None
    if not (chess.BB_RAYS[q][b] & chess.BB_SQUARES[b]):
        return None
    if chess.SquareSet(chess.between(q, b)) & b1.occupied:
        return None
    return q


def direction(q: int, s: int) -> str:
    """"diagonal", "file" or "rank" between two squares on one line."""
    if chess.square_file(q) == chess.square_file(s):
        return "file"
    if chess.square_rank(q) == chess.square_rank(s):
        return "rank"
    return "diagonal"

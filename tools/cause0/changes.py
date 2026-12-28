"""CAUSE-0 U4: what the move changed, P0 against the board after it (BP). No engine.

atoms(p0, u, line) -> [{"kind", ..., "used": index of O's first move that uses it or None}], used ones first, at most 12.
gone(atom, p0, u, e) -> whether the change is undone on an edited board *e* (O to move). One predicate per kind: the edits are chosen by it and
the placebos are the edits for which it is false for every atom.
"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0.detectors import endgame  # noqa: E402
from zugzwang.core.move_effects import features as F  # noqa: E402
from zugzwang.positional.context import see  # noqa: E402

P, N, B, R, Q, K = range(1, 7)
VAL = {P: 1, N: 3, B: 3, R: 5, Q: 9, K: 100}
MOST = 12
ORDER = ("tempo", "break", "hole", "guard", "outpost", "line_open", "shut_in", "line_shut", "castle", "cover", "own_break", "passer", "opposition", "king_step")


def turned(b: chess.Board, c: bool) -> chess.Board:
    """The same men with *c* to move, no en passant."""
    e = b.copy(stack=False)
    e.turn = c
    e.ep_square = None
    return e


def lands_safe(b: chess.Board, m: chess.Move) -> bool:
    """The side to move plays m and the other side wins nothing by taking there."""
    a = b.copy(stack=False)
    a.push(m)
    return all(see(a, x) < 1 for x in a.generate_legal_captures(chess.BB_ALL, chess.BB_SQUARES[m.to_square]))


def reaches(b: chess.Board, o: bool, s: int, pieces_only: bool = True) -> list[chess.Move]:
    """O's quiet or capturing moves to s (O put on move)."""
    t = turned(b, o)
    return [m for m in t.generate_legal_moves(chess.BB_ALL, chess.BB_SQUARES[s]) if not pieces_only or t.piece_type_at(m.from_square) not in (P, K)]


def safe_for(b: chess.Board, o: bool, s: int) -> bool:
    """A piece of O's can go to the empty square s and stay there: no pawn of M's hits it and nothing is won by taking it."""
    if b.piece_at(s) is not None or b.attackers_mask(not o, s) & b.pieces_mask(P, not o):
        return False
    t = turned(b, o)
    return any(lands_safe(t, m) for m in reaches(b, o, s))


def coverable(b: chess.Board, c: bool, s: int) -> bool:
    """A pawn of c's guards s, or can by going straight up its file with none of c's own men in the way (a knight on c3 stops c2-c3)."""
    d = 8 if c else -8
    for p in chess.scan_forward(b.pieces_mask(P, c)):
        if abs(chess.square_file(p) - chess.square_file(s)) != 1:
            continue
        q = p
        while 0 <= q < 64 and (q == p or b.color_at(q) != c):
            if chess.BB_PAWN_ATTACKS[c][q] & chess.BB_SQUARES[s]:
                return True
            q += d
    return False


def least(b: chess.Board, c: bool, s: int) -> tuple[int, int]:
    """How many of c's men guard s, and the value of the cheapest."""
    a = [VAL[b.piece_type_at(x)] for x in chess.scan_forward(b.attackers_mask(c, s))]
    return len(a), min(a, default=999)


def pawn_hits(b: chess.Board, c: bool) -> dict[tuple[int, int], int]:
    """c's sound pawn pushes that hit a man of the other side: {(from, to): the man hit, the dearest}."""
    t, out = turned(b, c), {}
    if t.is_check():
        return out
    for m in t.generate_legal_moves(t.pieces_mask(P, c), ~t.occupied):
        if m.promotion or chess.square_file(m.from_square) != chess.square_file(m.to_square):
            continue
        a = t.copy(stack=False)
        a.push(m)
        hit = [s for s in chess.scan_forward(a.attacks_mask(m.to_square) & a.occupied_co[not c]) if a.piece_type_at(s) != K]
        if hit and lands_safe(t, m):
            out[(m.from_square, m.to_square)] = max(hit, key=lambda s: VAL[a.piece_type_at(s)])
    return out


def shield(b: chess.Board, c: bool) -> set[int]:
    """The pawns within two ranks in front of c's king, on its file and the two beside it."""
    k, d = b.king(c), 1 if c else -1
    f, r = chess.square_file(k), chess.square_rank(k)
    out = set()
    for p in chess.scan_forward(b.pieces_mask(P, c)):
        if abs(chess.square_file(p) - f) <= 1 and (chess.square_rank(p) - r) * d in (1, 2):
            out.add(p)
    return out


def can_castle(b: chess.Board, c: bool) -> bool:
    t = turned(b, c)
    return any(t.generate_castling_moves())


def has_castled(b: chess.Board, c: bool) -> bool:
    return bool(F.castled(b, c))


def king_far(b: chess.Board, c: bool) -> int:
    k = b.king(c)
    return sum(chess.square_distance(k, p) for p in chess.scan_forward(b.pawns))


def opposed(b: chess.Board) -> bool:
    """The kings face each other with one square between, on a file or a rank."""
    k, j = b.king(True), b.king(False)
    f, r = abs(chess.square_file(k) - chess.square_file(j)), abs(chess.square_rank(k) - chess.square_rank(j))
    return (f, r) in ((0, 2), (2, 0))


def path(p: int, c: bool) -> list[int]:
    out, d = [], 8 if c else -8
    s = p + d
    while 0 <= s < 64:
        out.append(s)
        s += d
    return out


def attacked_new(b: chess.Board, a: chess.Board, m: chess.Move, c: bool) -> set[int]:
    """The men of c's that O's move m newly attacks (the moved man, or a man behind it)."""
    o = not c
    return {s for s in chess.scan_forward(a.occupied_co[c]) if a.attackers_mask(o, s) & ~b.attackers_mask(o, s) & (chess.BB_SQUARES[m.to_square] | a.bishops | a.rooks | a.queens)}


def takeable(b: chess.Board, o: bool, s: int) -> bool:
    """O, put on move, wins a point or more by taking on s."""
    t = turned(b, o)
    return any(see(t, m) >= 1 for m in t.generate_legal_captures(chess.BB_ALL, chess.BB_SQUARES[s]))


def home(p0: chess.Board, u: chess.Move, s: int) -> int:
    """Where the man on s after the move stood before it."""
    return u.from_square if s == u.to_square else s


def atoms(p0: chess.Board, u: chess.Move, line: list[str]) -> list[dict]:
    """*line*: O's best reply on BP and what follows (the search's own line)."""
    c, o, x, y = p0.turn, not p0.turn, u.from_square, u.to_square
    bp = p0.copy(stack=False)
    bp.push(u)
    pt, eg = p0.piece_type_at(x), endgame(bp)
    out: list[dict] = []
    # O's first three moves: where they land, what they pass over and newly attack
    seq, b = [], bp.copy(stack=False)
    for i, w in enumerate(line[:5]):
        m = chess.Move.from_uci(w)
        if m not in b.legal_moves:
            break
        a = b.copy(stack=False)
        a.push(m)
        if i % 2 == 0:
            seq.append({"m": m, "to": m.to_square, "from": m.from_square, "over": set(chess.SquareSet(chess.between(m.from_square, m.to_square))), "hits": attacked_new(b, a, m, c),
                        "att": set(chess.SquareSet(a.attacks_mask(m.to_square))), "ply": i})
        b = a

    def first(f) -> int | None:
        return next((q["ply"] for q in seq if f(q)), None)

    # squares a pawn could have covered and now none can
    holes = set()
    for s in chess.SQUARES:
        if 2 <= F.rel_rank(s, c) <= 4 and s != x and bp.color_at(s) != c and bp.piece_type_at(s) != K and coverable(p0, c, s) and not coverable(bp, c, s):
            use = first(lambda q, s=s: q["to"] == s)
            if use is not None or reaches(bp, o, s):
                holes.add(s)
                out.append({"kind": "hole", "s": s, "by": pt, "used": use})
    # squares and men the moved man guarded and no longer does
    guards = set()
    for s in chess.scan_forward(p0.attacks_mask(x)):
        if s in holes or bp.color_at(s) == o or s == y:
            continue
        n0, n1 = least(p0, c, s), least(bp, c, s)
        if n1[0] >= n0[0]:
            continue
        man = bp.piece_type_at(s)
        if man == K:
            continue
        use = first(lambda q, s=s, man=man: q["to"] == s or (man is not None and s in q["hits"]))
        if use is None and man is None and not (safe_for(bp, o, s) and not safe_for(p0, o, s)):
            continue
        guards.add(s)
        out.append({"kind": "guard", "s": s, "man": man, "by": pt, "was": n0, "used": use})
    # squares safe for a piece of O's now and not before
    for s in chess.scan_forward(~bp.occupied & chess.BB_ALL):
        if s in holes or s in guards or F.rel_rank(s, c) > 4 or not bp.attackers_mask(o, s) & ~bp.pieces_mask(P, o):
            continue
        if safe_for(bp, o, s) and not safe_for(p0, o, s):
            out.append({"kind": "outpost", "s": s, "used": first(lambda q, s=s: q["to"] == s)})
    # lines of O's sliders the move opened, by leaving
    for q0 in chess.scan_forward((bp.bishops | bp.rooks | bp.queens) & bp.occupied_co[o]):
        new = bp.attacks_mask(q0) & ~p0.attacks_mask(q0)
        if not new & ~chess.BB_SQUARES[y]:
            continue
        ray = [s for s in chess.scan_forward(new) if x in chess.SquareSet(chess.between(q0, s))]
        if not ray:
            continue
        men = [s for s in ray if bp.color_at(s) == c]
        use = first(lambda q, q0=q0, ray=ray: q["from"] == q0 and (q["to"] in ray or q["over"] & set(ray)))
        if men or use is not None:
            out.append({"kind": "line_open", "q": q0, "slider": bp.piece_type_at(q0), "s": men[0] if men else ray[-1], "man": bp.piece_type_at(men[0]) if men else None, "a": x, "used": use})
    # M's own men the move shut in, itself included
    shut = set()
    for z in chess.scan_forward(bp.occupied_co[c] & ~bp.pawns & ~bp.kings):
        z0 = home(p0, u, z)
        if p0.piece_at(z0) != bp.piece_at(z):        # the rook that castled
            continue
        n0, n1 = set(F.safe_moves(p0, z0)), set(F.safe_moves(bp, z))
        if (len(n1) <= 1 and len(n0) - len(n1) >= 2) or len(n0) - len(n1) >= 3:
            lost = n0 - n1 if z != y else set()
            use = first(lambda q, z=z, lost=lost: z in q["hits"] or (z != y and q["to"] in lost))
            shut.add(z)
            out.append({"kind": "shut_in", "z": z, "man": bp.piece_type_at(z), "was": len(n0), "now": len(n1), "used": use})
    # M's sliders whose line the move closed by arriving
    for z in chess.scan_forward((bp.bishops | bp.rooks | bp.queens) & bp.occupied_co[c]):
        if z == y or z in shut:
            continue
        lost = {s for s in chess.scan_forward(p0.attacks_mask(z) & ~bp.attacks_mask(z)) if y in chess.SquareSet(chess.between(z, s))}
        use = first(lambda q, lost=lost: q["to"] in lost)
        if len(lost) >= 3 or use is not None or any(bp.color_at(s) == c for s in lost):
            out.append({"kind": "line_shut", "z": z, "man": bp.piece_type_at(z), "lost": sorted(lost), "b": y, "used": use})
    # pawn moves of O's that hit a man, sound now and not before; and M's own, gone
    now, was = pawn_hits(bp, o), pawn_hits(p0, o)
    for (f, t), h in now.items():
        if (f, t) not in was:
            out.append({"kind": "break", "p": f, "t": t, "s": h, "man": bp.piece_type_at(h), "used": first(lambda q, f=f, t=t: q["from"] == f and q["to"] == t)})
    mine, left = pawn_hits(p0, c), pawn_hits(bp, c)
    for (f, t), h in mine.items():
        if (f, t) not in left and u.from_square != f:
            out.append({"kind": "own_break", "p": f, "t": t, "s": h, "man": p0.piece_type_at(h), "used": first(lambda q, t=t, h=h: q["to"] == t or t in q["att"])})
    # castling
    if not p0.is_castling(u) and can_castle(p0, c) and seq:
        a = bp.copy(stack=False)
        a.push(seq[0]["m"])
        if not can_castle(a, c) or pt == K:
            ring = {s for s in chess.scan_forward(chess.BB_KING_ATTACKS[p0.king(c)]) if F.rel_rank(s, c) == 0} | {p0.king(c)}
            out.append({"kind": "castle", "lost": not bp.has_castling_rights(c), "s": bp.king(c), "used": first(lambda q: bool((q["att"] | q["hits"] | {q["to"]}) & ring))})
    # the pawns in front of M's king
    if pt == P and x in shield(p0, c) and y not in shield(bp, c) or pt == K and len(shield(bp, c)) < len(shield(p0, c)) and not eg:
        zone = set(chess.scan_forward(chess.BB_KING_ATTACKS[bp.king(c)])) | {bp.king(c), x}
        out.append({"kind": "cover", "p": x, "s": bp.king(c), "n": len(shield(p0, c)), "used": first(lambda q: q["to"] in zone or bool(q["att"] & zone) and q["hits"] != set())})
    # r1 hits a man, which must move or be guarded
    if len(seq) and len(line) > 1:
        a = bp.copy(stack=False)
        a.push(seq[0]["m"])
        ans = chess.Move.from_uci(line[1])
        if not a.is_check() and ans in a.legal_moves:
            hit = [s for s in seq[0]["hits"] if a.piece_type_at(s) != K and takeable(a, o, s) and not takeable(bp, o, s)]
            aa = a.copy(stack=False)
            aa.push(ans)
            hit = [s for s in hit if ans.from_square == s or not takeable(aa, o, s)]
            if hit:
                s = max(hit, key=lambda s: VAL[a.piece_type_at(s)])
                out.append({"kind": "tempo", "s": s, "man": a.piece_type_at(s), "own": s == y, "moves": ans.from_square == s, "answer": line[1], "used": 0})
    # endgames
    if eg:
        if pt == K and king_far(bp, c) > king_far(p0, c):
            out.append({"kind": "king_step", "s": y, "was": king_far(p0, c), "now": king_far(bp, c), "used": first(lambda q: True)})
        if seq and bp.piece_type_at(seq[0]["from"]) == K:
            a = bp.copy(stack=False)
            a.push(seq[0]["m"])
            if opposed(a):
                out.append({"kind": "opposition", "s": seq[0]["to"], "used": 0})
        for d in (c, o):
            for p in F.passed(bp, d):
                if F.rel_rank(p, d) < 3 or (d == c and p == y):
                    continue
                w = path(p, d)
                held0 = [s for s in w if p0.attackers_mask(c, s) or p0.color_at(s) == c]
                held1 = [s for s in w if bp.attackers_mask(c, s) or bp.color_at(s) == c]
                if d == o and len(held1) < len(held0):
                    out.append({"kind": "passer", "p": p, "side": "o", "n": len(held0), "used": first(lambda q, p=p, w=w: q["from"] == p or q["to"] in w)})
                if d == c and y in w:
                    out.append({"kind": "passer", "p": p, "side": "m", "b": y, "used": first(lambda q, w=w: q["to"] in w or bool(q["att"] & set(w)))})
    out.sort(key=lambda t: (t["used"] is None, t["used"] or 0, ORDER.index(t["kind"])))
    return out[:MOST]


def gone(t: dict, p0: chess.Board, u: chess.Move, e: chess.Board, line: list[str]) -> bool:
    """The change is undone on *e* (O to move)."""
    c, o, k = p0.turn, not p0.turn, t["kind"]
    if k == "hole":
        return coverable(e, c, t["s"]) or not reaches(e, o, t["s"])
    if k == "guard":
        n, v = least(e, c, t["s"])
        return n >= t["was"][0] and v <= t["was"][1] and (t["man"] is None or e.color_at(t["s"]) == c and e.piece_type_at(t["s"]) == t["man"])
    if k == "outpost":
        return not safe_for(e, o, t["s"])
    if k == "line_open":
        return not (e.color_at(t["q"]) == o and e.piece_type_at(t["q"]) == t["slider"] and e.attacks_mask(t["q"]) & chess.BB_SQUARES[t["s"]])
    if k == "shut_in":
        z = t["z"] if e.piece_type_at(t["z"]) == t["man"] and e.color_at(t["z"]) == c else None
        if z is None:                                # it is the man the edit moved: where it now stands
            new = [s for s in chess.scan_forward(e.pieces_mask(t["man"], c)) if not after(p0, u).pieces_mask(t["man"], c) & chess.BB_SQUARES[s]]
            z = new[0] if new else None
        return z is not None and len(F.safe_moves(e, z)) >= max(2, t["was"] - 1)
    if k == "line_shut":
        z = t["z"]
        return e.color_at(z) == c and e.piece_type_at(z) == t["man"] and sum(bool(e.attacks_mask(z) & chess.BB_SQUARES[s]) for s in t["lost"]) == len(t["lost"])
    if k == "break":
        return (t["p"], t["t"]) not in pawn_hits(e, o)
    if k == "own_break":
        return (t["p"], t["t"]) in pawn_hits(e, c)
    if k == "castle":
        if has_castled(e, c):
            return True
        r = chess.Move.from_uci(line[0])
        if r not in e.legal_moves:
            return can_castle(e, c)
        a = e.copy(stack=False)
        a.push(r)
        return can_castle(a, c)
    if k == "cover":
        return len(shield(e, c)) >= t["n"]
    if k == "king_step":
        return king_far(e, c) <= t["was"]
    if k == "passer":
        if e.piece_type_at(t["p"]) != P:
            return False
        if t["side"] == "o":
            return sum(bool(e.attackers_mask(c, s)) or e.color_at(s) == c for s in path(t["p"], o)) >= t["n"]
        return t["b"] not in [s for s in path(t["p"], c) if e.piece_at(s)]
    return False                                     # tempo and opposition: edits of their own (T, S)


def after(p0: chess.Board, u: chess.Move) -> chess.Board:
    b = p0.copy(stack=False)
    b.push(u)
    return b

"""QUIET-1 B2: what a quiet move does in its first plies (EXPLANATIONS.md "QUIET-1", Q5), each family tested for the better move B and the
played move P alike. The searches come from the caller's cache (common.search); the boards and the tactics from the app's own code, read only.

facts(item) returns the raw facts, no choice made: which family holds, and the figures Q6's choices are made on. verdict.py chooses.
"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.quiet1 import common as Q  # noqa: E402
from zugzwang.core.cost import events1 as EV1  # noqa: E402
from zugzwang.core.move_effects.board import see  # noqa: E402
from zugzwang.core.why_now import tactic as TC  # noqa: E402

NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
HOME = {chess.WHITE: (chess.B1, chess.G1, chess.C1, chess.F1), chess.BLACK: (chess.B8, chess.G8, chess.C8, chess.F8)}
MINOR = (chess.KNIGHT, chess.BISHOP)
BIG = 2                                    # Q5: a threat's least gain


def after(b: chess.Board, u: str) -> chess.Board:
    a = b.copy(stack=False)
    a.push_uci(u)
    return a


def passed_board(b: chess.Board) -> chess.Board | None:
    """The side to move passes; None where it is in check."""
    if b.is_check():
        return None
    p = b.copy(stack=False)
    p.push(chess.Move.null())
    p.ep_square = None
    return p


def reads(b: chess.Board, v: dict) -> dict | None:
    """What the line of a search wins for the side to move on b: {"move", "net", "mate", "kind", "targets"}, or None under BIG."""
    if not v["pv"]:
        return None
    m = chess.Move.from_uci(v["pv"][0])
    if v["mate"] is not None and v["mate"] > 0:
        return {"move": m.uci(), "net": 99, "mate": v["mate"], "kind": "mate", "targets": []}
    if v["cp"] is None:
        return None
    line = EV1.make_line(b.fen(), v["pv"], b.turn)
    t, g = TC.winning(line, v["cp"] / 100)
    if t is not None and g is not None and g["net"] >= BIG:
        tg = []
        if t["kind"] == "hanging":
            tg = [t["square"]]
        elif t.get("targets"):
            tg = [x[0] if isinstance(x, (list, tuple)) else x for x in t["targets"]]
        if not tg and b.is_capture(m) and not b.is_en_passant(m):
            tg = [m.to_square]
        return {"move": m.uci(), "net": int(g["net"]), "mate": None, "kind": t["kind"], "i": t["i"], "targets": tg}
    if b.is_capture(m) and not b.is_en_passant(m) and see(b, m.to_square, b.turn) >= BIG:
        return {"move": m.uci(), "net": see(b, m.to_square, b.turn), "mate": None, "kind": "capture", "i": 0, "targets": [m.to_square]}
    return None


def threat(b: chess.Board, before: chess.Board) -> dict | None:
    """What the side that just moved threatens on b (the other side to move, passing), new since the board *before* (it to move there)."""
    p = passed_board(b)
    if p is None:
        return None
    v = Q.search(p)
    t = reads(p, v)
    if t is None:
        return None
    m = chess.Move.from_uci(t["move"])
    if m in before.legal_moves and before.is_capture(m) and see(before, m.to_square, before.turn) >= BIG:
        return None
    t["wp"] = round(Q.wp(v), 4)
    t["san"] = p.san(m)
    return t


def answered(b_after_reply: chess.Board, t: dict) -> bool:
    """After the reply, the threatened move is gone or wins less than BIG."""
    m = chess.Move.from_uci(t["move"])
    if m not in b_after_reply.legal_moves:
        return True
    return reads(b_after_reply, Q.search(b_after_reply, only=m)) is None


def tempo(p0: chess.Board, u: str, reply: str) -> dict | None:
    """The threat a move makes, how the stored reply answers it, and what the threat is worth."""
    a = after(p0, u)
    t = threat(a, p0)
    if t is None:
        return None
    r = chess.Move.from_uci(reply)
    ar = after(a, reply)
    t["answered"] = answered(ar, t)
    to = chess.Move.from_uci(u).to_square
    if a.is_capture(r):
        t["how"] = "takes" if r.to_square == to else "captures"
    elif r.from_square in t["targets"]:
        t["how"] = "moves"
        t["target"] = NAME[a.piece_type_at(r.from_square)]
        t["target_sq"] = chess.square_name(r.from_square)
        t["home"] = r.from_square in HOME[a.turn]
    else:
        t["how"] = "guards"
        if t["targets"]:
            s = t["targets"][0]
            t["target"], t["target_sq"] = NAME[a.piece_type_at(s)] if a.piece_at(s) else None, chess.square_name(s)
    if ar.is_check():
        t["how"] = "check"
    else:
        back = threat(ar, a)
        t["counter"] = back is not None
    # does the reply only answer (its piece goes back, or stands no better)? the reply's own use: a first development or castling
    t["useful_reply"] = a.is_castling(r) or r.from_square in HOME[a.turn] or a.piece_type_at(r.from_square) == chess.PAWN and chess.square_rank(r.to_square) in (3, 4)
    # what the opponent's best is worth to the mover against a free move for the mover
    t["force"] = round(t["wp"] - (1 - Q.wp(Q.search(a))), 4)
    return t


def reach(b: chess.Board, s: int) -> int:
    """The squares a piece can go to that hold no piece of its own and no enemy pawn attacks."""
    c = b.color_at(s)
    n = 0
    for t in chess.scan_forward(b.attacks_mask(s) & ~b.occupied_co[c]):
        if not b.attackers_mask(not c, t) & b.pieces_mask(chess.PAWN, not c):
            n += 1
    return n


def develop(p0: chess.Board, u: str) -> dict | None:
    m = chess.Move.from_uci(u)
    c, pt = p0.turn, p0.piece_type_at(m.from_square)
    if p0.is_castling(m):
        return {"kind": "castles"}
    if pt in MINOR and m.from_square in HOME[c]:
        return {"kind": "develops", "piece": NAME[pt], "sq": chess.square_name(m.from_square)}
    a = after(p0, u)
    best = None
    for q in (chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KNIGHT):
        for s in chess.scan_forward(p0.pieces_mask(q, c)):
            if s == m.from_square:
                continue
            x, y = reach(p0, s), reach(a, s)
            if x <= 1 and y - x >= 3 and (best is None or y - x > best["more"]):
                best = {"kind": "frees", "piece": NAME[q], "sq": chess.square_name(s), "was": x, "now": y, "more": y - x}
    return best


def pawn_facts(p0: chess.Board, u: str) -> dict:
    """The central pawn a pawn move attacks (c- to f-files), and whether it takes the centre: a pawn to its fourth rank or beyond on the
    d- or e-file."""
    m = chess.Move.from_uci(u)
    c = p0.turn
    if p0.piece_type_at(m.from_square) != chess.PAWN:
        return {"pawn": False}
    a = after(p0, u)
    hit = [s for s in chess.scan_forward(a.attacks_mask(m.to_square) & a.pieces_mask(chess.PAWN, not c)) if 2 <= chess.square_file(s) <= 5]
    old = [s for s in hit if p0.attackers_mask(c, s) & p0.pieces_mask(chess.PAWN, c)]
    f, r = chess.square_file(m.to_square), chess.square_rank(m.to_square)
    rel = r if c else 7 - r
    return {"pawn": True, "hits": [chess.square_name(s) for s in hit], "new": [chess.square_name(s) for s in hit if s not in old],
            "centre": f in (3, 4) and rel >= 3, "rel": rel + 1, "file": chess.FILE_NAMES[f],
            "supported": bool(a.attackers_mask(c, m.to_square)), "takeable": see(a, m.to_square, not c) > 0}


def square(p0: chess.Board, u: str) -> dict | None:
    """The square a piece takes (added from the coded notes): a minor piece on an outpost (its fourth to sixth rank, no enemy pawn can ever
    attack it, not takeable at a gain), or a rook on a file with no pawns, or none of its own, which it was not on."""
    m = chess.Move.from_uci(u)
    c, pt = p0.turn, p0.piece_type_at(m.from_square)
    a = after(p0, u)
    f, r = chess.square_file(m.to_square), chess.square_rank(m.to_square)
    rel = r if c else 7 - r
    sq = chess.square_name(m.to_square)
    if see(a, m.to_square, not c) > 0:
        return None
    theirs, mine = a.pieces_mask(chess.PAWN, not c), a.pieces_mask(chess.PAWN, c)
    if pt in MINOR and 3 <= rel <= 5:
        for g in (f - 1, f + 1):
            if 0 <= g <= 7:
                for s in chess.scan_forward(theirs & chess.BB_FILES[g]):
                    q = chess.square_rank(s)
                    if (q > r) if c else (q < r):
                        return None
        return {"kind": "outpost", "piece": NAME[pt], "sq": sq, "supported": bool(a.attackers_mask(c, m.to_square) & mine)}
    if pt == chess.ROOK and chess.square_file(m.from_square) != f and not mine & chess.BB_FILES[f]:
        return {"kind": "half-open file" if theirs & chess.BB_FILES[f] else "open file", "piece": "rook", "sq": sq, "supported": True}
    return None


def stop(p0: chess.Board, b_uci: str, p_uci: str, reply: str) -> dict:
    """r, the stored reply to P: what it is worth after B, and what P is worth without it."""
    pb, pp = after(p0, b_uci), after(p0, p_uci)
    r = chess.Move.from_uci(reply)
    out: dict = {"r": reply, "r_san": Q.san(pp, r), "capture": pp.is_capture(r)}
    best_b = Q.wp(Q.search(pb))
    out["illegal"] = r not in pb.legal_moves
    out["worse"] = None if out["illegal"] else round(best_b - Q.wp(Q.search(pb, only=r)), 4)
    best_p = Q.wp(Q.search(pp))
    w = Q.search(pp, without=r)
    out["without"] = round(best_p - Q.wp(w), 4) if w["pv"] else None
    out["also_before"] = r in (passed_board(p0) or p0).legal_moves
    pt = pp.piece_type_at(r.from_square)
    out["piece"] = NAME[pt]
    out["r_facts"] = pawn_facts(pp, reply)
    out["gap"] = round(best_p - best_b, 4)
    return out


def driven(p0: chess.Board, b_uci: str, p_uci: str, reply: str, answer: str | None) -> dict | None:
    """The reply to P hits a piece of the mover's, who must answer; not so after B."""
    pp, pb = after(p0, p_uci), after(p0, b_uci)
    ar = after(pp, reply)
    if ar.is_check() or answer is None:
        return None
    t = threat(ar, pp)
    if t is None:
        return None
    m = chess.Move.from_uci(answer)
    if m not in ar.legal_moves:
        return None
    aa = after(ar, answer)
    t["answered"] = answered(aa, t)
    pto = chess.Move.from_uci(p_uci).to_square
    t["moved"] = m.from_square in t["targets"]
    t["own"] = pto in t["targets"]                     # the piece just played is the one hit
    s = m.from_square if t["moved"] else t["targets"][0] if t["targets"] else None
    if s is not None and ar.piece_at(s):
        t["target"], t["target_sq"] = NAME[ar.piece_type_at(s)], chess.square_name(s)
    t["back"] = m.from_square == pto and m.to_square == chess.Move.from_uci(p_uci).from_square
    t["takes"] = ar.is_capture(m)
    r = chess.Move.from_uci(reply)
    if r in pb.legal_moves:
        ab = after(pb, reply)
        t["after_b"] = threat(ab, pb) is not None
    else:
        t["after_b"] = False
    t["r_san"], t["answer_san"] = Q.san(pp, reply), Q.san(ar, answer)
    return t


def effects(it: dict) -> dict:
    """EFFECTS-3's shipped line, for B and for P (no card, no earlier capture)."""
    from zugzwang.core.move_effects.line import move_line
    out = {}
    for k, line in (("b", it["a"]), ("p", it["b"])):
        try:
            out[k] = move_line(it["fen"], line[0], line[1:], it["phase"])
        except Exception as e:                          # noqa: BLE001 - counted, never judged
            out[k] = f"error: {type(e).__name__}"
    return out


def facts(it: dict) -> dict:
    """it: fen, a (B's stored line), b (P's stored line), phase."""
    p0 = chess.Board(it["fen"])
    bu, pu = it["a"][0], it["b"][0]
    return {"tempo": {"b": tempo(p0, bu, it["a"][1]), "p": tempo(p0, pu, it["b"][1])},
            "develop": {"b": develop(p0, bu), "p": develop(p0, pu)},
            "pawn": {"b": pawn_facts(p0, bu), "p": pawn_facts(p0, pu)},
            "square": {"b": square(p0, bu), "p": square(p0, pu)},
            "stop": stop(p0, bu, pu, it["b"][1]),
            "driven": driven(p0, bu, pu, it["b"][1], it["b"][2] if len(it["b"]) > 2 else None),
            "effects": effects(it)}

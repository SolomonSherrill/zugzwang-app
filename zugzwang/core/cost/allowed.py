"""COST-5 (EXPLANATIONS.md "COST-5"): what his move allowed that was not possible before it. WHY-NOW's method in reverse.

An item is one move of his from the stored rows: {"fen" (before his move), "uci" (his move), "best" (the stored best move), "after" (the
stored best line after his move, the opponent's reply r first), "score_after" ([cp, mate], his view), "drop" (COST-1's P3, in pawns)}.
Here *X* is the opponent (the side whose line it is), *u* his move, *r* the punishment's first move, on the board after u.

- `punishment`: the tactic that wins on the stored line, on the move that plays it (`why_now/tactic.py`). No engine.
- `changes`: what u itself changed, nearest first, read off the two boards (X7). No engine.
- `verdict`: r tried without his move (the turn passed) and after the stored best move (X5), with the caller's searches.
- `judge`: one item end to end: a sentence with its marks, or the reason it is silent.

His mistakes only, and only where every step holds: a false sentence is worse than silence.
"""
from __future__ import annotations

import chess

from zugzwang.core.classification import win_prob
from zugzwang.core.cost import events as CE
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import hits as HI
from zugzwang.core.why_now import change as CH
from zugzwang.core.why_now import sentence as SE
from zugzwang.core.why_now import tactic as TC
from zugzwang.core.why_now import verdict as V

NAME, VALUE = SE.NAME, SE.VALUE
P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING

#: X5: the punishment works elsewhere when r scores within this of what it scores after his move (win probability). Chosen on half A
#: (review/scratch/cost5/choice.out: with the rules below, 0.05 and 0.10 say the same 40 sentences, 40 true; the stricter).
MARGIN = 0.10
#: X6: the least net the punishment wins, counted from the board before his move (a pawn counts where it is at least DROP_SHARE of the drop)
NET_MIN = 1
#: X6: the net is at least this share of the drop in pawns
DROP_SHARE = 0.5
#: X4: a tactic on X's second move of the line is said on its own move ("which leads to"); off: silent
LATER = False
#: X5: another move of X's worth as much with the turn passed also silences ("as good already"). Off, chosen on half A: a pass is itself a
#: poor move, so X nearly always has something there; on, at 0.10, it says 20 of the 40 (choice.out).
BEST_TOO = False
#: decided on half A (items 13, 30, 33, 36, 49: "wins it for a knight" where he had just taken one): after a capture of his, a net of 1 is an
#: even trade, not a loss
NET_AFTER_CAPTURE = 2
#: X8: the contrast clause ("; 15. Qe2 does not"); chosen on half A
CONTRAST = False  # half A: true on all 55, but its two markers preferred it on 36 and on 24 of them (review/scratch/cost5/contrast.out)
#: COST-6 C (Z4), the price: the pieces the words give and take are the ledger's (`ledger`), and a gain that comes back by the end of the stored line
#: is not said; False restores COST-5's words
PRICE = True
#: EXPLAIN-FIX-2 D: the price is said only where proven to the stored line's settled end ("wins it" alone where not), and a king that walked into the
#: check is the cause before a guard it gave up; False restores COST-6's words
PRICE_PROVEN = True
#: COST-6 C (Z4), the cause: the change named is undone on the board after his move, and only it; where the same tactic still wins the same
#: piece there, it is not the cause and the next that fits is tried (`cause`); False restores COST-5's first that fits
CAUSE = True
#: COST-6 D (Z5): the kinds added to WHY-NOW's, the two largest of half A's "material by no named tactic" (review/scratch/cost6/kinds.out): "count" (a
#: square attacked by more than guard it, by the static exchange: a loose pawn is the smallest case) and "mate threat"; empty restores COST-5's
NEW_KINDS: tuple = ("count", "mate threat")
#: COST-6 D: a "count" is held by the drop, not by X's score (a pawn won from a worse position is still the pawn his move lost): the drop is at least this
#: share of the net
COUNT_SHARE = 0.75
#: X7: a change that touches only another square the tactic uses (not the piece won, not r's square); off: silent
FAR = False


# ── the punishment (X4, X6) ──────────────────────────────────────────────────────────────────────────────────────────────


def boards(it: dict) -> tuple[chess.Board, chess.Move, chess.Board]:
    b0 = chess.Board(it["fen"])
    u = chess.Move.from_uci(it["uci"])
    b1 = b0.copy(stack=False)
    b1.push(u)
    return b0, u, b1


def x_score(it: dict) -> float | None:
    """The stored score after his move, X's view, in pawns (a mate +-inf)."""
    cp, mate = it["score_after"]
    if mate is not None:
        return float("inf") if mate <= 0 else float("-inf")
    return None if cp is None else -cp / 100.0


def taken_by(b0: chess.Board, u: chess.Move) -> int:
    """What his move itself took, in points."""
    if b0.is_en_passant(u):
        return 1
    return VALUE[b0.piece_type_at(u.to_square)] if b0.is_capture(u) else 0


def punishment(it: dict) -> dict:
    """{"line", "tactic", "gain"} or {"silent": reason}: X4's tactic, the first that wins on the stored line."""
    _b0, _u, b1 = boards(it)
    line = EV1.make_line(b1.fen(), it["after"], b1.turn)
    if not line.moves:
        return {"silent": "no stored line"}
    sc = x_score(it)
    t, g = TC.winning(line, sc)
    if t is not None and (t["i"] == 0 or t["kind"] == "mate"):
        return {"line": line, "tactic": t, "gain": g}
    own = plain(line, sc)
    if own is not None:
        return {"line": line, "tactic": own[0], "gain": own[1]}
    new = new_kind(line, sc)
    if new is not None:
        return {"line": line, "tactic": new[0], "gain": new[1]}
    if t is None:
        return {"silent": "no tactic that wins", "quiet": quiet_kind(line, sc), "line": line}
    return {"line": line, "tactic": t, "gain": g}


def plain(line: EV1.Line, sc: float | None) -> tuple[dict, dict] | None:
    """Decided at B on half A: what r wins by itself where the detectors name nothing, both read by the static exchange:
    "takes": r takes a piece the exchange on its square wins (his "f6 removes the guard of f4"; the detector's loose piece needs no
    guard at all); "hits": r newly attacks a piece that X can win and takes it at once on the stored line."""
    x, b1, r = line.x, line.boards[0], line.moves[0]
    if b1.piece_at(r.to_square) is not None and SE.exchange(b1, r.to_square, x) > 0:
        t = {"kind": "hanging", "i": 0, "victim": b1.piece_type_at(r.to_square), "square": r.to_square, "plain": "takes"}
        g = TC.gain(line, t, sc)
        w = won(line, t, g)
        if w is not None and w["j"] == 0 and w["plain_ok"]:
            return t, g
    if len(line.moves) < 3:
        return None
    after = line.boards[1]
    new = [s for s in chess.SquareSet(after.occupied_co[not x]) if after.piece_type_at(s) not in (K, P)
           and after.attackers(x, s) and SE.exchange(after, s, x) > 0
           and not (b1.attackers(x, s) and SE.exchange(b1, s, x) > 0)]
    t = {"kind": "hits", "i": 0, "targets": [(s, after.piece_type_at(s)) for s in new], "capture": 2}
    g = TC.gain(line, t, sc) if new else None
    w = won(line, t, g)
    if w is None or w["j"] != 2 or not w["plain_ok"] or not any(s == w["sq"] and p == w["type"] for s, p in t["targets"]):
        return None
    t["square"] = w["sq"]
    return t, g


def new_kind(line: EV1.Line, sc: float | None) -> tuple[dict, dict] | None:
    """COST-6 D: what r wins by the kinds of NEW_KINDS, where nothing else names it. They are said as "hanging" (r takes it), "hits" (r attacks it anew and
    takes it next) or "mate threat"; `new` is the kind's name.
    "count": the exchange on the square wins for X now (r's own capture), or does after r and did not before; the piece taken there is what the window keeps.
    "mate threat": r is no check, with the turn passed after it X mates in one, and the piece the window wins was left to stop it: it could be won
    where it stood after r, or it was moved to where it is taken."""
    x, b1, r = line.x, line.boards[0], line.moves[0]
    after = line.boards[1]
    if "mate threat" in NEW_KINDS and len(line.moves) > 2 and not after.is_check():
        n = after.copy(stack=False)
        n.push(chess.Move.null())
        m = EV1._mate_in_one(n)
        # half A's drafts: after a capture of a piece the words are the trade's, not the threat's ("23... Qxg3, threatening mate"), and a pawn that falls
        # later is not what the threat won ("27. Rd7, threatening mate on c7 and winning your pawn")
        if m is not None and b1.piece_type_at(r.to_square) in (None, P):
            t = {"kind": "mate threat", "i": 0, "capture": 2, "new": "mate threat", "mate": m.to_square, "king": after.king(not x)}
            g = TC.gain(line, t, sc)
            w = won(line, t, g)
            if w is not None and w["j"] >= 2 and w["type"] != P and (line.moves[w["j"] - 1].to_square == w["sq"] or (
                    after.piece_type_at(w["sq"]) == w["type"] and after.color_at(w["sq"]) != x and SE.exchange(after, w["sq"], x) > 0)):
                return {**t, "square": w["sq"], "capture": w["j"]}, g
    if "count" not in NEW_KINDS:
        return None
    held = float("inf")                                            # held by the drop (`say`), not by the score
    if b1.piece_at(r.to_square) is not None and SE.exchange(b1, r.to_square, x) > 0:
        t = {"kind": "hanging", "i": 0, "victim": b1.piece_type_at(r.to_square), "square": r.to_square, "plain": "takes", "new": "count"}
        g = TC.gain(line, t, held)
        w = won(line, t, g)
        return (t, g) if w is not None and w["j"] == 0 else None
    if len(line.moves) < 3 or not line.boards[2].is_capture(line.moves[2]) or b1.is_capture(r):      # a capture first is a trade: "hitting" misses it
        return None
    s = line.moves[2].to_square
    p = after.piece_type_at(s)
    if p in (None, K) or after.color_at(s) == x or SE.exchange(after, s, x) <= 0 or (b1.attackers(x, s) and SE.exchange(b1, s, x) > 0):
        return None
    t = {"kind": "hits", "i": 0, "targets": [(s, p)], "capture": 2, "square": s, "new": "count"}
    g = TC.gain(line, t, held)
    w = won(line, t, g)
    return (t, g) if w is not None and w["j"] == 2 and w["sq"] == s and w["type"] == p else None


def as_read(t: dict) -> dict:
    """The tactic as `change.py`'s reader knows it: a piece newly hit as the piece won; a mate threat as the squares it needs (the mating square, the
    king's, the piece won)."""
    if t["kind"] == "hits":
        return {**t, "kind": "hanging"}
    if t["kind"] == "mate threat":
        return {**t, "kind": "fork", "targets": [(t["mate"], 0), (t["king"], K), (t["square"], 0)]}
    return t


def quiet_kind(line: EV1.Line, sc: float | None) -> str:
    """X10: why no tactic is named: "a tactic whose gain does not hold", "material by no named tactic" or "no tactic, no material"."""
    if TC.find_all(line):
        return "a tactic whose gain does not hold"
    return "material by no named tactic" if EV1._e1(line) is not None else "no tactic, no material"


def won(line: EV1.Line, t: dict, g: dict | None) -> dict | None:
    """The most valuable piece the window keeps for X (the earliest of equal value) and everything taken and given, from the captures with
    the last exchange played out (`cost.events.by_captures` on `tactic.gain`'s window): None where they do not add up to the settled net
    (a promotion). WHY-NOW's `sentence.won` counts the captures without that last exchange, so a window that ends between a capture and
    its recapture named nothing."""
    if not g or not g.get("by_captures"):
        return None
    end = max(t["i"] + 4, t.get("capture", t["i"]) + 2)
    w = CE.cut_line(line, min(end, len(line.moves) - 1))
    mine = [(typ, i, sq) for side, typ, i, sq in CE.captures(w) if side == line.x and sq >= 0 and EV1.LETTER.get(typ) in g["took"]]
    if not mine:
        return None
    typ, j, sq = max(mine, key=lambda c: (VALUE[c[0]], -c[1]))
    return {"j": j, "x": True, "sq": sq, "type": typ, "net": int(g["net"]), "took": list(g["took"]), "gave": list(g["gave"]), "plain_ok": True}


def ledger(it: dict, line: EV1.Line, end: int | None = None) -> tuple[list[str], list[str], int] | None:
    """COST-6 C: (what X took, what X gave, the net), from the board before his move (his own capture first) to index *end* of the stored line
    (None: all of it), its last exchange played out, like cancelled for like (`cost.events.pair`). None with a promotion."""
    b0, u, _b1 = boards(it)
    w = CE.cut_line(line, len(line.moves) - 1 if end is None else min(end, len(line.moves) - 1))
    caps = [(c[0], c[1], c[3], c[2]) for c in CE.captures(w)]
    if any(c[1] == -1 for c in caps):
        return None
    if b0.is_capture(u):
        caps.insert(0, (b0.turn, P if b0.is_en_passant(u) else b0.piece_type_at(u.to_square), u.to_square, -1))
    took, gave = CE.pair(caps, line.x)
    return took, gave, sum(VALUE[SE.TYPE[p]] for p in took) - sum(VALUE[SE.TYPE[p]] for p in gave)


def end_net(it: dict, line: EV1.Line) -> int:
    """X's net at the settled end of the whole stored line, from the board before his move (a promotion counted)."""
    b0, u, b1 = boards(it)
    return EV1.balance(EV1.settled(line), line.x) - EV1.balance(b1, line.x) - taken_by(b0, u)


# ── the change (X7) ──────────────────────────────────────────────────────────────────────────────────────────────────────


def _guards(b: chess.Board, a: int, s: int) -> bool:
    return s in b.attacks(a)


def _needed(b0: chess.Board, u: chess.Move, b1: chess.Board, r: chess.Move) -> bool:
    """The guard u gave up on r's square mattered, by the static exchange there: r's piece landing on it wins now, and would have lost
    (or won less than it does) with the guard still in place. Read on the board after u, with his piece back on the square it left."""
    s = r.to_square
    with_guard = b1.copy(stack=False)
    moved = with_guard.remove_piece_at(u.to_square)
    if moved is None:
        return False
    with_guard.set_piece_at(u.from_square, chess.Piece(b0.piece_type_at(u.from_square), b0.turn))
    if r.from_square == u.from_square or with_guard.piece_at(r.from_square) is None:
        return False

    def stays(b: chess.Board) -> int:
        """What X nets on s when r's piece goes there: the piece taken, less what the best capture back wins."""
        took = VALUE[b.piece_type_at(s)] if b.piece_at(s) is not None else 0
        c = b.copy(stack=False)
        pc = c.remove_piece_at(r.from_square)
        c.set_piece_at(s, chess.Piece(r.promotion or pc.piece_type, pc.color))
        return took - max(0, SE.exchange(c, s, not pc.color))
    return stays(b1) > stays(with_guard) and stays(b1) >= 0


def changes(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict, best: chess.Move | None = None) -> list[dict]:
    """Every change of u's own that touches the tactic, the nearest first: WHY-NOW's reader (`change.name`: "their" move is his here),
    with the guard's need tested on r's square and a line of his own that u closed added. `near`: it touches the piece won or r's
    square."""
    b1 = line.boards[0]
    r = line.moves[0]
    # a piece r newly hits is read as the piece won (`change.piece_squares` knows the detectors' kinds only)
    tn = as_read(t)
    s1, _s2, _s3 = CH.squares(tn, line)
    close = [r.to_square] + s1 + ([line.moves[t["i"]].to_square] if t["i"] else [])
    out = []
    for c in CH.name(b0, u, line, tn):
        c = {k: v for k, v in c.items() if k not in ("holder", "holder_piece")}
        k = c["kind"]
        if k == "defender":
            c["near"] = (c["s"] == r.to_square and _needed(b0, u, b1, r)) or c["s"] == t.get("mate", -1)
        elif k == "unprotected":
            c["near"] = c["t"] != r.to_square or _needed(b0, u, b1, r)
        elif k == "line":
            c["near"] = c["s"] in close
        elif k == "king":
            c["near"] = line.boards[1].is_check() or t["kind"] == "mate threat" or (CAUSE and t["kind"] == "pin")      # the king's square matters only where r checks it there
        elif k == "put":
            c["near"] = not lost_already(b0, u)
        else:
            c["near"] = True
        out.append(c)
    ray = uncovered_ray(b0, u, line, tn)
    if CAUSE and ray is not None:
        out.append(ray)
    if CAUSE and tn["kind"] == "pin" and b0.piece_type_at(u.from_square) == K and not any(c["kind"] == "king" for c in out):
        # half B ("22... Ke7 blocks your rook's guard of your queen on e3, which allows 23. Re1, pinning your queen to your king"): the king walked
        # onto the pin's line
        out.append({"kind": "king", "b": u.to_square, "near": True})
    got = blocked(b0, u, b1, close)
    if got is not None:
        got["near"] = got["s"] != r.to_square or _shut(b1, u, r)
        out.append(got)
    for c in out:
        c["near"] = c["near"] and not best_does_too(best, c)
    if CAUSE and best is not None and best.from_square == u.from_square and any(c["kind"] == "cleared" for c in out):
        # round m5.1's 32 ("20... Bg5 takes your bishop off f4, which allows 21. f4, forking …"): the best move leaves that square too
        for c in out:
            c["near"] = c["near"] and c["kind"] == "put"
    for c in out:
        # round m5.1's 3, 10 and 36 ("14. Qf1 leaves your rook on h1 unguarded, which allows 14... Ng3, forking"): the guard of the square their
        # move lands on comes before the guard of what it hits
        c["entry"] = CAUSE and c["kind"] == "defender" and c["s"] == r.to_square and (c["near"] or _kept_out(b0, u, line))
        c["near"] = c["near"] or c["entry"]
    # EXPLAIN-FIX-2 D ("24... Kh8 takes a guard away from your pawn on f7, which allows 25. Nxf7+, forking your king and your queen"): where the king
    # walked onto the square the reply checks, that is the cause, not the guard it gave up on the way
    out.sort(key=lambda c: (not c["near"], not (PRICE_PROVEN and c["kind"] == "king" and line.boards[1].is_check()), not c["entry"]))
    return out


def _kept_out(b0: chess.Board, u: chess.Move, line: EV1.Line) -> bool:
    """The guard u gave up on r's square kept r out, by the stored line: r's piece lands there and is not taken back, and with u's piece back
    where it stood, that piece takes it and wins (18. g4 and 18... Bxf3+: the static exchange counts the king's capture, which the line refuses)."""
    r = line.moves[0]
    if len(line.moves) < 2 or line.moves[1].to_square == r.to_square:
        return False
    b = line.boards[1].copy(stack=False)
    if b.piece_at(u.to_square) is None or b.color_at(u.to_square) != b0.turn or b.piece_at(u.from_square) is not None:
        return False
    b.remove_piece_at(u.to_square)
    b.set_piece_at(u.from_square, b0.piece_at(u.from_square))
    back = chess.Move(u.from_square, r.to_square)
    if back not in b.legal_moves:
        return False
    lost = VALUE[b.piece_type_at(r.to_square)]
    b.push(back)
    return lost - max(0, SE.exchange(b, r.to_square, line.x)) > 0


def hit_before(b0: chess.Board, u: chess.Move, w: dict, x: chess.Color, net: int) -> bool:
    """Round m5.1's 18 ("22... d4 opens the diagonal to your king on g8, which allows 23. Qb3, pinning your rook to your king"): the piece won stood there,
    attacked, and could be won for as much with the turn passed: the mistake is that it did not move."""
    s = w["sq"]
    return s != u.to_square and b0.piece_type_at(s) == w["type"] and b0.color_at(s) == b0.turn and SE.exchange(b0, s, x) >= net


def uncovered_ray(b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> dict | None:
    """COST-6 C (round 1's "17. f3 leaves your rook on e3 unguarded … 17... Bb6, pinning"): r is a bishop's, rook's or queen's move onto a line that u's
    piece stood on: the square it left is between r's square and the piece behind (the king of a pin, the back piece of a skewer, a piece hit)."""
    r, after = line.moves[0], line.boards[1]
    pt = after.piece_type_at(r.to_square)
    a = u.from_square
    if pt not in (B, R, Q) or t["i"] != 0:
        return None
    if t["kind"] == "pin":
        ends = [after.king(not line.x)]
    elif t["kind"] in ("fork", "skewer", "hits", "hanging"):
        ends = [s for s in chess.SquareSet(after.occupied_co[not line.x]) if r.to_square in after.attackers(line.x, s) or t["kind"] == "skewer"]
        ends = [s for s in ends if s in CH.piece_squares(t, line) or after.piece_type_at(s) == K]
    else:
        return None
    for s in ends:
        if s is not None and a in chess.SquareSet(chess.between(r.to_square, s)) and CH._aligned(pt, r.to_square, s):
            p = after.piece_at(s)
            return {"kind": "ray", "slider": pt, "q": r.to_square, "s": s, "a": a, "behind": p.piece_type if p is not None else None, "near": True}
    return None


def undone(c: dict, b0: chess.Board, u: chess.Move, line: EV1.Line, t: dict) -> chess.Board | None:
    """COST-6 C: the board after his move with the change *c* undone and nothing else: a line opened closed again (a piece of his on the square
    left that guards nothing the tactic uses), a guard given up put back (a piece of his that guards that square, touches nothing else the tactic
    uses, stands on no line of it and is not attacked), a blocker lifted. (Where no such piece can be put the change is not tested and stays named: Z4 as built.) None where the change is the moved piece's own new square (the whole move undone, which the
    verdict tried) or where no such piece can be put."""
    b1, r = line.boards[0], line.moves[0]
    me = b0.turn
    k = c["kind"]
    s1, s2, _s3 = CH.squares(as_read(t), line)
    uses = set(s1) | set(s2) | {r.to_square, r.from_square}
    if k == "blocked":
        b = b1.copy(stack=False)
        b.remove_piece_at(c["b"])
        return b if b.is_valid() else None
    if k in ("line", "cleared", "ray"):
        spots, need = [c["a"]], None
    elif k in ("defender", "unprotected"):
        need = c["s"] if k == "defender" else c["t"]
        spots = [s for s in chess.SQUARES if b1.piece_at(s) is None]
    else:
        return None
    lines = set()
    for q in uses:
        for s in uses:
            lines |= set(chess.SquareSet(chess.between(q, s)))
    # a guard put back may close no line the change itself did not: not on the square he left, nor between r's square and his king
    lines.add(u.from_square)
    if b1.king(me) is not None:
        lines |= set(chess.SquareSet(chess.between(r.to_square, b1.king(me))))
    x_king = b1.king(not me)
    for pt in (P, N, B, R):
        for s in spots:
            if b1.piece_at(s) is not None or (pt == P and chess.square_rank(s) in (0, 7)):
                continue
            b = b1.copy(stack=False)
            b.set_piece_at(s, chess.Piece(pt, me))
            hit = b.attacks(s)
            if x_king in hit or not b.is_valid():
                continue
            if need is None:
                if pt != R and any(q in hit for q in uses):       # the last kind tried is put whatever it guards
                    continue
                return b
            if need not in hit or s in lines or any(q in hit for q in uses if q != need) or b.is_attacked_by(not me, s):
                continue
            return b
    return None


def cause(cs: list[dict], it: dict, line: EV1.Line, t: dict, w: dict | None, net: int, search: V.Search) -> tuple[int | None, list[dict]]:
    """COST-6 C: the first change that the tactic needs (its index), or None; with what each test said. A mate is needed no less than a gain."""
    b0, u, _b1 = boards(it)
    r = line.moves[0]
    tests = []
    for i, c in enumerate(cs):
        b = undone(c, b0, u, line, t)
        if b is None:
            tests.append({"kind": c["kind"], "test": "none"})
            return i, tests
        s = search(b, r) if r in b.legal_moves else None
        works = s is not None and same_tactic(b, s, t, w["type"] if w else None, net)
        tests.append({"kind": c["kind"], "test": "still works" if works else "stopped", "fen": b.fen()})
        if not works:
            return i, tests
    return None, tests


def best_does_too(best: chess.Move | None, c: dict) -> bool:
    """Decided on half A (item 37: "opens the b-file", which the best move did too): the stored best move leaves the same square and opens
    the same line, so the line is not what his move did wrong. (Lines only: a best move that gives up the same guard may stop the
    punishment another way, item 24.)"""
    if best is None or c["kind"] not in ("line", "ray") or best.from_square != c["a"]:
        return False
    return best.to_square not in chess.SquareSet(chess.between(c["q"], c["s"]))


def lost_already(b0: chess.Board, u: chess.Move) -> bool:
    """The piece u moved could be won where it stood (the exchange there, with the turn passed): u did not put it en prise."""
    return b0.is_attacked_by(not b0.turn, u.from_square) and SE.exchange(b0, u.from_square, not b0.turn) > 0


def guard_matters(c: dict, b0: chess.Board, u: chess.Move, line: EV1.Line, w: dict, net: int) -> bool:
    """COST-6 E (control_new's item 8, "19. Qe2 blocks your bishop's guard of your rook on f1, which allows 19... Ng3 … winning it for a knight"): a guard of the
    piece won is the cause only where, with his piece back where it stood, the exchange on that square would win X less than the sentence says."""
    s = {"unprotected": c.get("t"), "defender": c.get("s"), "blocked": c.get("s")}.get(c["kind"])
    after = line.boards[1]
    if s is None or s != w["sq"] or after.piece_type_at(s) != w["type"] or after.piece_at(u.to_square) is None or after.color_at(u.to_square) != b0.turn \
            or after.piece_at(u.from_square) is not None:
        return True
    b = after.copy(stack=False)
    b.remove_piece_at(u.to_square)
    b.set_piece_at(u.from_square, b0.piece_at(u.from_square))
    return SE.exchange(b, s, line.x) < net


def blocked(b0: chess.Board, u: chess.Move, b1: chess.Board, close: list[int]) -> dict | None:
    """u stepped onto the line between a bishop, rook or queen of his and a piece of his (or r's square) it guarded."""
    b = u.to_square
    if CAUSE and b0.piece_type_at(u.from_square) == K:       # a king in the way is named as the king's square (`changes`)
        return None
    for s in close:
        if s == b or b1.piece_type_at(s) == K:
            continue
        for q in b0.attackers(b0.turn, s):
            if q != u.from_square and b1.piece_type_at(q) in (B, R, Q) and b in chess.SquareSet(chess.between(q, s)) \
                    and not _guards(b1, q, s):
                p = b1.piece_at(s)
                return {"kind": "blocked", "piece": b1.piece_type_at(q), "q": q, "s": s, "b": b,
                        "guarded": p.piece_type if p is not None and p.color == b0.turn else None}
    return None


def _shut(b1: chess.Board, u: chess.Move, r: chess.Move) -> bool:
    """The guard u blocked on r's square mattered: with u's piece lifted off the line the capture back wins more."""
    def back(b: chess.Board) -> int:
        c = b.copy(stack=False)
        pc = c.remove_piece_at(r.from_square)
        c.set_piece_at(r.to_square, pc)
        return max(0, SE.exchange(c, r.to_square, not pc.color))
    lifted = b1.copy(stack=False)
    lifted.remove_piece_at(u.to_square)
    return r.to_square != u.to_square and r.from_square != u.to_square and back(lifted) > back(b1)


# ── the verdict (X5) ─────────────────────────────────────────────────────────────────────────────────────────────────────


def same_tactic(root: chess.Board, s: dict, t: dict, w_type: int | None, net: int) -> bool:
    """(ii): the same tactic wins on the fresh line from *root* (r first): its kind and the piece it wins, a net at most 1 smaller."""
    line = EV1.make_line(root.fen(), s["pv"], root.turn)
    sc = V.pawns(s)
    for tt in TC.find_all(line):
        if tt["kind"] != t["kind"] or tt["i"] != t["i"]:
            continue
        if t["kind"] == "mate":
            return True
        g = TC.gain(line, tt, sc)
        if g is None:
            continue
        w = won(line, tt, g)
        if w is not None and w["type"] == w_type and int(g["net"]) >= net - 1:
            return True
    own = plain(line, sc) or (new_kind(line, sc) if t.get("new") else None)
    if own is not None and own[0]["kind"] == t["kind"]:
        w = won(line, *own)
        return w is not None and w["type"] == w_type and int(own[1]["net"]) >= net - 1
    return False


def tried(b1: chess.Board, r: chess.Move, it: dict, search: V.Search) -> dict:
    """The searches: r and the best move after his move, with the turn passed, and after the stored best move."""
    ab, ar = V.pair(search, b1, r)
    out: dict = {"after": {"best": ab, "r": ar}}
    pb = V.null_board(it["fen"])
    if pb is None:
        out["pass"] = None
    else:
        out["pass"] = {"fen": pb.fen(), "best": search(pb), "r": None}
        if r in pb.legal_moves:
            out["pass"]["best"], out["pass"]["r"] = V.pair(search, pb, r)
    out["best"] = None
    if it.get("best") and it["best"] != it["uci"]:
        bb = chess.Board(it["fen"])
        bb.push(chess.Move.from_uci(it["best"]))
        if not bb.is_game_over():
            out["best"] = {"fen": bb.fen(), "r": search(bb, r) if r in bb.legal_moves else None}
    return out


def verdict(tr: dict, t: dict, w_type: int | None, net: int, margin: float | None = None) -> str:
    """"allowed", or why not: "untestable" (he was in check), "already there" (r works with the turn passed), "as good already" (another
    move of X's was worth as much), "also after the best move"."""
    m = MARGIN if margin is None else margin
    if tr["pass"] is None:
        return "untestable"
    now = win_prob(tr["after"]["r"]["cp"], tr["after"]["r"]["mate"])

    def works(p: dict | None) -> bool:
        if p is None or p["r"] is None:
            return False
        return V.wp(p["r"]) >= now - m or same_tactic(chess.Board(p["fen"]), p["r"], t, w_type, net)
    if works(tr["pass"]):
        return "already there"
    if BEST_TOO and V.wp(tr["pass"]["best"]) >= now - m:
        return "as good already"
    if works(tr["best"]):
        return "also after the best move"
    return "allowed"


# ── the sentence (X8) ────────────────────────────────────────────────────────────────────────────────────────────────────


def _what(c: dict) -> str:
    s = chess.square_name(c["s"])
    return f"your {NAME[c['guarded']]} on {s}" if c.get("guarded") else s


def change_clause(c: dict) -> str:
    k = c["kind"]
    at = lambda key: chess.square_name(c[key])  # noqa: E731
    if k == "king":
        return f"puts your king on {at('b')}"
    if k == "cleared":
        return f"takes your {NAME[c['piece']]} off {at('a')}"
    if k == "put":
        return f"puts your {NAME[c['piece']]} on {at('b')}"
    if k == "unprotected":
        return f"leaves your {NAME[c['piece']]} on {at('t')} unguarded"
    if k == "defender":
        if c.get("guarded"):
            return f"leaves {_what(c)} unguarded" if c.get("alone") else f"takes a guard away from {_what(c)}"
        return f"stops guarding {_what(c)}"
    if k == "line":
        return f"opens {SE.direction(c['q'], c['s'])} for their {NAME[c['slider']]} on {at('q')}"
    if k == "ray":
        return f"opens {SE.direction(c['q'], c['s'])} to your {NAME[c['behind']]} on {at('s')}"
    if k == "blocked":
        return f"blocks your {NAME[c['piece']]}'s guard of {_what(c)}"
    raise ValueError(k)


def paid(w: dict, own: int | None) -> str:
    """" for a bishop": what X gives back on the window, and the piece his move had just taken (its type), so that no net is overstated."""
    if not w.get("priced", True):
        return ""
    gave = list(w["gave"]) + ([EV1.LETTER[own]] if own and not w.get("ledger") else [])
    return " for " + SE._some(gave) if gave else ""


def tactic_words(how: str, t: dict, w: dict | None, c: dict, line: EV1.Line, mate_n: int | None, hit: int | None,
                 own: int | None = None) -> str:
    """The tactic, as what r does ("forking your king and your rook")."""
    r = line.moves[0]
    if how == "mate":
        tail = {"back rank": " on the back rank", "smothered": " with a smothered mate"}.get(t.get("pattern") or "", "")
        return ("mate" if (mate_n or 1) == 1 else f"mating in {mate_n}") + tail
    if how == "fork":
        ts = sorted(((int(s), int(p)) for s, p in t["targets"]), key=lambda q: -VALUE[q[1]] if q[1] != K else -100)
        return "forking " + SE._and([HI.one(line.boards[t["i"] + 1], s, p) for s, p in ts])
    if how == "pin":
        return f"pinning {HI.one(line.boards[t['i'] + 1], t['square'], t['pinned'])} to your king"
    if how == "skewer":
        a, b = HI.skewered(t, line)
        after = line.boards[t["i"] + 1]
        return f"skewering {HI.one(after, a, t['front'])} and {HI.one(after, b, t['back'])}"
    if how == "discovered":
        return "a discovered check" if t.get("check") else f"uncovering an attack on {HI.one(line.boards[t['i'] + 1], t['victim_square'], t['victim'])}"
    assert w is not None
    if how == "mate threat":
        return f"threatening mate on {chess.square_name(t['mate'])} and winning your {NAME[w['type']]}" + paid(w, own)
    if how == "hits":
        ts = sorted(t["targets"], key=lambda q: -VALUE[q[1]])
        if len(ts) > 1:
            return "hitting " + SE._and([f"your {NAME[p]} on {chess.square_name(s)}" for s, p in ts])
        return f"hitting your {NAME[w['type']]} on {chess.square_name(w['sq'])} and winning it" + paid(w, own)
    if how == "hanging":
        named = c.get("t") if c["kind"] == "unprotected" else c.get("s") if c.get("guarded") else c.get("b")
        won = "winning it" if named == w["sq"] and c["kind"] != "line" else f"winning your {NAME[w['type']]}"
        won += paid(w, own)
        return won + (f" and hitting your {NAME[line.boards[1].piece_type_at(hit)]} on {chess.square_name(hit)}" if hit is not None else "")
    if how == "takes and hits":
        took = line.boards[0].piece_type_at(r.to_square)
        return f"taking your {NAME[took]} and hitting your {NAME[w['type']]} on {chess.square_name(w['sq'])}"
    raise ValueError(how)


def read_tactic(line: EV1.Line, t: dict, g: dict | None) -> tuple[str, dict, dict | None] | str:
    """The tactic said on r, by WHY-NOW-2's rules (`sentence.say`): (how, the tactic, what it wins), or the reason there is none."""
    r = line.moves[0]
    if t["kind"] == "mate":
        return "mate", t, None
    if t["i"] != 0 and not (LATER and t["i"] == 2):
        return "the tactic is on a later move"
    w = won(line, t, g)
    if w is None:
        return "no gain to say"
    if t["i"]:
        ok = SE.names_won(t, w) and w["net"] >= min(SE.enough(t, w), VALUE[w["type"]])
        if ok and t["kind"] == "discovered":
            ok = SE.uncovered(t, line.boards[t["i"] + 1], line.moves[t["i"]], line.x)
        return (t["kind"], t, w) if ok and t["kind"] != "hanging" else "no gain to say"
    if t["kind"] in ("hits", "mate threat") or t.get("plain"):
        return t["kind"], t, w
    for tt in TC.find_all(line):
        if tt["i"] == 0 and tt["kind"] != "mate" and SE.names_won(tt, w) and w["net"] >= min(SE.enough(tt, w), VALUE[w["type"]]) \
                and (tt["kind"] != "discovered" or SE.uncovered(tt, line.boards[1], r, line.x)):
            return tt["kind"], tt, w
    after = line.boards[1]
    if w["j"] > 0 and line.boards[0].is_capture(r) and w["sq"] in after.attacks(r.to_square) \
            and after.piece_type_at(w["sq"]) == w["type"] and SE.exchange(after, w["sq"], line.x) > 0:
        return "takes and hits", SE.pseudo(w), w
    return "no gain to say"


def say(it: dict, pu: dict, pick: int = 0) -> dict:
    """Everything read off the boards, with the *pick*th change that fits: {"sentence", "change", "named", "tactic", "won", "net", "marks"} or {"silent": reason}."""
    b0, u, b1 = boards(it)
    line, t, g = pu["line"], pu["tactic"], pu.get("gain")
    r = line.moves[0]
    got = read_tactic(line, t, g)
    if isinstance(got, str):
        return {"silent": got}
    how, tn, w = got
    net = None
    mate_n = None
    if how == "mate":
        mate = it["score_after"][1]
        if line.boards[1].is_checkmate():
            mate_n = 1
        elif mate is not None and mate < 0:
            mate_n = -mate
        else:
            return {"silent": "no mate in the stored score"}
    else:
        net = int(g["net"]) - taken_by(b0, u)
        if net < (NET_AFTER_CAPTURE if b0.is_capture(u) else NET_MIN):
            return {"silent": "wins too little"}
        if net == 1:
            # half A, round A2 ("11. d5 puts your pawn where 11... exd5 wins it", the pawn back five moves later): one pawn is said only
            # when it is still up at the end of the stored line
            end = EV1.settled(CE.cut_line(line, len(line.moves)))
            if EV1.balance(end, line.x) - EV1.balance(b1, line.x) - taken_by(b0, u) < 1:
                return {"silent": "the pawn comes back"}
        if it.get("drop") is not None and net < DROP_SHARE * it["drop"]:
            return {"silent": "does not explain the drop"}
        if tn.get("new") == "count" and (it.get("drop") is None or it["drop"] < COUNT_SHARE * net):
            return {"silent": "the drop does not hold the count"}
        if PRICE:
            last = end_net(it, line)
            if last < (NET_AFTER_CAPTURE if b0.is_capture(u) else NET_MIN):
                return {"silent": "the gain comes back"}
            if how in ("hits", "hanging", "takes and hits", "mate threat"):
                # the words "winning it (for …)" are the ledger's: the tactic's window where the stored line ends no lower (control_new's item 1: "for a
                # pawn" where the line gives a second), else the whole line; the piece named must be in it
                led = ledger(it, line, max(t["i"] + 4, t.get("capture", t["i"]) + 2) if last >= net else None)
                if led is None or EV1.LETTER[w["type"]] not in led[0]:
                    return {"silent": "the words do not add up"}
                w = {**w, "gave": led[1], "ledger": True}
                if PRICE_PROVEN:
                    # EXPLAIN-FIX-2 D (owner, 2026-12-26): the price is said only where the whole stored line, to its settled end, gives the same one
                    whole = ledger(it, line)
                    w["priced"] = whole is not None and whole[1] == led[1] and EV1.LETTER[w["type"]] in whole[0]
    if how != "mate" and b0.is_capture(u) and w is not None \
            and VALUE[w["type"]] - (0 if w.get("ledger") else taken_by(b0, u)) - sum(VALUE[SE.TYPE[p]] for p in w["gave"]) < NET_AFTER_CAPTURE:
        # half A, round A2 ("19. Bxd6+ puts your bishop where 19... cxd6 wins it for a bishop"): the piece named, less what he took and
        # what X gave, is an even trade; the net comes from somewhere the sentence does not say
        return {"silent": "the words do not add up"}
    if CAUSE and w is not None and w["j"] > 0 and how in ("pin", "hits", "discovered") and hit_before(b0, u, w, line.x, net or 0):
        return {"silent": "the piece was lost already"}
    if PRICE and how == "hanging" and b0.is_capture(u) and w is not None and w["sq"] == u.to_square and VALUE[w["type"]] - taken_by(b0, u) < NET_AFTER_CAPTURE:
        # round m5.1's 11 ("25... Bxh3 puts your bishop where 26. Qxh3 wins it for a pawn", a bishop just taken there): an even trade, whatever falls later
        return {"silent": "the words do not add up"}
    fits = changes(b0, u, line, tn, chess.Move.from_uci(it["best"]) if it.get("best") else None)
    near = [c for c in fits if c["near"]] or (fits if FAR else [])
    if CAUSE and w is not None and w["j"] > 0:
        near = [c for c in near if guard_matters(c, b0, u, line, w, net or 0)]
    if not near:
        return {"silent": "no change named"}
    # X7 as built: of several that fit, WHY-NOW's order decides (choice.out: 12 of half A's 40 have more than one, 12 marked true)
    c = near[pick]
    hit = SE.hits(b1, r, line) if how == "hanging" else None
    own = b0.piece_type_at(u.to_square) if b0.is_capture(u) and not b0.is_en_passant(u) else (P if b0.is_en_passant(u) else None)
    words, more = HI.name_all(how, tn, w, line, tactic_words(how, tn, w, c, line, mate_n, hit, own), hit)
    lead = f"which allows {SE.numbered(b1, r)}"
    if tn["i"]:
        lead = f"which leads to {SE.numbered(line.boards[tn['i']], line.moves[tn['i']])}"
    s = f"{SE.numbered(b0, u)} {change_clause(c)}, {lead}, {words}."
    if c["kind"] == "put" and how == "hanging" and w is not None and w["sq"] == c["b"]:
        s = f"{SE.numbered(b0, u)} puts your {NAME[c['piece']]} where {SE.numbered(b1, r)} wins it{paid(w, own)}."
        hit, more = None, []                                   # these words name no second piece, so none is marked
    if how in ("hits", "mate threat"):
        how_m, tm = "fork", tn if how == "hits" else {**tn, "targets": [(w["sq"], w["type"])]}
    else:
        how_m, tm = "takes and hits" if how == "hanging" and hit is not None else how, tn
    mk = SE.marks(c if c["kind"] in SE.CHANGED else {"kind": "put", "b": u.to_square}, tm, w, u, r, line, how_m, hit)
    mk.pop("their", None)
    # SHIP-2 D: every piece named is marked, and the move allowed is an arrow
    if how == "skewer" and not tn["i"]:
        more = [*(s for s in HI.skewered(tn, line) if line.boards[1].piece_type_at(s) not in (None, K)), *more]      # both pieces the words name
    if w is not None and w["j"] == 0 and not tn["i"] and b1.piece_at(w["sq"]) is not None and w["sq"] == r.to_square and how != "discovered":
        more = [w["sq"], *more]                                # the piece the reply wins outright, as today's cards mark it
    elif not tn["i"] and b1.is_capture(r) and b1.piece_at(r.to_square) and (
            "taking your " in words or chess.square_name(r.to_square) in change_clause(c) or SE.exchange(b1, r.to_square, line.x) > 0):
        more = [r.to_square, *more]                            # what a fork or a hit takes on the way
    mk["red"] += [q for q in dict.fromkeys(map(chess.square_name, more)) if q not in mk["red"]]
    if mk["yellow"] in mk["red"]:
        mk["yellow"] = None
    mk["reply"] = [chess.square_name(r.from_square), chess.square_name(r.to_square)] if tn["i"] == 0 else None
    if c["kind"] == "blocked" and c["s"] != r.to_square:
        mk["yellow"] = chess.square_name(c["s"]) if chess.square_name(c["s"]) not in mk["red"] else None
    return {"sentence": s, "change": c, "fits": fits, "near": near, "named": tn.get("new") or how, "tactic": tn, "won": w, "net": net, "marks": mk}


def reply_stands(it: dict) -> bool:
    """X9, the adjacent-ply check: r is ply N+1's stored best move; played, it is not labelled an error."""
    if not it["after"]:
        return False
    r = it["after"][0]
    if it.get("reply_best") not in (None, r):
        return False
    return not (it.get("reply") == r and it.get("reply_label") in ("inaccuracy", "mistake", "miss", "blunder"))


def draft(it: dict) -> dict:
    """`judge` up to its searches: the sentence that could be said, or {"silent": reason}. No engine."""
    pu = punishment(it)
    if "silent" in pu:
        return {k: v for k, v in pu.items() if k != "line"}
    if not reply_stands(it):
        return {"silent": "the adjacent-ply check"}
    out = say(it, pu)
    if "silent" in out:
        return {**out, "tactic0": TC.to_json(pu["tactic"])}
    return {**out, "pu": pu}


def judge(it: dict, search: V.Search) -> dict:
    """One item end to end. "silent" always says at which step it stopped; the searches are made only for a sentence that could be said."""
    out = draft(it)
    if "silent" in out:
        return out
    pu = out.pop("pu")
    _b0, _u, b1 = boards(it)
    tn = out["tactic"]
    tr = tried(b1, pu["line"].moves[0], it, search)
    v = verdict(tr, out["tactic"], out["won"]["type"] if out["won"] else None, out["net"] or 0)
    out.update(verdict=v, tried=tr, tactic=TC.to_json(out["tactic"]), tactic0=TC.to_json(pu["tactic"]))
    near = out.pop("near", [])
    if v == "allowed" and CAUSE:
        i, tests = cause(near, it, pu["line"], pu["tactic"] if out["won"] is None else tn, out["won"], out["net"] or 0, search)
        out["cause"] = tests
        if i is None:
            v = "the change is not the cause"
        elif i:
            again = say(it, pu, i)
            out.update({k: again[k] for k in ("sentence", "change", "marks")})
    if v != "allowed":
        out["said_if"] = out.pop("sentence")
        out["silent"] = v
    elif CONTRAST and it.get("best"):
        out["sentence"] = contrast(it, out["sentence"])
    return out


def contrast(it: dict, s: str) -> str:
    """X8: "… ; 15. Qe2 does not." (the verdict tried r after the stored best move: the tactic does not win there)."""
    b0 = chess.Board(it["fen"])
    return s[:-1] + f"; {SE.numbered(b0, chess.Move.from_uci(it['best']))} does not."

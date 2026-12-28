"""CHAIN-1: one silent mistake end to end (EXPLANATIONS.md "CHAIN-1", H1 to H8). `drafts` reads the stored lines (no engine); `judge` proves the first that holds.

An item is one stored move of his: {"fen", "uci", "best", "pv" (the stored best line), "after" (the stored line after his move), "sb", "sa" ([cp, mate], his view),
"prev" ([fen, uci] of the move before), "reply", "reply_label", "reply_best" (the next ply), "next" (his next move)}.
"""
from __future__ import annotations

import chess

from zugzwang.core.chain import board as BD
from zugzwang.core.chain import prove as PR
from zugzwang.core.chain import words as WO
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.why_now import sentence as SE

#: H6: the piece named, less what is given for it, is at least this share of the drop in pawns (H7: chosen on half A, 2026-12-27, of 0.5, 0.67 and 0.75)
SHARE = 0.5
CLIP = 10.0
ERRORS = ("inaccuracy", "mistake", "miss", "blunder")
#: H11, the stop rule after round 3 (2026-12-27): the kinds that missed a bar in the last round they had an item in, off by name: ("near" or "chain", kind). A move whose
#: first proven sentence is of such a kind is silent: no second sentence, that no marker saw, speaks in its place. SHIP-3 C2 (2026-12-27) added "lure": 0 of 5 true, for a check
#: only drives the king off a piece, and draws nothing away; and by its last round near "discovered" (5 of 6, 9 of 11 over both).
#: Near "takes" (8 of 9 in the last round, 14 of 15 over both) was off for a day and is on by his word (2026-12-28, EXPLANATIONS.md "SHIP-3")
OFF: frozenset = frozenset({("near", "guard"), ("near", "discovered"), ("chain", "guard"), ("chain", "mate threat"), ("chain", "trap"), ("chain", "lure")})


def _pawns(s) -> float | None:
    cp, mate = s
    if mate is not None:
        return CLIP if mate > 0 else -CLIP
    return None if cp is None else max(-CLIP, min(CLIP, cp / 100.0))


def drop(it: dict) -> float | None:
    a, z = _pawns(it["sb"]), _pawns(it["sa"])
    return None if a is None or z is None else a - z


def _lines(it: dict):
    """(role, x's line from its first move, x's balance to count from)."""
    b0 = chess.Board(it["fen"])
    b1 = b0.copy(stack=False)
    b1.push_uci(it["uci"])
    # a line that mates is not a piece won: the piece would not be the real reason (half A's 32.Rcc7, 25.Re8+)
    if it["after"] and not b1.is_game_over() and not (it["sa"][1] is not None and it["sa"][1] <= 0):
        stands = it.get("reply_best") in (None, it["after"][0]) and not (it.get("reply") == it["after"][0] and it.get("reply_label") in ERRORS)
        if stands:
            yield "lost", EV1.make_line(b1.fen(), it["after"], b1.turn), EV1.balance(b0, not b0.turn)
    if it["pv"] and it["pv"][0] != it["uci"] and it["pv"][0] == it.get("best") and not (it["sb"][1] is not None and it["sb"][1] > 0):
        yield "missed", EV1.make_line(it["fen"], it["pv"], b0.turn), EV1.balance(b0, b0.turn)


def recapture(it: dict, sq: int) -> int | None:
    """The piece of his that the piece on *sq* has just taken there."""
    if not it.get("prev"):
        return None
    pb, pm = chess.Board(it["prev"][0]), chess.Move.from_uci(it["prev"][1])
    return pb.piece_type_at(pm.to_square) if pm.to_square == sq and pm in pb.legal_moves and pb.is_capture(pm) and not pb.is_en_passant(pm) else None


def _he_takes_it(it: dict, piece: int, sq: int, first: str) -> bool:
    """H5, missed: his own move takes that piece, or wins as much, or the piece still falls to him on his next move (round 1: 14.exd4 h6 15.bxc6), or *first*, the
    move missed, is still there on his next move; or he wins one like it within two moves, or takes it with his next move of the game."""
    b = chess.Board(it["fen"])
    me = b.turn
    ln = EV1.make_line(it["fen"], [it["uci"], *it["after"]], me)
    if b.is_capture(ln.moves[0]) and SE.exchange(b, ln.moves[0].to_square, me) >= 2 and BD.worth(b.piece_type_at(ln.moves[0].to_square)) >= BD.LEAST \
            and PR.settled(b, [it["uci"]], me) - EV1.balance(b, me) >= BD.worth(piece):
        return True
    # (round 2's 27...gxf5: he took a bishop, a piece as good as the knight he left, and lost a pawn for it)
    if b.is_capture(ln.moves[0]) and BD.worth(b.piece_type_at(ln.moves[0].to_square)) >= BD.worth(piece) and PR.settled(b, [it["uci"]], me) - EV1.balance(b, me) >= BD.need(piece):
        return True
    if len(ln.moves) > 2 and ln.moves[2].uci() == first:
        return True
    if len(ln.moves) > 2:
        s = ln.moves[1].to_square if ln.moves[1].from_square == sq else sq
        if ln.moves[2].to_square == s and ln.boards[2].is_capture(ln.moves[2]) and SE.exchange(ln.boards[2], s, me) >= 2:
            return True
    # the checker's 31...Nc5+ 32.Ke2 Nxa6 (a rook with his next move), 17...Nf3+ (the bishop still falls two moves later)
    if len(ln.moves) > 2 and ln.boards[2].is_capture(ln.moves[2]) and PR.settled(b, [m.uci() for m in ln.moves[:3]], me) - EV1.balance(b, me) >= BD.worth(piece):
        return True
    s = sq
    for j, m in enumerate(ln.moves[:5]):
        if j % 2 == 0 and m.to_square == s and ln.boards[j].is_capture(m) and SE.exchange(ln.boards[j], s, me) >= 2:
            return True
        if j % 2 and (m.to_square == s or m.from_square == s and ln.boards[j].is_capture(m)):
            break                                         # (taken after it took something is a trade: 7.Qxg7 Qf6 8.Qg3 Bxc3+ 9.bxc3)
        if j % 2 and m.from_square == s:
            s = m.to_square
    for j in range(0, min(len(ln.moves), 5), 2):
        if ln.boards[j].is_capture(ln.moves[j]) and ln.boards[j].piece_type_at(ln.moves[j].to_square) == piece and (
                j == 0 or EV1.balance(EV1.settled(ln), me) - EV1.balance(b, me) >= BD.need(piece)):
            return True
    if it.get("next") and it.get("reply"):
        n = chess.Board(it["fen"])
        n.push_uci(it["uci"])
        r, m = chess.Move.from_uci(it["reply"]), chess.Move.from_uci(it["next"])
        s = r.to_square if r.from_square == sq else sq
        n.push(r)
        return m.to_square == s and n.is_capture(m)
    return False


def _other_goes(it: dict, role: str) -> bool:
    """Two points or more change hands on the item's other line: what he wins on the best line, or loses after his own move, is part of the drop too."""
    b = chess.Board(it["fen"])
    me = b.turn
    ln = EV1.make_line(it["fen"], it["pv"] if role == "lost" else [it["uci"], *it["after"]], me)
    # at the line's end and after its first two and four moves, each exchange played out (half A's 16.Qxf7+ Nxf7 gives the queen's price back only at move 26)
    ucis = [m.uci() for m in ln.moves]
    return not ucis or any(abs(PR.settled(b, ucis[:n], me) - EV1.balance(b, me)) >= 2 for n in (2, 4, len(ucis)))


def _answered(line) -> bool:
    """The piece is taken and the other side wins about as much elsewhere at once: the capture alone is not the story (6.Nxd5 Nxd5 7.Bxd8 Bb4+, 26...cxb3 27.Rxc8)."""
    if len(line.moves) < 2:
        return False
    b, m = line.boards[1], line.moves[1]
    piece = BD.worth(line.boards[0].piece_type_at(line.moves[0].to_square))
    return m.to_square != line.moves[0].to_square and b.is_capture(m) and SE.exchange(b, m.to_square, not line.x) >= max(2, piece - 1)


def _stands(line, t: dict, unit: int) -> int:
    """Where the piece stands before x's first move."""
    return line.moves[1].from_square if t["i"] == 2 and line.moves[1].to_square == unit else unit


def _nearer(it: dict, line, t: dict) -> bool:
    """A cause nearer than the move he missed (the checker's list, 2026-12-27): both moves promote the same pawn, or the best one promotes to less than a queen; the piece
    he should have moved is the one his own line loses where it stands (19.Rd8 axb5; round 3's 26...h5 27.Kxe3); his own move hits the same things (17...Bd4+), or he
    plays the same step later in his own line and wins such a piece with it (45.Rc7+ Kxc7 46.Bg3; 6.Bd3 d6 7.h3 c5 8.g4, 11.gxh5)."""
    b, u, m = chess.Board(it["fen"]), chess.Move.from_uci(it["uci"]), line.moves[0]
    if m.promotion and (m.promotion != chess.QUEEN or u.promotion):
        return True
    ln = EV1.make_line(it["fen"], [it["uci"], *it["after"]], b.turn)
    if t["kind"] != "takes" and u.from_square != m.from_square and BD.worth(b.piece_type_at(m.from_square)) >= BD.LEAST and any(
            q.to_square == m.from_square and ln.boards[j].is_capture(q) and SE.exchange(ln.boards[j], q.to_square, not b.turn) >= 2 for j, q in enumerate(ln.moves[:4]) if j % 2):
        return True
    step = line.moves[t["i"]]
    wins = [n for n, q in enumerate(ln.moves) if n % 2 == 0 and ln.boards[n].is_capture(q) and ln.boards[n].piece_type_at(q.to_square) in t["pieces"]]
    if t["kind"] != "takes" and any(q.uci() == step.uci() and ln.boards[n].piece_type_at(q.from_square) == line.boards[t["i"]].piece_type_at(step.from_square)
                                    and any(w > n for w in wins) for n, q in enumerate(ln.moves) if n and n % 2 == 0):
        return True
    after = ln.boards[1]
    return t["i"] == 0 and t["kind"] == "fork" and all(s in after.attacks(u.to_square) for s in t["targets"]) and (not t["king"] or u.to_square in after.checkers())


def _best_loses(it: dict, least: int) -> bool:
    """The best move's line loses as much within its first moves (round 1's 17.Re4, a rook that was attacked already)."""
    b = chess.Board(it["fen"])
    me = b.turn
    ucis = it["pv"][:4]
    return bool(ucis) and EV1.balance(b, me) - PR.settled(b, ucis, me) >= least


def _best_loses_too(it: dict, piece: int) -> bool:
    """The best line loses a piece like it and never gets it back: at its fourth move, its sixth and its end."""
    b = chess.Board(it["fen"])
    me, ucis = b.turn, it["pv"]
    return bool(ucis) and min(EV1.balance(b, me) - PR.settled(b, ucis[:n], me) for n in (4, 6, len(ucis))) >= BD.worth(piece)


def _held(line, base: int, j: int = 0) -> bool:
    """x stays up from the capture *j* on: not a piece that is won back a move or two later (round 1's 6.Bxf7+ Kxf7 7.Ng5+ and 8.Qxg4), nor a trade (31...Rf6 32.Rxd7+ Ke8
    33.Qxf6 Kxd7, a rook each)."""
    ucis = [m.uci() for m in line.moves]
    return all(PR.settled(line.boards[0], ucis[:n], line.x) - base >= 2 for n in range(j + 1, min(len(ucis), j + (4 if j else 6)) + 1) if line.boards[n - 1].is_capture(line.moves[n - 1]))


def _not_the_tactic(line, t: dict, b0: chess.Board, u: chess.Move) -> bool:
    """Round 1's faults, each silent: the piece that plays the tactic is taken at once (27...Qxd4+ 28.Rxd4), or its own capture is worth as much (20.exd8=R+); the mate was
    threatened already (x was in check); the pin stood before his move (31...Be6); the guard taken is worth as much as what it guards (31.Qxc5)."""
    i, k = t["i"], t["kind"]
    b, m = line.boards[i], line.moves[i]
    if k in ("takes", "lure"):
        return False
    if k not in ("guard", "discovered") and len(line.moves) > i + 1 and line.moves[i + 1].to_square == m.to_square and not (
            len(line.moves) > i + 2 and line.moves[i + 2].to_square == m.to_square
            and (PR.settled(line.boards[i], [q.uci() for q in line.moves[i:i + 3]], line.x) - EV1.balance(b, line.x) >= 2
                 or any(s in line.boards[i + 3].attacks(m.to_square) for s in t["targets"]))):
        return True                                       # (taken and taken back for more is the tactic working: 18.Be6 Qxe6 19.Qxe6; not 21...Nxg3+ 22.fxg3 Qxg3)
    if i == 2 and k != "guard" and b.is_capture(m) and BD.worth(b.piece_type_at(m.to_square)) >= max(BD.worth(p) for p in t["pieces"]):
        return True
    if k == "mate threat" and b.is_check():
        return True
    if k == "guard":
        return BD.worth(b.piece_type_at(t["guard"])) >= min(BD.worth(p) for p in t["pieces"])
    if k == "pin" and line.x != b0.turn:
        s = t["targets"][0]
        if i == 0 and s != u.to_square and not b.is_pinned(not line.x, s):
            return True                                   # (the move that attacks it makes the pin itself: "your pinned bishop" was not, 20...Kd7 21.Rd1)
        if i == 2 and line.moves[1].to_square == s:
            s = line.moves[1].from_square
        return s != u.to_square and b0.is_pinned(b0.turn, s)
    return False


def _plainer(line, t: dict, base: int, unit: int) -> bool:
    """Round 2's faults, each silent: x's first move has won material already (19...Bf6 20.Bxf6); the piece "drawn away" is only attacked (32.Bxa5), or the piece that
    draws it stands on the king and the target at once, a plain fork (20...Qxc3+); the piece behind a skewer falls to another piece (43.Qg6+); the guard's taker is
    taken by the piece it guarded (35.exf7 Bxf7)."""
    i, k, mv = t["i"], t["kind"], line.moves
    if i == 2 and PR.settled(line.boards[0], [m.uci() for m in mv[:2]], line.x) - base >= 2:
        return True
    if k == "lure":                                       # (its index is the capture: the move that draws is the one before)
        m, a, after = mv[i - 2], mv[i - 1], line.boards[i - 1]
        return a.to_square != m.to_square and (not after.is_check() or unit in after.attacks(m.to_square))
    if len(mv) <= i + 1:
        return False
    m, a = mv[i], mv[i + 1]
    if k == "skewer":
        take = next((q for q in mv[i + 2::2] if q.to_square == unit), None)
        return take is not None and take.from_square != m.to_square
    return k == "guard" and a.to_square == m.to_square and a.from_square in t["targets"]


def _for_a_minor(line, piece: int) -> bool:
    """A rook taken by a knight or a bishop that is taken back at once."""
    m = line.moves[0]
    return piece == chess.ROOK and line.boards[0].piece_type_at(m.from_square) in (chess.KNIGHT, chess.BISHOP) and len(line.moves) > 1 and line.moves[1].to_square == m.to_square


def drafts(it: dict) -> list[dict]:
    """The sentences that could be said, in the order they are tried: near before chain, what he lost before what he missed."""
    d = drop(it)
    out = []
    for role, line, base in _lines(it):
        seen = set()
        for i in (0, 2):
            if i == 2 and (len(line.moves) < 3 or not BD.forcing(line, 0) or BD.wins_outright(line)):
                break
            whole = EV1.balance(EV1.settled(line), line.x) - base
            for t in BD.find(line, i):
                got = BD.falls_at(line, t)
                if got is None or _not_the_tactic(line, t, chess.Board(it["fen"]), chess.Move.from_uci(it["uci"])) or t["kind"] == "takes" and (i == 2 or _answered(line)) or i == 0 and t["kind"] != "takes" and BD.wins_outright(line):
                    continue
                j, unit = got
                if _plainer(line, t, base, unit):
                    continue
                piece = t["pieces"][t["targets"].index(unit)]
                net = whole
                back = recapture(it, line.moves[0].to_square) if role == "missed" and i == 0 and t["kind"] == "takes" else None
                least = BD.need(piece)
                if j and (not _held(line, base, j) or role == "lost" and _best_loses_too(it, piece)) or role == "missed" and _nearer(it, line, t):
                    continue
                if j == 0:                                        # an even trade is no loss, whatever falls later (half A's 23.Nxc4)
                    first = PR.settled(line.boards[0], [line.moves[0].uci()], line.x) - base
                    net = min(net, first)
                    if not _held(line, base) or role == "lost" and _best_loses(it, 2):
                        continue
                    if t["kind"] == "takes" and _for_a_minor(line, piece):
                        least = 2
                if net < least or d is None:
                    continue
                share = min(net, BD.worth(piece)) / d if d > 0 else 1.0
                # H6, narrowed on half A: where nothing else goes on either line, the piece is the drop whatever the score makes of it (55.Kxg5 in a pawn ending)
                alone = i == 0 and whole <= BD.worth(piece) + 1 and not _other_goes(it, role)
                if share < SHARE and not alone:
                    continue
                if role == "missed" and _he_takes_it(it, piece, _stands(line, t, unit), line.moves[0].uci()):
                    continue
                span = "near" if i == 0 and j <= 2 else "chain"
                if (span, t["kind"]) in seen:
                    continue
                seen.add((span, t["kind"]))
                out.append({"role": role, "span": span, "kind": t["kind"], "tactic": t, "line": line, "base": base, "capture": j, "unit": unit, "piece": piece,
                            "net": net, "back": back, "need": least, "share": round(share, 2), "alone": alone})
    out.sort(key=lambda q: (q["span"] == "chain", q["role"] == "missed"))
    return out


def prove(it: dict, dr: dict, many, test) -> str | None:
    """H4, H5: None where the draft holds (it gains "fell", the targets that fall in one branch or another), else why not."""
    line, t = dr["line"], dr["tactic"]
    p = PR.Proof(line.x, dr["base"], many)
    i, j = t["i"], dr["capture"]
    if j == 0:
        ok = p.kept(line.boards[1], dr["need"])
    else:
        # the targets as they stand after x's first move: each traced back over the other side's answer
        now = {}
        for s in t["targets"]:
            q = s
            if i == 2 and line.moves[1].to_square == q:
                q = line.moves[1].from_square
            now[s] = q
        if t["kind"] == "lure":
            now = {t["targets"][0]: t["targets"][0]}
        ok = p.falls(line.boards[1], now, j // 2)
    if not ok:
        return p.why or "not proven"
    dr["fell"] = sorted(p.fell) or [dr["unit"]]
    dr["branches"] = p.branches
    if len(t["targets"]) == 1 and dr["fell"] != [dr["unit"]]:
        return "another piece falls"
    if dr["role"] == "lost" and i == 2 and PR.step_was_there(it["fen"], line.moves[2], t["pieces"], j - 2, test):
        return "the step was there before his move"
    if dr["role"] == "lost":
        return PR.his_doing(it["fen"], it["uci"], it.get("best"), line.moves[0], dr["piece"], j, test,
                            itself=dr["fell"] == [chess.Move.from_uci(it["uci"]).to_square])
    return None


def judge(it: dict, many, test) -> dict:
    """The first draft that holds, with its sentence and marks; else {"silent": why, "tried": [...]}."""
    tried = []
    for dr in drafts(it):
        why = prove(it, dr, many, test)
        if why is None:
            said = WO.say(it, dr)
            if said is not None and (dr["span"], dr["kind"]) in OFF:
                return {"silent": f"off: {dr['span']} {dr['kind']}", "tried": tried}
            if said is not None:
                return {**{k: dr[k] for k in ("role", "span", "kind", "piece", "capture", "net", "share", "alone", "fell", "branches")}, **said, "tried": tried}
            return {"silent": "no words", "tried": tried}
        tried.append([dr["role"], dr["span"], dr["kind"], why])
    return {"silent": tried[0][-1] if tried else "no tactic", "tried": tried}

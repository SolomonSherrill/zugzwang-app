"""CHAIN-1 H8: the sentence, and the board's marks. One sentence, two clauses at most; every move printed is on the board's line. SHIP-3 V2 (his note on 8...d5,
2026-12-27: "we do kind of need to say why d5 is necessarily wrong here"): where the move he played goes for the same pieces, the board and his own stored line say why it
fails, in two short sentences (`too_early`, `same_idea`); not proven, the sentence stays as he approved it."""
from __future__ import annotations

import chess

from zugzwang.core.chain import board as BD
from zugzwang.core.chain import prove as PR
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.why_now import sentence as SE

NAME = SE.NAME


def num(b: chess.Board, m: chess.Move) -> str:
    """"9...Qf6", as the cards print a move."""
    return SE.numbered(b, m).replace(". ", ".")


def run(line, upto: int) -> str:
    """The line's first moves: "10.Bg5 Qg6 11.Nh4"."""
    return " ".join(num(b, m) if b.turn == chess.WHITE or i == 0 else b.san(m) for i, (b, m) in enumerate(zip(line.boards, line.moves)) if i <= upto)


def one(b: chess.Board, s: int, own: str) -> str:
    """"your rook", with its square where two of the kind stand on the board."""
    p = b.piece_type_at(s)
    two = len(b.pieces(p, b.color_at(s))) > 1
    return f"{own} {NAME[p]}" + (f" on {chess.square_name(s)}" if two else "")


def _all(b: chess.Board, squares: list[int], own: str, king: bool) -> str:
    got = sorted(squares, key=lambda s: -BD.worth(b.piece_type_at(s)))
    if not king and len(got) > 1 and len({b.piece_type_at(s) for s in got}) == 1:
        return f"{own} {NAME[b.piece_type_at(got[0])]}s on " + SE._and([chess.square_name(s) for s in sorted(got)])
    words = ([f"{own} king"] if king else []) + [one(b, s, own) for s in got]
    # "your queen and rook", not "your queen and your rook"
    return SE._and([w if i == 0 else w.removeprefix(own + " ") for i, w in enumerate(words)])


def _comes_back(line, j: int) -> bool:
    """V's second move after the capture *j* takes a piece, more than x's move between them took on that square."""
    if len(line.moves) <= j + 3 or not line.boards[j + 3].is_capture(line.moves[j + 3]):
        return False
    a, m = line.moves[j + 2], line.moves[j + 3]
    got = BD.worth(line.boards[j + 3].piece_type_at(m.to_square) or chess.PAWN)
    had = BD.worth(line.boards[j + 2].piece_type_at(a.to_square) or chess.PAWN) if a.to_square == m.to_square and line.boards[j + 2].is_capture(a) else 0
    return got - had >= BD.LEAST


def _paid(line, j: int, dr: dict) -> str | None:
    """" for a knight": the piece that took is taken back at once, or V's move just before took one, or its next takes another for nothing (24...Rxd3 25.Kxe2; SHIP-3 C2); it is worth less
    than the one it took, and the line's settled end agrees. "": nothing came back. None, and the clause is left out (words only: a true gain can lose it too, where queens come off, 17...Qxe4 18.Qxe4 fxe4): as much came back, or a piece came back a move later, or the end is more than a pawn under what was taken and no price
    explains it (10...Qxc4 11.e5 Nbd7 12.exf6: "you lose your bishop" would say too much)."""
    m, gave, piece = line.moves[j], None, BD.worth(dr["piece"])
    nxt = line.moves[j + 1] if j + 1 < len(line.moves) else None
    if nxt is not None and nxt.to_square == m.to_square:
        gave = line.boards[j + 1].piece_type_at(m.to_square)
        if SE.VALUE[gave] >= piece:
            return None
    else:
        if j and line.boards[j - 1].is_capture(line.moves[j - 1]):
            gave = line.boards[j - 1].piece_type_at(line.moves[j - 1].to_square)
        elif nxt is not None and line.boards[j + 1].is_capture(nxt) and not (j + 2 < len(line.moves) and line.moves[j + 2].to_square == nxt.to_square):
            gave = line.boards[j + 1].piece_type_at(nxt.to_square)
        if gave is not None and BD.worth(gave) >= piece:
            return None
        if gave is not None and BD.worth(gave) < BD.LEAST:
            gave = None
    if gave is None:
        return "" if dr["net"] >= piece - 1 and not _comes_back(line, j) else None
    # (15...Re7 16.Bxe7 Qxe7 looks like a rook for a bishop, and the queen falls next: no price)
    return f" for a {NAME[gave]}" if dr["net"] <= piece - SE.VALUE[gave] + 2 else None


def m_checks(line, i: int) -> bool:
    """x's move *i* gives check with the piece it moves."""
    after = line.boards[i + 1]
    return after.is_check() and line.moves[i].to_square in after.checkers()


def say(it: dict, dr: dict) -> dict | None:
    line, t, role = dr["line"], dr["tactic"], dr["role"]
    b0, u = chess.Board(it["fen"]), chess.Move.from_uci(it["uci"])
    i, j, kind = t["i"], dr["capture"], t["kind"]
    b, after = line.boards[i], line.boards[i + 1]
    lost = role == "lost"
    own = "your" if lost else "the"
    x = "White" if line.x else "Black"
    me, r = num(b0, u), num(line.boards[0], line.moves[0])
    cap = num(line.boards[j], line.moves[j])
    sure = len(dr["fell"]) == 1                       # the same piece falls whatever the answer
    unit = dr["fell"][0] if sure else dr["unit"]
    what = one(b if kind in ("takes", "lure") else after, dr["unit"], own)
    # the moves: a tactic on the first move is printed with it, one on the second with the moves that lead to it
    moves = run(line, i)
    targets = t["targets"] if len(t["targets"]) <= 3 else sorted(t["targets"], key=lambda s: -BD.worth(after.piece_type_at(s)))[:3]
    end = ""
    if kind not in ("takes", "lure") and i == 0 and sure and unit == dr["unit"] and j == i + 2:
        paid = _paid(line, j, dr)
        if paid is not None:                          # (22.Qa3 Bxb4+ 23.Qxb4 Nxb4: "you lose your queen" without the bishop would say too much)
            end = f": you lose {what}{paid} ({cap})" if lost else f" and wins {what}{paid} ({cap})"
    if kind == "takes":
        sq = chess.square_name(dr["unit"])
        p = NAME[dr["piece"]]
        paid = _paid(line, 0, dr) or ""
        if lost and u.to_square == dr["unit"]:
            s = f"{me} puts your {p} where {r} wins it{paid}."
        elif lost:
            s = f"{me} lets {x} take your {p} on {sq}{paid}: {r}."
        elif dr["back"] == dr["piece"]:
            s = f"{me} misses {r}, which takes the {p} back{paid}."
        else:
            s = f"{me} misses {r}, which takes the {'loose ' if t['loose'] else ''}{p}" + ("" if t["loose"] else f" on {sq}") + paid + "."
    elif kind == "fork":
        who = _all(after, targets, own, t["king"])
        if i == 0:
            s = f"{me} lets {x} fork {who} with {r}{end}." if lost else f"{me} misses {r}, which forks {who}{end}."
        else:
            s = f"{me} lets {x} fork {who}: {moves}." if lost else f"{me} misses {moves}, forking {who}."
    elif kind == "discovered":
        if t["king"] and len(targets) > 1 and m_checks(line, i):
            return None                               # the mover gives the check itself: no check is uncovered (32...Rg8 33.Bxa7+)
        who = _all(after, targets, own, False)
        if t["king"] and len(targets) == 1:
            act = ("uncover a check and hit " if targets[0] in t["direct"] else "check and uncover an attack on ") + who
        elif t["king"]:
            act = f"uncover a check and hit {who}"
        else:
            act = f"hit {who} at once"
        third = act.replace("check and uncover ", "checks and uncovers ").replace("uncover a check", "uncovers a check").replace(" and hit ", " and hits ")
        if act.startswith("hit "):
            third = "hits " + act.removeprefix("hit ")
        if i == 0:
            s = f"{me} lets {x} {act} with {r}{end}." if lost else f"{me} misses {r}, which {third}{end}."
        else:
            s = f"{me} lets {x} {act}: {moves}." if lost else f"{me} misses {moves}, which {third}."
    elif kind == "trap":
        who = one(after, dr["unit"], own)
        if lost:
            s = f"{me} lets {x} trap {who}: {moves}."
        else:
            s = f"{me} misses {moves}, which traps {who}."
    elif kind == "pin":
        p = one(after, dr["unit"], own)
        if lost and i == 0:
            into = u.to_square == dr["unit"]
            s = f"{me} walks into a pin on your king: {r} attacks the {NAME[dr['piece']]} and it can't move." if into else \
                f"{me} lets {x} attack your pinned {p.removeprefix(own + ' ')}: {r}, and it can't move."
        elif lost:
            s = f"{me} lets {x} win {p}, pinned to your king: {moves}."
        else:
            s = f"{me} misses {moves}, which attacks {p}, pinned to the king."
    elif kind == "skewer":
        front = one(after, t["front"], own) if after.piece_type_at(t["front"]) != chess.KING else f"{own} king"
        back = one(after, dr["unit"], own)
        if lost:
            s = f"{me} lets {x} skewer {front} and {back.removeprefix(own + ' ')}: {moves}, and the {NAME[dr['piece']]} behind falls."
        else:
            s = f"{me} misses {moves}, which skewers {front} and {back.removeprefix(own + ' ')}."
    elif kind == "guard":
        g = f"{NAME[b.piece_type_at(t['guard'])]}"
        if lost:
            s = f"{me} lets {x} take the {g} that guards {what}: {moves}."
        else:
            s = f"{me} misses {moves}, which takes the {g} that guards {what}."
    elif kind == "mate threat":
        who = _all(after, targets, own, False)
        q = chess.square_name(t["mate"])
        if lost:
            s = f"{me} lets {x} threaten mate on {q} and hit {who} at once" + (f" with {r}{end}." if i == 0 else f": {moves}.")
        else:
            s = f"{me} misses {moves}, which threatens mate on {q} and " + (end.removeprefix(" and ") if end and len(targets) == 1 else f"hits {who}{end}") + "."
    elif kind == "lure":
        g = NAME[line.boards[i].piece_type_at(t["guard"])]
        if lost:
            s = f"{me} lets {x} draw your {g} away from {what}: {moves}."
        else:
            s = f"{me} misses {r}, which draws the {g} away from {what} ({cap})."
    else:
        return None
    if lost:
        return {"sentence": s, "marks": marks(it, dr)}
    if (got := too_early(it, dr)) is not None:
        return {"sentence": got[0], "marks": {**marks(it, dr), "red": got[1]}, "why": "too early"}
    why = same_idea(it, dr)
    return {"sentence": s, "marks": marks(it, dr)} if why is None else {"sentence": f"{s} {why}", "marks": marks(it, dr), "why": "the same idea"}


def _wins_nothing(it: dict) -> bool:
    """On his own stored line he is never more than a pawn up on the board before his move, over his first three moves of it."""
    b, ucis = chess.Board(it["fen"]), [it["uci"], *it["after"]]
    base = EV1.balance(b, b.turn)
    return len(ucis) > 2 and all(PR.settled(b, ucis[:n], b.turn) - base <= 1 for n in (3, 5, 7))


def _away(b1: chess.Board, r: chess.Move) -> str | None:
    """The reply moves a piece that was hit: how it gets away, where that is more than stepping aside."""
    if b1.gives_check(r):
        return "gets away with check"
    p = b1.piece_type_at(r.to_square) if b1.is_capture(r) and not b1.is_en_passant(r) else None
    return f"gets away and takes the {NAME[p]}" if p else None


def too_early(it: dict, dr: dict) -> tuple[str, list[str]] | None:
    """The right idea in the wrong order: his move is the step that makes the missed chain's fork, it forks two pieces already, and the reply shows why it is too
    early: "8...d5 forks the bishop and knight too early: 9.Nxf6+ gets away with check. First 8...Nxe4 9.Nxe4 d5 wins a piece.". (the sentence, the squares he forks)."""
    line, t = dr["line"], dr["tactic"]
    b0, u = chess.Board(it["fen"]), chess.Move.from_uci(it["uci"])
    step = line.moves[t["i"]]
    if t["i"] != 2 or t["kind"] != "fork" or (u.from_square, u.to_square) != (step.from_square, step.to_square) or b0.piece_type_at(u.from_square) != line.boards[2].piece_type_at(step.from_square):
        return None
    own = EV1.make_line(it["fen"], [it["uci"], *it["after"]], b0.turn)
    his = next((q for q in BD.find(own, 0) if q["kind"] == "fork" and not q["king"]), None)
    if his is None or len(own.moves) < 2 or not _wins_nothing(it):
        return None
    b1, r = own.boards[1], own.moves[1]
    if r.from_square in his["targets"]:
        how = _away(b1, r)
    else:
        how = f"takes the {NAME[b1.piece_type_at(u.to_square)]}" if r.to_square == u.to_square else None
    if how is None:
        return None
    kinds = [NAME[b1.piece_type_at(s)] for s in sorted(his["targets"], key=lambda s: -BD.worth(b1.piece_type_at(s)))]
    if len(kinds) != 2:
        return None
    who = f"both {kinds[0]}s" if kinds[0] == kinds[1] else f"the {kinds[0]} and {kinds[1]}"
    if kinds == ["knight", "bishop"]:
        who = "the bishop and knight"
    fell = {BD.worth(p) for p in t["pieces"]}
    wins = "a piece" if fell == {3} else f"the {NAME[dr['piece']]}" if len(dr["fell"]) == 1 and dr["fell"][0] == dr["unit"] else None
    if wins is None:
        return None
    return (f"{num(b0, u)} forks {who} too early: {num(b1, r)} {how}. First {run(line, 2)} wins {wins}.",
            [chess.square_name(s) for s in his["targets"]])


def same_idea(it: dict, dr: dict) -> str | None:
    """Another move at the same piece: his move hits it too, where it could not be won before, and the reply answers that: "10.Bb5 hits the knight too, but 10...c6 drives
    the bishop away."."""
    line, t = dr["line"], dr["tactic"]
    b0, u = chess.Board(it["fen"]), chess.Move.from_uci(it["uci"])
    me = b0.turn
    q = line.moves[1].from_square if t["i"] == 2 and line.moves[1].to_square == dr["unit"] else dr["unit"]
    own = EV1.make_line(it["fen"], [it["uci"], *it["after"]], me)
    if len(own.moves) < 3 or not _wins_nothing(it):
        return None
    b1, r, b2, nxt = own.boards[1], own.moves[1], own.boards[2], own.moves[2]
    if b0.is_capture(u) or b1.piece_at(q) is None or b1.color_at(q) == me or q not in b1.attacks(u.to_square) or SE.exchange(b0, q, me) > 0 or SE.exchange(b1, q, me) < 2:
        return None
    mine, what = NAME[b1.piece_type_at(u.to_square)], one(b1, q, "the")
    if r.from_square == q:
        how = None                                        # (12...Nc6 13.Nxc6 bxc6 is a trade: it got away only where it cannot be won on its new square)
        if r.to_square != u.to_square and SE.exchange(b2, r.to_square, me) <= 0:
            how = f"it {_away(b1, r) or 'just moves away'}: {num(b1, r)}"
    elif r.to_square == u.to_square:
        same = b1.piece_type_at(r.from_square) == b1.piece_type_at(u.to_square) and nxt.to_square == u.to_square
        how = f"{num(b1, r)} trades the {mine}s" if same else None
    else:
        left = own.boards[3].piece_at(q) is None or SE.exchange(own.boards[3], q, me) <= 0
        drives = u.to_square in b2.attacks(r.to_square) and SE.exchange(b2, u.to_square, not me) > 0 and nxt.from_square == u.to_square and not b2.is_capture(nxt)
        how = f"{num(b1, r)} drives the {mine} away" if drives and left else None
    return None if how is None else f"{num(b0, u)} hits {what} too, but {how}."


def marks(it: dict, dr: dict) -> dict:
    """SHIP-2 D's marks, on the board after his move: the reply as the red arrow (the missed move as the green one), the pieces won or trapped in red."""
    line, t = dr["line"], dr["tactic"]
    b1 = chess.Board(it["fen"])
    b1.push_uci(it["uci"])
    r = line.moves[0]
    now = []
    for s in t["targets"]:
        q = line.moves[1].from_square if t["i"] == 2 and line.moves[1].to_square == s else s
        if b1.piece_at(q) is not None and b1.color_at(q) != line.x and b1.piece_type_at(q) != chess.KING:
            now.append(chess.square_name(q))
    arrow = [chess.square_name(r.from_square), chess.square_name(r.to_square)]
    return {"red": now, "yellow": None, "check": [], "reply": arrow if dr["role"] == "lost" else None, "missed": arrow if dr["role"] == "missed" else None}

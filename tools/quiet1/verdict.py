"""QUIET-1 B3, B4: one verdict per item and its claim (EXPLANATIONS.md "QUIET-1", Q6, Q7). No engine: it reads the facts (families.facts).

RULES holds every choice Q6 makes on half A. holds(r) names every family that holds under them; verdict(r) the first by ORDER, or None.
"""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.quiet1 import common as Q  # noqa: E402

FAMILIES = ("tempo", "driven", "break", "centre", "develop", "stop", "square")
#: Q6, frozen on half A's marks (round A, marks/choice.out) before any half-B item was drawn. develop 8/20, stop 6/20 and square 6/20 "the
#: real reason" there, and no condition with a usable sample brought one to 0.60: they never speak
RULES: dict = {"order": FAMILIES, "speaks": ("tempo", "driven", "break"), "m": 0.05, "s": 0.5,
               "share": 0.2}
#: round 2 (after round 1's marks; each only fires less, weighed on rounds A and 1h together: marks/joint.out): centre no longer speaks (7 of 13);
#: the Lichess round (after round 2 on his games; marks/joint2.out, rounds A, 1h and 2h): share from 0.35 to 0.2, and the three marked "2h" below.
#: round 3 (marks/joint3.out, all rounds so far): the lines marked "r3" below.
#: "share" = how much of the gap the one reply to P explains (stop's "without" over y): at or over it, a tempo is not the reason


def real_threat(t: dict | None) -> bool:
    return bool(t) and t["answered"] and t["how"] in ("moves", "guards")


def h_tempo(r: dict) -> bool:
    t, p = r["f"]["tempo"]["b"], r["f"]["tempo"]["p"]
    return real_threat(t) and not (real_threat(p) and p["net"] > t["net"] - 2)


def h_driven(r: dict) -> bool:
    d = r["f"]["driven"]
    return bool(d) and d["answered"] and not d["after_b"] and d["moved"] and not d["takes"] and d.get("target") != "king"


def h_break(r: dict) -> bool:
    b, p = r["f"]["pawn"]["b"], r["f"]["pawn"]["p"]
    return bool(b.get("new")) and not p.get("new")


def h_centre(r: dict) -> bool:
    b, p = r["f"]["pawn"]["b"], r["f"]["pawn"]["p"]
    return bool(b.get("centre")) and not p.get("centre") and not h_break(r)


def h_develop(r: dict) -> bool:
    return bool(r["f"]["develop"]["b"]) and not r["f"]["develop"]["p"]


def h_square(r: dict) -> bool:
    return bool(r["f"]["square"]["b"]) and not r["f"]["square"]["p"]


def h_stop(r: dict) -> bool:
    s = r["f"]["stop"]
    return (s["illegal"] or s["worse"] >= RULES["m"]) and s["without"] is not None and s["without"] >= RULES["s"] * r["y"] and not s["capture"]


HOLDS = {"tempo": h_tempo, "driven": h_driven, "break": h_break, "centre": h_centre, "develop": h_develop, "stop": h_stop, "square": h_square}


def holds(r: dict) -> list[str]:
    return [f for f in FAMILIES if HOLDS[f](r)]


def silenced(r: dict, fam: str) -> bool:
    """The silencing conditions of Q6: round A's (marks/choice.out), then round 1's (marks/joint.out)."""
    p0 = chess.Board(r["fen"])
    bu, pu = r["a"][0], r["b"][0]
    if fam in ("break", "centre") and hits_piece(p0, bu):
        return True                                         # the pawn hits a piece too: that is nearer, and the tempo family's to say
    if fam == "centre":
        return has_centre(p0)                               # it "takes the centre" only where the mover had no pawn there yet
    if fam == "break":
        return r["phase"] != "opening" or r["y"] >= 0.10    # 2h: a large loss is what the played move did, not the break it left out
    if fam == "driven":
        if not also(r, "driven"):
            return True                                     # 2h: said only where the better move's own use can be said too
        d = r["f"]["driven"]
        return (hit_after_too(p0, r) or "+" in d["answer_san"] or r["phase"] == "endgame" or d["target"] not in ("knight", "bishop")
                or chess.parse_square(d["target_sq"]) not in targets(after(p0, pu), r["b"][1])      # the reply itself has to hit it
                or hits_piece(p0, bu) or h_break(r) or h_tempo(r))                                  # the better move has a louder point
    if fam == "tempo":
        t = r["f"]["tempo"]["b"]
        a = after(p0, bu)
        mover = p0.piece_type_at(chess.Move.from_uci(bu).from_square)
        if (mover == chess.QUEEN or (t["mate"] or 0) > 2                                            # r3: a queen's hit is mostly an offer to trade; a far mate cannot be seen
                or sum(a.piece_type_at(s) not in (chess.PAWN, chess.KING) for s in targets(p0, bu)) > 1       # r3: two pieces hit, one named
                or (set(t["targets"]) & targets(p0, bu) and not also(r, "tempo"))):                  # r3: a bare hit was called "only the tempo"
            return True
        if any(u[:2] == r["a"][1][:2] and u[2:4] == r["a"][1][2:4] for u in r["b"][1:4:2]):
            return True                                     # 2h: their piece makes the same move after P too: no time was gained
        flank = p0.piece_type_at(chess.Move.from_uci(bu).from_square) == chess.PAWN and chess.square_file(chess.Move.from_uci(bu).to_square) in (0, 1, 6, 7)
        if not set(t["targets"]) & targets(p0, bu) and (t["useful_reply"] or t.get("i")):
            return True                                     # not a direct attack: the reply was a useful move anyway, or the gain comes later
        return ((r["f"]["stop"]["without"] or 0) >= RULES["share"] * r["y"] or t.get("target") == "rook"     # a rook hit is mostly a fight for a file
                or bool(set(t["targets"]) & targets(p0, pu)) or (flank and t.get("target") == "bishop"))      # a flank pawn's question to a bishop
    return False


def targets(b: chess.Board, u: str) -> set[int]:
    """The enemy squares the moved piece attacks after the move."""
    a = after(b, u)
    return set(chess.SquareSet(a.attacks_mask(chess.Move.from_uci(u).to_square) & a.occupied_co[a.turn]))


def opened(p0: chess.Board, u: str) -> str | None:
    """The mover's bishop the move opens the way for (two more squares or more), by its square."""
    from tools.quiet1.families import reach
    a = after(p0, u)
    best = max(((reach(a, s) - reach(p0, s), s) for s in p0.pieces(chess.BISHOP, p0.turn) if s != chess.Move.from_uci(u).from_square), default=(0, 0))
    return chess.square_name(best[1]) if best[0] >= 2 else None


def opens(p0: chess.Board, u: str) -> set[str]:
    """Every bishop of the mover's that the move gives a square more or better."""
    from tools.quiet1.families import reach
    a = after(p0, u)
    return {chess.square_name(s) for s in p0.pieces(chess.BISHOP, p0.turn) if s == chess.Move.from_uci(u).from_square or reach(a, s) > reach(p0, s)}


def also(r: dict, fam: str) -> str:
    """What else the better move does at once, as a verb phrase after "and", or nothing (round 2: "the claim names only half")."""
    p0, u = chess.Board(r["fen"]), r["a"][0]
    d = r["f"]["develop"]["b"]
    if d and d["kind"] == "castles":
        return "castles"
    if d and d["kind"] == "develops":
        return f"develops the {d['piece']}"
    if fam != "break" and r["f"]["pawn"]["b"].get("centre") and not has_centre(p0):
        return "takes the centre"
    o = opened(p0, u)
    return f"opens the way for the bishop on {o}" if o and o not in opens(p0, r["b"][0]) else ""     # r3: not where the played move opens it too


def let(r: dict) -> str:
    """What the played move lets the reply do to a piece of the mover's, or nothing."""
    d = r["f"]["driven"]
    p0 = chess.Board(r["fen"])
    if not h_driven(r) or hit_after_too(p0, r) or "+" in d["answer_san"] or chess.parse_square(d["target_sq"]) not in targets(after(p0, r["b"][0]), r["b"][1]):
        return ""
    return f", and it lets {d['r_san']} hit the {d['target']} on {d['target_sq']}"


def after(b: chess.Board, u: str) -> chess.Board:
    a = b.copy(stack=False)
    a.push_uci(u)
    return a


def hits_piece(p0: chess.Board, u: str) -> bool:
    a, to = after(p0, u), chess.Move.from_uci(u).to_square
    return any(a.piece_type_at(s) not in (chess.PAWN, chess.KING) for s in chess.scan_forward(a.attacks_mask(to) & a.occupied_co[a.turn]))


def has_centre(p0: chess.Board) -> bool:
    c = p0.turn
    return any((chess.square_rank(s) if c else 7 - chess.square_rank(s)) >= 3 and chess.square_file(s) in (3, 4) for s in p0.pieces(chess.PAWN, c))


def hit_after_too(p0: chess.Board, r: dict) -> bool:
    """The reply to P, played after B, attacks the same kind of piece there too."""
    pb, u = after(p0, r["a"][0]), chess.Move.from_uci(r["b"][1])
    if u not in pb.legal_moves:
        return False
    ab = after(pb, r["b"][1])
    names = {"knight": 2, "bishop": 3, "rook": 4, "queen": 5, "pawn": 1}
    return any(ab.piece_type_at(s) == names.get(r["f"]["driven"]["target"]) for s in chess.scan_forward(ab.attacks_mask(u.to_square) & ab.occupied_co[p0.turn]))


def verdict(r: dict) -> str | None:
    hs = holds(r)
    return next((f for f in RULES["order"] if f in RULES["speaks"] and f in hs and not silenced(r, f)), None)


def claim(r: dict, fam: str) -> str:
    p0 = chess.Board(r["fen"])
    bu, pu = r["a"][0], r["b"][0]
    B, P = Q.san(p0, bu), Q.san(p0, pu)
    pb = p0.copy(stack=False)
    pb.push_uci(bu)
    f = r["f"]
    more = also(r, fam)
    if fam == "tempo":
        t = f["tempo"]["b"]
        reply = Q.san(pb, r["a"][1])
        plus = f" and {more}" if more else ""
        hit = t["targets"] and t["targets"][0] in targets(p0, bu) and t.get("target") not in (None, "king") and t["kind"] in ("capture", "hanging", "discovered")
        if hit:
            return (f"The better move {B} attacks the {t['target']} on {t['target_sq']}{plus} at once, so they must spend a move on the {t['target']} ({reply}); "
                    f"the played move {P} makes no such threat{let(r)}.")
        what = f"mate in {t['mate']}" if t["mate"] else f"{t['san']}, which would win material"
        return (f"The better move {B} threatens {what}{plus and ',' + plus}, so they must spend a move on it ({reply}); "
                f"the played move {P} makes no such threat{let(r)}.")
    if fam == "driven":
        d = f["driven"]
        tail = f"the better move {B} {more} and gives {d['r_san'].split()[-1]} nothing to hit" if more else f"after the better move {B} that does not happen"
        return (f"The played move {P} lets {d['r_san']} hit the {d['target']} on {d['target_sq']}, which must spend a move ({d['answer_san']}); {tail}.")
    if fam == "break":
        x = f["pawn"]["b"]
        s = " and ".join(x["new"])
        k = pb.king(pb.turn)
        king = " while their king is still in the centre" if chess.square_file(k) in (3, 4) and pb.fullmove_number > 5 else ""
        plus = f" and {more}" if more else ""
        return (f"The better move {B} challenges their pawn{'s' if len(x['new']) > 1 else ''} on {s} with a pawn{plus} at once{king}; "
                f"the played move {P} does not{let(r)}.")
    if fam == "centre":
        return f"The better move {B} takes the centre with a pawn right away; the played move {P} does not."
    if fam == "develop":
        d = f["develop"]["b"]
        if d["kind"] == "castles":
            return f"The better move {B} castles right away; the played move {P} neither castles nor develops a piece."
        if d["kind"] == "develops":
            return f"The better move {B} develops the {d['piece']} right away; the played move {P} develops nothing."
        return f"The better move {B} opens the way for the {d['piece']} on {d['sq']} ({d['was']} safe squares before, {d['now']} after); the played move {P} does not."
    if fam == "square":
        s = f["square"]["b"]
        if s["kind"] == "outpost":
            return f"The better move {B} puts the {s['piece']} on {s['sq']}, where no pawn can drive it away; the played move {P} does nothing like it."
        return f"The better move {B} puts the rook on the {s['kind'].replace(' file', '')} {s['sq'][0]}-file right away; the played move {P} does not."
    s = f["stop"]
    how = "it is not possible there" if s["illegal"] else "it would be a mistake there"
    return f"The better move {B} stops {s['r_san']} ({how}); after the played move {P} it comes."

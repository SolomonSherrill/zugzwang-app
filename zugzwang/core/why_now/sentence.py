"""WHY-NOW W5 (moved from `tools/whynow/sentences.py`, WHY-NOW-2 Y2) with WHY-NOW-2's fixes (Y3, `rules.FIXES`). No engine.

"Their {u} {change}, so {m} {clause}." for a good move; "… so {m} {past clause}." for a missed chance. With the fixes off, WHY-NOW round
2's sentences exactly. `say` picks the clause and the tactic it names (fixes 2-4 and 7), names the change for it, and returns the
sentence with what the card draws (`marks`).
"""
from __future__ import annotations

from collections import Counter

import chess

from zugzwang.core import claim_truth as CT
from zugzwang.core.cost import events as CE
from zugzwang.core.cost import events1 as EV1

from . import change as CH
from . import rules
from . import tactic as TC

NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
        chess.KING: "king"}
LETTER = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen"}
TYPE = {"p": chess.PAWN, "n": chess.KNIGHT, "b": chess.BISHOP, "r": chess.ROOK, "q": chess.QUEEN}
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth"}
WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}
#: fix 2: the least net a plain gain is said for (a pawn is not said)
PLAIN_MIN = 2


def numbered(board: chess.Board, move: chess.Move) -> str:
    n = board.fullmove_number
    san = board.san(move)
    return f"{n}. {san}" if board.turn == chess.WHITE else f"{n}... {san}"


def sq(s: int) -> str:
    return chess.square_name(s)


def direction(q: int, s: int) -> str:
    if chess.square_file(q) == chess.square_file(s):
        return f"the {chess.FILE_NAMES[chess.square_file(q)]}-file"
    if chess.square_rank(q) == chess.square_rank(s):
        return f"the {ORD[chess.square_rank(q) + 1]} rank"
    return "the diagonal"


def change_clause(c: dict) -> str:
    k = c["kind"]
    if k == "king":
        return f"put the king on {sq(c['b'])}"
    if k == "cleared":
        return f"moved the {NAME[c['piece']]} off {sq(c['a'])}"
    if k == "put":
        if rules.FIXES and c.get("holder") is not None:
            # fix 5 (his #16): "put the queen on the same diagonal as your bishop on g7"
            return (f"put the {NAME[c['piece']]} on the same {CH.direction(c['holder'], c['b'])} as your "
                    f"{NAME[c['holder_piece']]} on {sq(c['holder'])}")
        return f"put the {NAME[c['piece']]} on {sq(c['b'])}"
    if k == "unprotected":
        return f"left the {NAME[c['piece']]} on {sq(c['t'])} unprotected"
    if k == "defender":
        what = f"the {NAME[c['guarded']]} on {sq(c['s'])}" if c.get("guarded") else sq(c["s"])
        if rules.FIXES:
            # fix 6 (his #19): said short; "unguarded" only where nothing of theirs guards it after their move
            return f"left {what} unguarded" if c.get("alone") else f"took away a guard of {what}"
        return f"took the {NAME[c['piece']]} off {sq(c['a'])}, where it guarded {what}"
    if k == "line":
        return f"opened {direction(c['q'], c['s'])} for your {NAME[c['slider']]} on {sq(c['q'])}"
    raise ValueError(k)


def _pieces(letters: list[str]) -> str:
    names = [LETTER[p] for p in letters]
    if len(names) == 1:
        return f"the {names[0]}"
    parts = []
    for n in dict.fromkeys(names):
        k = names.count(n)
        parts.append(f"a {n}" if k == 1 else f"{WORDS.get(k, k)} {n}s")
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _some(letters: list[str]) -> str:
    """"a rook", "a rook and two pawns": the plain gain's pieces, none of them "the"."""
    s = _pieces(letters)
    return s.replace("the ", "a ", 1) if len(letters) == 1 else s


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def mate_clause(t: dict, past: bool, mate_n: int | None) -> str:
    n = mate_n or 1
    pat = t.get("pattern")
    tail = " on the back rank" if pat == "back rank" else (" with a smothered mate" if pat == "smothered" else "")
    if n == 1:
        return ("would have been mate" if past else "is now mate") + tail
    return (f"would have mated in {n}" if past else f"now mates in {n}") + tail


def round2_clause(t: dict, past: bool) -> str | None:
    """WHY-NOW round 2's clause for a tactic other than a mate: only the tactic on his move itself."""
    k = t["kind"]
    if t["i"] != 0:
        return None
    if k == "fork":
        a, b = (NAME[int(t["targets"][0][1])], NAME[int(t["targets"][1][1])])
        return ("would have forked " if past else "now forks ") + f"the {a} and the {b}"
    if k == "pin":
        return ("would have pinned " if past else "now pins ") + f"the {NAME[t['pinned']]} to the king"
    if k == "skewer":
        return ("would have skewered " if past else "now skewers ") + f"the {NAME[t['front']]} and the {NAME[t['back']]}"
    if k == "discovered":
        if t.get("check"):
            return "would have given a discovered check" if past else "now gives a discovered check"
        return ("would have uncovered an attack on " if past else "now uncovers an attack on ") + f"the {NAME[t['victim']]}"
    if k == "hanging":
        return ("would have won" if past else "now wins") + f" the {NAME[t['victim']]} on {sq(t['square'])}"
    raise ValueError(k)


# ── fix 2: what the line wins, and the tactic that wins it ───────────────────────────────────────────────────────────────

def captures(line: EV1.Line, t: dict) -> list[dict]:
    """Every capture on the tactic's window as `tactic.gain` cuts it: {j, x (his), sq, type}."""
    end = max(t["i"] + 4, t.get("capture", t["i"]) + 2)
    w = CE.cut_line(line, min(end, len(line.moves) - 1))
    out = []
    for j, mv in enumerate(w.moves):
        bj = w.boards[j]
        if not bj.is_capture(mv):
            continue
        if bj.is_en_passant(mv):
            s = mv.to_square + (-8 if bj.turn == chess.WHITE else 8)
            pt = chess.PAWN
        else:
            s = mv.to_square
            pt = bj.piece_type_at(s)
        out.append({"j": j, "x": bj.turn == line.x, "sq": s, "type": pt})
    return out


def won(line: EV1.Line, t: dict, g: dict | None) -> dict | None:
    """Fix 2: the most valuable piece of theirs his moves take on the window (the earliest of equal value), with the net taken and given
    from the captures (COST-2's Q9: only where they add up to `tactic.gain`'s net). None where there is no such gain."""
    if not g:
        return None
    caps = captures(line, t)
    took = Counter(chess.piece_symbol(c["type"]) for c in caps if c["x"])
    gave = Counter(chess.piece_symbol(c["type"]) for c in caps if not c["x"])
    net_t, net_g = list((took - gave).elements()), list((gave - took).elements())
    # decided on half A's sample: the won piece is one the line keeps (a queen taken and given back is a trade, not what it wins); the
    # net is the captures', held by the settled net (`tactic.gain`: a promotion on the line is counted there, not here)
    kept = {TYPE[p] for p in net_t}
    mine = [c for c in caps if c["x"] and c["type"] in kept]
    if not mine:
        return None
    best = max(mine, key=lambda c: (VALUE[c["type"]], -c["j"]))
    net_caps = sum(VALUE[TYPE[p]] for p in net_t) - sum(VALUE[TYPE[p]] for p in net_g)
    net = min(net_caps, int(g["net"]))
    # B's checker (1): the plain gain names pieces only where the window's captures add up to the settled net exactly (a piece given
    # back after the cut is not named as won)
    return {**best, "net": net, "took": net_t, "gave": net_g, "plain_ok": bool(g.get("by_captures")) and net_caps == int(g["net"])}


def names_won(t: dict, w: dict) -> bool:
    """Fix 2 (c): the tactic names the piece the line wins."""
    k = t["kind"]
    if k == "fork":
        return any(int(s) == w["sq"] and int(p) == w["type"] for s, p in t["targets"])
    if k == "skewer":
        return w["type"] in (t["front"], t["back"]) and w["j"] >= t["i"]
    if k == "pin":
        # decided on half A's sample: the pinned piece may be taken after it moves along the pin's line (a queen that takes on e1)
        return w["type"] == t["pinned"] and (w["sq"] == t["square"] or w["j"] > t["i"])
    if k == "discovered":
        return w["j"] > t["i"] if t.get("check") else w["j"] == t.get("capture")
    if k == "hanging":
        return w["j"] == 0 and w["sq"] == t["square"]
    return False


def uncovered(t: dict, after: chess.Board, m: chess.Move, x: bool) -> bool:
    """C (the corpus check): a discovered attack is said only where it is on the board right after his move: a check from a piece other
    than the one he moved, or a long-range piece of his attacking the piece named through the square his move left. (The tactic reader
    also counts an attack that opens only when their reply moves a blocker away: a deflection, not a discovered attack.)"""
    if t.get("check"):
        return after.is_check() and any(c != m.to_square for c in after.checkers())
    v = t.get("victim_square")
    if v is None:
        return False
    sliders = after.pieces(chess.BISHOP, x) | after.pieces(chess.ROOK, x) | after.pieces(chess.QUEEN, x)
    return any(q != m.to_square and v in after.attacks(q) and m.from_square in chess.SquareSet(chess.between(q, v)) for q in sliders)


def promotes(line: EV1.Line, t: dict) -> bool:
    """D: a pawn promotes anywhere on the stored line (C 23: the window's count read "two pawns" where the pawn went on to promote and
    win a rook; the plain count is not said where a promotion is on the line)."""
    return any(mv.promotion for mv in line.moves)


def enough(t: dict, w: dict) -> int:
    """Fix 2 (b), decided on half A's sample: "wins the {piece}" (a piece taken by his move) only where the line keeps all of it; a
    fork, skewer, pin or discovered attack where the line keeps the target it names and at least PLAIN_MIN (a knight fork that wins the
    queen for the knight is still the fork; one that wins back only a pawn is not)."""
    return VALUE[w["type"]] if t["kind"] == "hanging" else PLAIN_MIN


def _targets(t: dict) -> str:
    """Fix 4 (his #5): every target, most valuable first; two of a kind by their squares."""
    ts = sorted(((int(s), int(p)) for s, p in t["targets"]), key=lambda x: -VALUE[x[1]] if x[1] != chess.KING else -100)
    kinds = Counter(p for _, p in ts)
    return _and([f"the {NAME[p]} on {sq(s)}" if kinds[p] > 1 else f"the {NAME[p]}" for s, p in ts])


def named_clause(t: dict, past: bool) -> str:
    """The clause of a tactic that names the won piece (fix 2), a fork with every target (fix 4)."""
    k = t["kind"]
    if k == "fork":
        return ("would have forked " if past else "now forks ") + _targets(t)
    return round2_clause(t, past)


def pseudo(w: dict) -> dict:
    """The tactic the change is named for where the clause says the gain: the won piece taken where it is taken."""
    return {"kind": "hanging", "i": 0, "square": w["sq"], "victim": w["type"], "capture": w["j"]}


def say(b0: chess.Board, u: chess.Move, p_now: chess.Board, m: chess.Move, t: dict, line: EV1.Line, g: dict | None, past: bool,
        mate_n: int | None = None, pb: chess.Board | None = None) -> dict:
    """The sentence for one item whose move made it work: {"sentence", "change", "named", "won", "marks"} or {"silent": reason}.
    *t* the tactic that wins (`tactic.winning`), *g* its gain; *mate_n* the fresh mate length; *pb* P_before (fix 3)."""
    if t["kind"] == "mate":
        fits = CH.name(b0, u, line, t)
        if not fits:
            return {"silent": "not named"}
        if mate_n is None:
            return {"silent": "no mate in the fresh search"}
        c = fits[0]
        if rules.MATE_NEEDS:
            # EXPLAIN-FIX F9: the change the mating line needs, not the first that touches a square near it
            j = TC.mate_index(line, t)
            c = CT.mate_change(b0, u, CT.replay(p_now.fen(), [mv.uci() for mv in line.moves]), j) if j is not None else None
            if c is None:
                return {"silent": "the mate does not need the change"}
        return _done(b0, u, p_now, m, c, mate_clause(t, past, mate_n), t, None, line)
    if t["i"] != 0:
        return {"silent": "tactic after the move" if CH.name(b0, u, line, t) else "not named"}
    if not rules.FIXES:
        fits = CH.name(b0, u, line, t)
        if not fits:
            return {"silent": "not named"}
        return _done(b0, u, p_now, m, fits[0], round2_clause(t, past), t, None, line)
    w = won(line, t, g)
    if w is None or w["net"] < PLAIN_MIN:
        return {"silent": "no gain to say"}
    chosen = None
    for tt in TC.find_all(line):
        if tt["i"] == 0 and tt["kind"] != "mate" and names_won(tt, w) and w["net"] >= enough(tt, w) and (
                tt["kind"] != "discovered" or not rules.C_FIXES or uncovered(tt, line.boards[1], m, line.x)):     # C: a deflection
            chosen = tt
            break
    after = line.boards[1]
    if chosen is not None:
        how = chosen["kind"]
    elif (w["j"] > 0 and p_now.is_capture(m) and w["sq"] in after.attacks(m.to_square)
          and after.piece_type_at(w["sq"]) == w["type"]
          and (not rules.HITS_WON or exchange(after, w["sq"], line.x) > 0)):                       # SHIP-1 Z1 (his #7)
        how = "takes and hits"
    elif w["plain_ok"] and not (p_now.is_capture(m) and chess.piece_symbol(p_now.piece_type_at(m.to_square)) not in w["took"]) and (
            not rules.D_FIXES or (not w["gave"] and not promotes(line, t))):                          # D: no "for …", no promotion
        # decided on half A's sample: a plain gain only where his move takes nothing, or takes a piece the line keeps ("Qxg5 would
        # have won a bishop", the knight it took given back, read as nonsense)
        how = "plain"
    else:
        return {"silent": "no gain to say"}
    tn = chosen if chosen is not None else pseudo(w)
    fits = CH.name(b0, u, line, tn)
    if not fits:
        return {"silent": "not named"}
    c = fits[0]
    if c["kind"] == "put" and c.get("holder") is not None and not (how == "hanging" and w["sq"] == c["b"]):
        # decided on half A's sample: fix 5's words only where the clause wins that piece ("so 29. Rxf3 now wins a rook and a pawn"
        # after "put the queen on the same file as your rook on f1" read as the queen won)
        c = {k: v for k, v in c.items() if k not in ("holder", "holder_piece")}
    # fix 3 (round 2's item 32): their piece only moved within a fork that was already there
    if how == "fork" and pb is not None and u.to_square in [int(s) for s, _ in chosen["targets"]] and m in pb.legal_moves:
        bb = pb.copy(stack=False)
        bb.push(m)
        if u.from_square in bb.attacks(m.to_square) and bb.piece_at(u.from_square) == b0.piece_at(u.from_square):
            return {"silent": "fork already there"}
    taken_here = how == "hanging" and w["sq"] == m.to_square
    if how == "hanging":
        hit = hits(p_now, m, line) if taken_here else None
        if hit is not None:
            # fix 4 (his #5, the prompt's words "takes the pawn and hits the rook on a8"): the piece his move now attacks, worth more
            # than the one it took, is named even where the line does not take it (decided for the owner: Y3 asked that it be taken)
            cap = p_now.piece_type_at(m.to_square)
            s = (f"Their {numbered(b0, u)} {change_clause(c)}, so {numbered(p_now, m)} "
                 f"{'would have taken' if past else 'now takes'} the {NAME[cap]} on {sq(m.to_square)} and "
                 f"{'hit' if past else 'hits'} the {NAME[after.piece_type_at(hit)]} on {sq(hit)}.")
            return _pack(s, c, tn, w, u, m, line, "takes and hits", hit=hit)
        if taken_here and c["kind"] == "put" and c.get("holder") is not None and c["b"] == w["sq"]:
            clause = ("would have won" if past else "now wins") + f" the {NAME[w['type']]}"          # fix 5 (his #16)
        elif taken_here and c["kind"] == "put" and c["b"] == w["sq"]:
            # fix 7 (his #8, #20): one short clause
            s = (f"Their {numbered(b0, u)} put the {NAME[c['piece']]} where {numbered(p_now, m)} "
                 f"{'would have won' if past else 'wins'} it.")
            return _pack(s, c, tn, w, u, m, line, how)
        elif taken_here and c["kind"] == "unprotected" and c["t"] == w["sq"]:
            clause = "would have won it" if past else "now wins it"                                   # fix 7
        else:
            clause = round2_clause(chosen, past)
    elif how in ("fork", "skewer", "pin", "discovered"):
        clause = named_clause(chosen, past)
    elif how == "takes and hits":
        cap = p_now.piece_type_at(m.to_square)
        clause = (("would have taken" if past else "now takes") + f" the {NAME[cap]} on {sq(m.to_square)} and "
                  + ("hit" if past else "hits") + f" the {NAME[w['type']]} on {sq(w['sq'])}")       # fix 4 (his #5)
    else:
        clause = ("would have won " if past else "now wins ") + _some(w["took"])
        if w["gave"]:
            clause += " for " + _some(w["gave"])
    s = f"Their {numbered(b0, u)} {change_clause(c)}, so {numbered(p_now, m)} {clause}."
    return _pack(s, c, tn, w, u, m, line, how)


def hits(p_now: chess.Board, m: chess.Move, line: EV1.Line) -> int | None:
    """Fix 4: the most valuable piece of theirs (not the king) his capturing piece attacks after the move, worth more than the piece it
    took; None where there is none. SHIP-1 Z1 (`rules.HITS_WON`, his #7): only one he can win there by the static exchange
    (`exchange` > 0): a piece defended enough is not named (with `rules.HITS_EQUAL`, a piece worth the same as the one taken too)."""
    after = line.boards[1]
    took = p_now.piece_type_at(m.to_square)
    if took is None:
        return None
    best = None
    for s in after.attacks(m.to_square):
        p = after.piece_at(s)
        if p is None or p.color == line.x or p.piece_type == chess.KING:
            continue
        if rules.HITS_WON:
            if (VALUE[p.piece_type] < VALUE[took] if rules.HITS_EQUAL else VALUE[p.piece_type] <= VALUE[took]) \
                    or exchange(after, s, line.x) <= 0:
                continue
        elif VALUE[p.piece_type] <= VALUE[took]:
            continue
        if best is None or VALUE[p.piece_type] > VALUE[after.piece_type_at(best)]:
            best = s
    return best


#: the static exchange's values: the king last, and never taken
_SEE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}


def exchange(board: chess.Board, s: int, side: chess.Color) -> int:
    """SHIP-1 Z1: what *side* wins by taking the piece on *s* (the other side's) and the static exchange that follows: each side
    captures on *s* with its least valuable attacker (x-rays counted as the pieces in front go), either side may stop, a king takes
    only where nothing of the other side's attacks the square any more; pins are not read. Material for *side*, at least what the
    first capture alone gives if the exchange is stopped there by the defender; 0 or less: the piece is defended enough."""
    b = board.copy(stack=False)
    target = b.piece_at(s)
    if target is None or target.color == side:
        return 0

    def least(color: chess.Color) -> int | None:
        atk = sorted(b.attackers(color, s), key=lambda q: _SEE[b.piece_type_at(q)])
        for q in atk:
            if b.piece_type_at(q) == chess.KING and b.attackers(not color, s):
                return None
            return q
        return None

    gains: list[int] = []
    on = _SEE[target.piece_type]
    color = side
    while True:
        q = least(color)
        if q is None:
            break
        gains.append(on)
        piece = b.piece_at(q)
        b.remove_piece_at(q)
        b.set_piece_at(s, piece)
        on = _SEE[piece.piece_type]
        color = not color
    if not gains:
        return 0
    # gains[k]: what the k-th capture takes; fold back, each side stopping where going on loses
    val = 0
    for g in reversed(gains[1:]):
        val = max(0, g - val)
    return gains[0] - val


def _done(b0, u, p_now, m, c, clause, t, w, line) -> dict:
    s = f"Their {numbered(b0, u)} {change_clause(c)}, so {numbered(p_now, m)} {clause}."
    return _pack(s, c, t, w, u, m, line, t["kind"])


# ── the marks the card draws (Y7) ────────────────────────────────────────────────────────────────────────────────────────

#: the square that changed, per kind of change
CHANGED = {"defender": "s", "line": "a", "cleared": "a", "unprotected": "t", "put": "b", "king": "b"}


def _pack(s: str, c: dict, t: dict, w: dict | None, u: chess.Move, m: chess.Move, line: EV1.Line, how: str,
          hit: int | None = None) -> dict:
    return {"sentence": s, "change": c, "named": how, "tactic": t, "won": w, "marks": marks(c, t, w, u, m, line, how, hit)}


def marks(c: dict, t: dict, w: dict | None, u: chess.Move, m: chess.Move, line: EV1.Line, how: str, hit: int | None = None) -> dict:
    """Y7, on the board after his move: their last move (an arrow), the tactic's pieces as red squares (the forked, pinned or won pieces
    still standing there), the square that changed (yellow) where it is not already coloured, and his checks (from, to). Squares by
    name."""
    after = line.boards[1]
    red: list[int] = []
    if how == "fork":
        red = [int(s) for s, p in t["targets"] if int(p) != chess.KING]
    elif how == "pin":
        red = [t["square"]]
    elif how == "discovered" and not t.get("check"):
        red = [t["victim_square"]]
    elif how == "takes and hits" and hit is not None:
        red = [hit]
    elif how in ("takes and hits", "plain", "skewer") and w is not None and w["j"] > 0:
        red = [w["sq"]]
    red = [s for s in red if after.piece_at(s) is not None and after.piece_at(s).color != line.x]
    yellow = None
    key = CHANGED.get(c["kind"])
    if key is not None:
        y = c[key]
        if y not in (m.from_square, m.to_square, u.to_square) and y not in red:
            yellow = y
    # E (Y7, "a mate's check as today's"): every piece of his giving check after his move, as today's cards draw a check (a dashed
    # yellow arrow to the king: core/card.py's _attack(king=True))
    king = after.king(not line.x)
    check = [[sq(s), sq(king)] for s in sorted(after.checkers())] if king is not None and after.is_check() else []
    # SHIP-1 Z2 (his #6: "the grey arrow is obvious"): no "their last move" arrow where their move ended on the square his move
    # takes on, or on a square the card already marks (a red square, the yellow square, a check arrow's ends); None then
    marked = set(red) | ({yellow} if yellow is not None else set()) | {s for s in after.checkers()} | ({king} if check else set())
    their = None if rules.GREY_ONLY_NEW and (u.to_square == m.to_square or u.to_square in marked) else u.uci()
    return {"their": their, "red": [sq(s) for s in red], "yellow": sq(yellow) if yellow is not None else None, "check": check}

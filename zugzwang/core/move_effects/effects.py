"""EFFECTS-2's effects of a move, B's wording, the hand order and the line (EVAL.md "EFFECTS-2", its part two, and "EFFECTS-3";
EFFECTS-3 B moved them here from `tools/effects2/effects.py` and `choose.py`, which import them). No engine.

The effects of a move: EFFECTS-1's lasting effects through F1-F22 (`fixes.C_ALL`), then G1-G5, W1 and W2 (`board.py`), kept when
they pass EFFECTS-1 C's rule as a test per effect (size >= 0.10 pawns, the line delta at least as large); and the new effects N1-N6
whenever said, B1-B5 (`wording.py`). The line: the hand order (D's kept selector), R0 11, R1 8, at most three, joined by `say`.
R15 (EFFECTS-3, his note on EFFECTS-2's read R15): a saved unit is said "saves your X" only when the move is its own move away, "defends
your X" when the move gives it a new defender (the moved piece, or one whose line it opened: E026), and not at all otherwise (its attacker
taken or blocked); a switch, on in the app (APP), off in the studies' figures.
"""
from __future__ import annotations

import chess

from zugzwang.core.move_effects import board as G
from zugzwang.core.move_effects import concepts as K
from zugzwang.core.move_effects import fixes as X
from zugzwang.core.move_effects import wording as W

PART1_SWITCHES = ("N1", "N2", "N3", "N4", "N5", "N6", "G1", "G2", "G3", "G4", "G5", "W1", "W2")
B_SWITCHES = ("B1", "B2", "B3", "B4", "B5")       # EFFECTS-2 part two's B: his notes
SWITCHES = PART1_SWITCHES + B_SWITCHES
PART1 = frozenset(PART1_SWITCHES)
ALL = frozenset(SWITCHES)                         # the studies' (EFFECTS-2B's figures)
APP = ALL | {"R15"}                              # the app's: EFFECTS-3's R15 on
# EXPLAIN-FIX's "F2" ("takes a pawn" where the line gives it back, "a square beside their king", no "develops" on a capture by a piece already
# out, …) is built and OFF: its markers' final fresh round was 26 of 30 (0.87), under the bar of 0.90 (EXPLANATIONS.md "EXPLAIN-FIX", as built).
XFIX = APP | {"F2"}
SIZE = 0.10                     # C's rule (EFFECTS-1): size >= 0.10 pawns and |line delta| >= 0.10
MAX_LINE = 3
# part one's hand-written order: the new effects, then EFFECTS-1's families
RANK = {"M": -1, "N4": 0, "N3": 1, "N1": 2, "N5": 3, "N6": 4, "N2": 5, "P": 6, "K": 7, "T": 8, "L": 9, "S": 10, "A": 11}
_HOME = {chess.KNIGHT: "bg", chess.BISHOP: "cf", chess.QUEEN: "d", chess.ROOK: "ah", chess.KING: "e", chess.PAWN: ""}
HOME = {pt: {chess.parse_square(f + r) for f in fs for r in "18"} for pt, fs in _HOME.items()}   # first squares (either side's)
SAVES = 3                       # EFFECTS-1's "saves a hanging ..." ranks with N5


def phase_of(it: dict) -> str | None:
    """The ply's phase: EVAL-0's stored one (Lichess's divider); cmd_build fills his moves' from phases.py."""
    return it.get("phase") or it.get("bphase")


def move_effects(it: dict, old: list[dict], facts: dict, prev_cap: str | None, switches=ALL) -> list[dict]:
    """One move's effects (see the module's docstring): dicts with tag (N1-N6 or EFFECTS-1's family), phrase, good, size, rank,
    classes (the fixed classes whose scope the effect is in: G1-G5, W1, W2)."""
    b = chess.Board(it["fen"])
    y = chess.Move.from_uci(it["uci"])
    a = b.copy(stack=False)
    a.push(y)
    p0 = X.baseline(b, y)
    mover = b.turn
    line = it["stored_after"]
    winning = G.winning_line(b, a, line) if "G3" in switches else False
    new = []
    if not (facts["mate"]):                      # F6: a move that mates is the card's
        found = G.new_effects(b, y, phase_of(it), prev_cap, p0)
        if "B5" in switches:
            found = W.mate_threat(a) + found
        for tag, ph, det in found:
            if tag == "N4" and det.get("kind") == "wins" and "F2" in switches and not wins_it(b, y, line, it.get("owed") or 0.0):
                ph, det = f"takes a {det['piece']}", {**det, "kind": "takes"}      # EXPLAIN-FIX: the line gives it back
            if tag == "N4" and det.get("kind") == "takes back" and "F2" in switches and it.get("owed") is not None and it["owed"] <= 0:
                sq = W.G.captured_square(b, y)
                ph = f"takes a {G.NAME[b.piece_type_at(sq)]}"       # the exchange was even when it was made: nothing is taken back
            if tag == "N2" and "F2" in switches and b.is_capture(y) and y.from_square not in HOME[b.piece_type_at(y.from_square)]:
                continue                                 # a capture by a piece already off its first square develops nothing (round 3)
            if tag == "N1" and it.get("mates") and "F2" in switches:
                continue                                 # the line mates: what the move attacks on the way is not the point (round 3)
            if tag in switches or tag == "M":
                cl = ["B5"] if tag == "M" else []
                if "B3" in switches and tag == "N3" and not det.get("check"):
                    fresh = W.zone_new(y, a, p0, det.get("new", []))
                    p3, how = W.attack_phrase(y, a, fresh)
                    if p3 and "F2" in switches:
                        p3 = W.exact_aim(p3, y, a, fresh)
                    if not p3:
                        continue                  # B6's round (S4): every new attacker already aimed at the broad zone: silent
                    ph, det = p3, {**det, "how": how}
                    cl = ["B3"]
                new.append({"tag": tag, "phrase": ph, "good": True, "size": None, "rank": RANK[tag], "classes": cl, "detail": det})
    tags = {e["tag"] for e in new}
    # EFFECTS-1's like phrases are de-duplicated against N1, N3 and N5 as B had them (before C's H1-H3), so that a unit H1-H3 silence
    # does not come back in EFFECTS-1's words (C's checker, round 1)
    raw = [] if facts["mate"] else (G.threats(b, y, a, None, strict=False) + G.king_attack(b, y, a, None, strict=False)
                                    + G.defends(b, y, a, None, strict=False))
    raw_tags = {t for t, _, _ in raw} & switches
    n1_sq = set(next((det["squares"] for t, _, det in raw if t == "N1"), []))
    n5_sq = set(next((det["squares"] for t, _, det in raw if t == "N5"), []))
    out = []
    for e in old:
        c, own, up = e["concept"], e["own"], e["up"]
        side = mover if own else not mover
        ph, classes = e["phrase"], []
        if abs(e["ds"]) < SIZE or abs(e["dl"]) < SIZE:
            continue                              # C's rule, as a test per effect
        if "G1" in switches and c in ("passed", "passed_rank"):
            ph = G.passed_phrase(b, y, a, own, up)
            if ph is None:
                continue
            classes.append("G1")
        if "G2" in switches and facts["capture"]:
            if not G.same_way_from_board(lambda bb, s, c=c: K.FUNCS[c](bb, s)[0], b, p0, a, side):
                continue
            classes.append("G2")
        if "G3" in switches and winning:
            if e["ds"] <= 0:
                continue                          # a cost of a winning move
            classes.append("G3")
        if "G4" in switches and facts["king_move"] and e["family"] == "K":
            if own and c in ("king_attackers", "zone_attacked"):
                continue
            classes.append("G4")
        if "G5" in switches and c == "backward" and not up:
            if G.frees_attacked(b, y, a, side):
                continue
            classes.append("G5")
        moved_pawn = b.piece_type_at(y.from_square) == chess.PAWN
        extra = {}
        if "B4" in switches and moved_pawn and c in W.LINES:
            cls_, p4, good4 = W.pawn_line(b, y, a, p0, c, side)
            if cls_ == "c" or good4 != (e["ds"] > 0):
                continue                          # B4: no rank or file effect of a piece on a pawn move that does not touch its line
            ph = p4
            classes.append("B4")
        if "B1" in switches and own and not up and c in ("hanging", "attacked_by_lesser"):
            units = W.saved_units(b, y, a, W.changed_down(c, p0, a, y, side))
            if units and "R15" in switches:       # his R15 note: "saves" only of the unit's own move away, "defends" of a cover
                verb, units = W.saved_how(b, y, a, units)
                if not units:
                    continue                      # saved some other way (an attacker taken or blocked): not said
                extra["verb"] = verb
            if units:
                ph = W.saves_phrase(units, extra.get("verb", "saves"))
                classes.append("B1")
                extra["saves"] = units
            elif c == "hanging":
                continue                          # B1: a "hanging" unit that would not be lost (or still is): silent (T105's class)
        if "B2" in switches and own and up and c in W.MOB:
            p2, how = W.mobility_phrase(b, y, a, W.MOB[c])
            if not p2:
                continue                          # B6's round (B356): neither form holds: the old phrase would say the same claim
            ph = p2
            classes.append("B2")
            extra["mob"] = (how, W.MOB[c])
        if "B3" in switches and not own and up and c == "king_attackers":
            na = W.new_zone_attackers(b, y, a, p0)
            p3, how = W.attack_phrase(y, a, na)
            if p3 and "F2" in switches:
                p3 = W.exact_aim(p3, y, a, na)
            if na and not p3:
                continue                          # B's checker (round 1): every new attacker is left to be lost: silent, as on N3's path
            if p3:
                ph = p3
                classes.append("B3")
                extra["att"] = how
        if "W1" in switches and c == "space":
            ph = G.space_phrase(b, a, own, up, ph)
            if "centre" in ph:
                classes.append("W1")
        if "W2" in switches and c == "developed" and own and up:
            if phase_of(it) != "opening":
                continue                          # C: "develops" only in the opening, as N2 (M343, R038 false at move 19 and 21)
            if "F2" in switches and b.is_capture(y) and y.from_square not in HOME[b.piece_type_at(y.from_square)]:
                continue
            ph = G.developed_phrase(b, y, ph)
            classes.append("W2")
            if "N2" in tags:
                continue                          # said once, by N2
        if "N3" in raw_tags and not own and up and c in ("king_attackers", "zone_attacked"):
            continue
        if "N1" in raw_tags and not own and up and c in ("attacked_by_lesser", "hanging"):
            if c == "hanging":
                sq = set(X.hanging_change(p0, a, y, side, True)[0])
            else:
                sq = set(K.FUNCS[c](a, side)[1]) - set(K.FUNCS[c](p0, side)[1])
            if sq and sq <= n1_sq:
                continue                          # the same unit, said by N1
        rank = RANK[e["family"]]
        if c == "hanging" and own and not up:
            if "N5" in raw_tags and set(X.hanging_change(p0, a, y, side, False)[0]) <= n5_sq:
                continue
            rank = SAVES
        if c == "hanging" and not own and not up and it.get("best") and "F2" in switches:
            continue                              # EXPLAIN-FIX (round 2): the best move lets nobody off
        if "saves" in extra:
            rank = SAVES
        out.append({"tag": e["family"], "concept": c, "own": own, "up": up, "phrase": ph, "good": e["ds"] > 0, "size": abs(e["ds"]),
                    "dl": e["dl"], "rank": rank, "classes": classes, **extra})
    if "B1" in switches:
        out = _merge_saves(out)
    if "B2" in switches and any(e.get("mob") == ("opened", chess.BISHOP) for e in out):
        out = [e for e in out if not (e.get("concept") == "bishop_scope" and e["own"] and e["up"])]   # one unit, one phrase
    if "B3" in switches:
        new, out = _join_attack(new, out, a, y, switches)
    seen, res = set(), []
    for e in new + out:
        if e["phrase"] in seen:
            continue
        seen.add(e["phrase"])
        res.append(e)
    return res


def wins_it(b: chess.Board, y: chess.Move, line: list[str], owed: float = 0.0) -> bool:
    """EXPLAIN-FIX F2 (2026-12-26; EXPLANATIONS.md "EXPLAIN-FIX"): the stored line after the capture *y* keeps at least the piece it took.
    The exchange count on the square cannot see a piece hit next ("19...Qxd5 wins a pawn", where Be4 then wins the queen). *owed*: what
    the other side's captures just before took (`line.owed`): taking that back, on any square, is no win (round 1 of the markers)."""
    from zugzwang.core import claim_truth as T
    r = T.replay(b.fen(), [y.uci(), *(line or [])])
    cap = next((c for c in r.captures if c.i == 0), None)
    if cap is None or r.winner == b.turn:
        return cap is not None
    base = r.bal(0, b.turn) + owed
    if T.bigger(r, b.turn, r.end(b.turn, base) - T.value(cap.piece), T.value(cap.piece)):
        return False                                     # round 3 of the markers: "wins a pawn" where the line wins the exchange too
    return r.winner is None and r.keeps(b.turn, 0, base, T.value(cap.piece))


def _merge_saves(out: list[dict]) -> list[dict]:
    """B1: every "saves your ..." effect of a move as one: the units joined, the larger size, the concepts kept."""
    sv = [e for e in out if "saves" in e]
    if len(sv) <= 1:
        return out
    keep = max(sv, key=lambda e: e["size"])
    verbs = {e.get("verb", "saves") for e in sv}
    verb = "saves" if "saves" in verbs else "defends"        # R15: the moved unit's "saves" is said, a covered one dropped
    units = sorted({u for e in sv if e.get("verb", "saves") == verb for u in e["saves"]})
    merged = {**keep, "phrase": W.saves_phrase(units, verb), "saves": units, "concepts": sorted({e["concept"] for e in sv})}
    if len(verbs) > 1 or "verb" in keep:
        merged["verb"] = verb
    res, done = [], False
    for e in out:
        if "saves" in e:
            if not done:
                res.append(merged)
                done = True
            continue
        res.append(e)
    return res


def _join_attack(new: list[dict], out: list[dict], a: chess.Board, y: chess.Move, switches=ALL):
    """B3: the moved piece aimed at their king and B2's "puts your X on a more active square" of the same piece, said as one
    (N3's rank): "puts your X on a more active square, aimed at their king"."""
    pt = a.piece_type_at(y.to_square)

    def joined(e: dict) -> str:
        words = W.king_words(a, [y.to_square]) if "F2" in switches else None
        return W.joined_phrase(pt).replace("their king", words) if words else W.joined_phrase(pt)
    mob = [e for e in out if e.get("mob") == ("moved", pt)]
    if not mob:
        return new, out
    for k, e in enumerate(new):
        if e["tag"] == "N3" and e["detail"].get("how") == "moved":
            new = new[:k] + [{**e, "phrase": joined(e), "classes": e["classes"] + ["B2"], "joined": True}] + new[k + 1:]
            return new, [x for x in out if x is not mob[0]]
    for k, e in enumerate(out):
        if e.get("att") == "moved":
            j = {**e, "phrase": joined(e), "classes": e["classes"] + ["B2"], "joined": True, "rank": RANK["N3"]}   # the plan: as N3
            return new, [j if x is e else x for x in out if x is not mob[0]]
    return new, out


def combine(effs: list[dict]) -> list[dict]:
    """The line's effects: gains by rank then size (largest first); one cost, the largest, last; at most three."""
    gains = sorted((e for e in effs if e["good"]), key=lambda e: (e["rank"], -(e["size"] or 0.0)))
    costs = sorted((e for e in effs if not e["good"]), key=lambda e: -(e["size"] or 0.0))
    if costs:
        return gains[:MAX_LINE - 1] + costs[:1]
    return gains[:MAX_LINE]


def say(named: list[dict]) -> str:
    gains = [e["phrase"] for e in named if e["good"]]
    cost = [e["phrase"] for e in named if not e["good"]]
    if len(gains) <= 1:
        g = "".join(gains)
    else:
        g = ", ".join(gains[:-1]) + " and " + gains[-1]
    if cost:
        return f"{g} but {cost[0]}" if g else cost[0]
    return g


# ---------------------------------------------------------------- the hand order (EFFECTS-2B D's kept selector)

R0, R1 = 11, 8                  # chosen on half A (EFFECTS-2B D, `.work/effects2/select.json`)
MAX = 3
THREAT = ("hanging", "loose", "attacked_by_lesser")
MOBN = {chess.KNIGHT: "knight_mob", chess.BISHOP: "bishop_mob", chess.ROOK: "rook_mob", chess.QUEEN: "queen_mob"}
MAP = {   # a new effect's size: (baseline, [(concept, own or None, up or None)])
    "N4": ("P", [(c, False, False) for c in ("pawns", "knights", "bishops", "rooks", "queens")]),
    "N1": ("P0", [(c, False, True) for c in THREAT]),
    "N3": ("P0", [("king_attackers", False, True), ("zone_attacked", False, True)]),
    "M": ("P0", [("king_attackers", False, True), ("zone_attacked", False, True)]),
    "N5": ("P0", [(c, True, False) for c in THREAT]),
    "N2": ("P0", [("developed", True, True)]),
    "N6": ("P0", [("queen_mob", None, None), ("rook_mob", None, None)]),   # narrowed to the moved piece's kind
}


def contrib(cands: dict, mover_white: bool, tag: str, moved_pt) -> float:
    """A new effect's size (EFFECTS-2B D, `choose.Data.contrib`): the sum of |static delta| over the candidates of the concepts it
    stands for. cands: baseline ("P" or "P0") -> that baseline's candidates (`fixes.candidates`)."""
    base, spec = MAP[tag]
    extra = [(MOBN[moved_pt], True, True)] if tag == "N2" and moved_pt in MOBN else []
    if tag == "N6":
        spec = [(MOBN[moved_pt], None, None)] if moved_pt in MOBN else spec
    tot = 0.0
    for j, ds, _dl, raw, _re in cands[base]:
        c = K.NAMES[j // 2]
        own = (j % 2 == 0) == mover_white
        up = bool(raw > 0)
        for cc, o, u in spec + extra:
            if cc == c and (o is None or o == own) and (u is None or u == up):
                tot += abs(float(ds))
    return tot


def size_of(e: dict, cands: dict, mover_white: bool, moved) -> float:
    """The hand order's size: EFFECTS-1's |static delta|; a new effect, and B1's "saves" (as N5), the sum of its concepts' deltas."""
    if "saves" in e:
        return float(contrib(cands, mover_white, "N5", moved))
    return float(e["size"] if e.get("size") is not None else contrib(cands, mover_white, e["tag"], moved))


def hand(rows: list[dict], r0: int = R0, r1: int = R1) -> tuple[list[int], int | None]:
    """The hand order: gains by rank then the larger size, then the largest cost; the first unless its rank is worse than r0 (then
    nothing), the next ones while their rank is at most r1; at most three."""
    gains = sorted((k for k, e in enumerate(rows) if e["good"]), key=lambda k: (rows[k]["rank"], -rows[k]["size2"]))
    costs = sorted((k for k, e in enumerate(rows) if not e["good"]), key=lambda k: -rows[k]["size2"])
    order = gains + costs[:1]
    if not order or rows[order[0]]["rank"] > r0:
        return [], None
    inc = [order[0]]
    for k in order[1:]:
        if len(inc) >= MAX:
            break
        if rows[k]["rank"] <= r1:
            inc.append(k)
    return inc, inc[0]

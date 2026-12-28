"""COST-2 B and C: the sentences and the good-and-bad line (EXPLANATIONS.md "COST-2", Q4-Q8, Q10). No engine.

An item is run.py's: the move, today's card, the stored scores, and its lines by role ("punish", "missed", "own"), each with its root,
moves, X and the stored end reads (`sc`, depth 18; `stable`, depth 22, only where Q7 needs one). Every rule is a switch (Q11): H the
horizon and the forecast, T the tactic, K cause, S the silences, P the pieces; with none on, the sentences are COST-1's exactly.
"""
from __future__ import annotations

import re

import chess

from zugzwang.core.cost import cards1 as CA1
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import tactics as TA
from zugzwang.core.explain_text import material_phrase

NAME = TA.NAME
LETTERS = {v: k for k, v in EV1.LETTER.items()}
ROLES = {"M": ("punish", "missed"), "C": ("missed",), "G": ("own",), "L": ("punish", "missed")}
#: COST-6 F: rounds 2 and 3's rules (`_near`), on for M and L (dev builds only): with them every cell met the bar in round 3
#: (27 to 29 of 30 true; round 1, without them, 10 to 14): review/scratch/cost6/marks.<cell>.3.out. False gives back COST-3's texts.
NEAR = True
CLEAR = 2.00                        # Q7: CHECK-2's band, T 1.25 + mu 0.75


def him_of(item: dict) -> str:
    return item["colour"] if "colour" in item else ("white" if chess.Board(item["fen"]).turn else "black")


def reads(item: dict, sw) -> dict:
    out = {}
    for role, ln in item["lines"].items():
        out[role] = EV.read(ln["root"], ln["ucis"], ln["x"] == "white", ln.get("sc"), sw)
    return out


def _named(e: dict, today: str | None) -> bool:
    return EV1.named(EV1.Event(e["kind"], e["index"], e), today)


def _as_x(rd: dict, x: bool) -> EV1.Line:
    p = rd["part"]
    return EV1.Line(p.root_fen, p.moves, x, p.boards)


def _mated(line: EV1.Line, victim: bool) -> bool:
    return bool(line.moves) and line.end.is_checkmate() and line.end.turn == victim


def _band(v: float | None) -> str | None:
    if v is None:
        return None
    return "better" if v >= CLEAR else ("worse" if v <= -CLEAR else None)


def _stored(pair) -> float | None:
    cp, mate = pair
    if mate is not None:
        return float("inf") if mate > 0 else float("-inf")
    return None if cp is None else cp / 100.0


def _caused(e: dict, rd: dict, other: dict | None, role: str, item: dict) -> bool:
    """Q5: the event counts only if the other line (the missed line for the punishment; the played line for the missed line and C)
    does not give X the same. E1: checker B (1, 2): where the other line gives X material too (X's net there above 0), the pieces
    the two lines name cannot be told apart (Q9 names them line by line), so E1 is not said; else it counts (its net is at least 1
    more than X's net there)."""
    x = rd["line"].x
    if other is None:
        return False
    oth = _as_x(other, x)                         # the other line, read for X
    x_net_other = -other["net"]
    k = e["kind"]
    if k == "E1":
        return x_net_other <= 0 and rd["net"] - x_net_other >= 1
    if k == "E5" and e["how"] == "mate":
        if _mated(other["line"], not x):
            return False
        if role == "punish" and (item.get("score_before") or [None, None])[1] is not None and item["score_before"][1] < 0:
            return False
        return True
    if k == "E5":
        o5 = EV1._e5(oth)
        return o5 is None
    if k == "E2":
        o2 = EV1._e2(oth)
        return o2 is None or o2.data["ending"] != e["ending"]
    if k == "E3":
        return EV1._e3_promotes(oth) is None and not (EV1.pawn_ending(oth.end) and EV1.unstoppable(oth.end, x))
    if k == "E4":
        o4 = EV1._e4(oth)
        worth = {v: kk for kk, v in NAME.items()}[e["piece"]]
        return not (o4 is not None and o4.data["piece"] == e["piece"]) and x_net_other < EV.VALUE[worth] - 1
    return True


def _threat_answered(line: EV1.Line, e: dict) -> bool:
    """Checker B (8): the reply to a mate threat takes the piece that would give the mate (the threat is met by winning it)."""
    i = e["index"]
    if i + 1 >= len(line.moves):
        return False
    t = line.boards[i + 1].copy(stack=False)
    t.push(chess.Move.null())
    try:
        mm = t.parse_san(e["mate_move"])
    except ValueError:
        return False
    reply = line.moves[i + 1]
    return line.boards[i + 1].is_capture(reply) and reply.to_square == mm.from_square


def _hits(t: dict, g: dict) -> bool:
    """The gain includes the tactic's target: a fork's target, the skewered back piece, the pinned piece, the piece the uncovered
    attack takes (any gain after a discovered check), the loose piece taken."""
    took = {NAME[LETTERS[p]] for p in g.get("took", [])}
    k = t["kind"]
    if k == "fork":
        return any(NAME[tt] in took for _sq, tt in t["targets"])
    if k == "skewer":
        return t["back"] != chess.PAWN and NAME[t["back"]] in took
    if k == "pin":
        return NAME[t["pinned"]] in took
    if k == "discovered":
        return bool(t.get("check")) or (t["victim"] != chess.PAWN and NAME[t["victim"]] in took)
    if k == "hanging":
        return NAME[t["victim"]] in took
    if k in ("loose", "removed", "overloaded"):
        # COST-4 B (V3.1): the piece taken loose, or the piece its guard was removed or drawn away from, is among what is won
        return NAME[t["victim"]] in took and g.get("index", -1) >= t.get("capture", t["i"])
    if k == "attack":
        # COST-3 B, the trigger: the attacked piece moved away (and something falls) or is itself taken, after the attacking move
        return bool(took) and g.get("index", -1) > t["i"] and (bool(t.get("moved")) or NAME[t["piece"]] in took)
    return True


def _forced(line: EV1.Line, a: int) -> bool:
    b, m = line.boards[a], line.moves[a]
    if b.is_check() or b.legal_moves.count() == 1:
        return True
    return a >= 1 and b.is_capture(m) and line.boards[a - 1].is_capture(line.moves[a - 1]) and \
        line.moves[a - 1].to_square == m.to_square


def _score_before_mated(item: dict) -> bool:
    sb = item.get("score_before") or [None, None]
    return sb[1] is not None and sb[1] < 0


def analyse(item: dict, role: str, R: dict, sw) -> dict:
    """The line's clauses under the switches: {"events": [...], "tactic": dict|None, "then": index|None, "forecast": str|None,
    "why": [what each rule removed]}."""
    rd = R[role]
    today = item.get("today")
    him = him_of(item) == "white"
    line = rd["line"]
    x = line.x
    why: list[str] = []
    evs = [dict(e) for e in rd["events"]]
    for e in evs:
        e["named"] = _named(e, today)
    out = {"events": evs, "tactic": None, "then": None, "forecast": None, "why": why}
    if not sw:
        return out
    if "S" in sw and any(e["named"] and e["kind"] == "E5" and e["how"] == "mate" for e in evs):
        # today's card names the line's mate: the line is about its mate, and the material on the way is not said either (checker B
        # round 2's sample: "23. Rd8+ wins a rook a move later (24. Rxe8#)" where today's card says "This forces mate in 2.")
        why.append("S: today's card names the line's mate (the line silenced)")
        out["events"] = []
        return out
    evs = [e for e in evs if not e["named"]]
    if any(e.get("paired") for e in evs):
        why.append("P: the trapped piece's capture is paired with one of the same value (F's checker, card 18)")
        evs = [e for e in evs if not e.get("paired")]
    if "H" in sw:
        keep = []
        for e in evs:
            if e["kind"] == "E1" and rd["full_net"] < e["net"]:
                why.append("H: E1 given back later in the line")      # checker B (3)
                continue
            keep.append(e)
        evs = keep
    if "S" in sw:
        keep = []
        for e in evs:
            if e["kind"] == "E5" and e["how"] == "threat" and not THREATS:
                why.append("S: a mate threat (E's markers, round 1: the real reason in 4 of 26 answers)")
                continue
            if e["kind"] == "E2" and e.get("uneven"):
                why.append("P: the queens did not come off for each other")
                continue
            if e["kind"] == "E5" and e["how"] == "threat":
                if not (e["index"] == rd["s"] or e["index"] <= rd["F"]):
                    why.append("S: a mate threat neither immediate nor forcing")
                    continue
                if _threat_answered(line, e):
                    why.append("S: a mate threat met by taking the mating piece")
                    continue
            if e["kind"] == "E5" and e["how"] == "mate":
                pat = TA.full_mate_pattern(line, rd["s"])
                if e["n"] > 3 and pat is None:
                    # the line is about its mate (COST-1's half A read): with the mate silenced, the material on the way is not said
                    # and its tactic is not said either (checker B round 2, 1: "25. Bb5 lets Black fork your king and rook
                    # (25... Qxf2+): you lose a rook, a bishop and a pawn" was said where the line mates in 7)
                    why.append("S: a bare mate longer than 3 (the line silenced)")
                    out["events"] = []
                    return out
                e["pattern"] = pat
            keep.append(e)
        evs = keep
    other = None
    if role == "punish":
        other = R.get("missed")
    elif role == "missed":
        other = R.get("punish")
    if "K" in sw and role != "own":
        keep = []
        for e in evs:
            if _caused(e, rd, other, role, item):
                keep.append(e)
            else:
                why.append(f"K: {e['kind']} " + ("(no missed line)" if other is None else "the other line gives it too"))
        evs = keep
    if "T" in sw:
        for t in rd.get("tactics") or []:
            if TA.named_by(t["kind"], today):
                why.append(f"T: a {t['kind']} today's card names")
                continue
            ok = True
            g = t.get("gain")
            if t["kind"] == "mate":
                if "K" in sw and role != "own" and (other is None or _mated(other["line"], not x)
                                                    or (role == "punish" and _score_before_mated(item))):
                    ok = False
            elif g is None or not _hits(t, g):
                ok = False
            elif "H" in sw and rd["full_net"] < g["net"]:
                ok = False
            elif EV.CAP and "H" in sw and rd["net"] < g["net"]:
                # COST-3 D (#37 of the replay): the line gives some of the window's gain back within the cap ("a knight for two
                # pawns" where a third pawn falls by index 10)
                ok = False
            elif t["kind"] == "attack" and not TA.trigger_holds(line, t, g):
                ok = False
            elif "K" in sw and role != "own" and (other is None or -other["net"] > 0):
                ok = False
            if not ok:
                why.append(f"T: a {t['kind']} that wins nothing said")
                continue
            t = dict(t)
            if g is not None:
                t["took"], t["gave"], t["gain_move"] = g["took"], g["gave"], g["move"]
                t["lost_sq"] = g.get("lost_sq")
            out["tactic"] = t
            # the event it wins is not said beside it (E1, E4; the mate itself); a second clause may follow (Q4, checker B 4)
            evs = [e for e in evs if e["kind"] not in ("E1", "E4") and not (t["kind"] == "mate" and e["kind"] == "E5")]
            break
    if "S" in sw and (out["tactic"] is not None or any(e["kind"] == "E1" for e in evs)):
        # E's markers, round 1: beside material won, "trade queens into an ending" is its consequence, not the reason ("lets White
        # trade queens into an ending White wins and win a rook and a knight", the queens off inside the combination)
        evs = [e for e in evs if e["kind"] != "E2"]
    chosen = CA1.chosen(evs)
    if out["tactic"] is not None:
        chosen = chosen[:1]
    out["events"] = chosen
    if THEN and "K" in sw and role == "punish" and (out["tactic"] or chosen):
        # Q5, the move that allows it (see "COST-2 B as built"): named ("then") only for a capture of his side's that was not forced,
        # before a material loss
        if out["tactic"]:
            idx = out["tactic"]["i"]
        elif chosen[0]["kind"] == "E1":
            caps = [j for j in range(rd["s"], chosen[0]["index"] + 1)
                    if line.boards[j].turn == x and (line.boards[j].is_capture(line.moves[j]) or line.moves[j].promotion)]
            idx = caps[0] if caps else chosen[0]["index"]
        else:
            idx = chosen[0]["index"]
        a = idx - 1
        material = (out["tactic"] is not None and out["tactic"]["kind"] != "mate") or (
            out["tactic"] is None and chosen[0]["kind"] in ("E1", "E4"))
        if material and a > 0 and line.boards[a].turn != x and not _forced(line, a) and \
                line.boards[a].is_capture(line.moves[a]):
            out["then"] = a
    if "H" in sw and role != "own" and not out["tactic"] and not chosen and rd["beyond"]:
        st = item["lines"][role].get("stable")
        if st is None:
            out["needs_stable"] = True
        else:
            v = st if x == him else -st
            ref = _stored(item["score_after"] if role == "punish" else item["score_before"])
            b1, b0 = _band(v), _band(ref)
            want = "worse" if role == "punish" else "better"          # checker B (6): the plan's two forms only
            if b1 == want and b1 != b0:
                out["forecast"] = b1
            else:
                why.append("H: no forecast (its band is the stored score's, or not the line's direction)")
    if NEAR and item.get("_kind") in ("M", "L"):
        _near(item, role, rd, out)
    return out


def _near(item: dict, role: str, rd: dict, out: dict) -> None:
    """COST-6 F: rounds 2 and 3's rules (NEAR), each named from a fault the markers found (review/scratch/cost6/marks.*.1.out, marks.*.2.out). Said only: a tactic on
    the line's first move for X, alone (no second clause), but not "hits your queen …: when it moves, you lose …" (an "attack"); a gain at most one move of X's later for the punishment, two for a missed chance, whose piece stands on its square, attacked, right
    after that first move (not a piece the other side gives up later); a mate. Not said: a trade into an ending; a verdict "by the line's end"; a promotion; a
    punishment that was there before his move (`item.fill`'s test with the turn passed: "there") or takes a piece that hung already; a pawn that is missed, or won a
    move later; as missed, the capture he played; a price paid later than the sentence says. Where the punishment is silenced so, L's line may name the missed
    chance instead (`cost`), which COST-3 said only where there was no punishment to say: rounds 2 and 3 were marked with it."""
    line, s = rd["line"], rd["s"]
    why = out["why"]
    if out["forecast"] is not None:
        why.append("N: a verdict is no reason")
    out["forecast"] = None
    out.pop("needs_stable", None)                 # no forecast is said, so its read is not made
    if role == "punish" and item["lines"][role].get("there"):
        why.append("N: there before his move")
        out["events"], out["tactic"], out["then"] = [], None, None
        return
    t = out["tactic"]
    if t is not None and (t["i"] != s or t["kind"] == "attack" or (role == "punish" and t["kind"] == "hanging" and _hung(item, line, s))):
        # round 2 (Me 29, Lm 14): "hit your queen …: when it moves, you lose a pawn"; a piece that hung before his move
        why.append("N: the tactic is on a later move, an attack, or was there")
        out["tactic"], out["events"] = None, []
        return
    if t is not None:
        out["events"] = []
        return
    far = 1 if role == "punish" else 2
    keep = []
    for e in out["events"]:
        if e["kind"] == "E2":
            why.append("N: a trade into an ending")
            continue
        if e["kind"] in ("E1", "E4"):
            i = e["index"]
            sq = line.moves[i].to_square if i < len(line.moves) else None
            b = line.boards[s + 1] if s + 1 < len(line.boards) else line.end
            at = b.piece_at(sq) if sq is not None else None
            if i > s and (at is None or at.color == line.x or not b.is_attacked_by(line.x, sq)):
                why.append("N: the piece won is not hit by the line's first move")
                continue
            if (i - s) // 2 > far:
                why.append("N: too far off")
                continue
        # round 2's faults (marks.*.2.out)
        if e["kind"] == "E3":
            why.append("N: a promotion is moves away")                    # Me 2, 7, 15, 18, Le 3
            continue
        if e["kind"] == "E1" and e["net"] < 2 and (role != "punish" or e["index"] > s):
            why.append("N: a pawn, missed or a move later")               # Mo 16, 17, 20, 22, Lo 10, 20, Lm 2, 10, Le 4, 17, 28
            continue
        if e["kind"] == "E1" and role == "missed" and line.moves[e["index"]].to_square == chess.Move.from_uci(item["uci"]).to_square:
            why.append("N: the capture he played")                        # Lm 27
            continue
        if e["kind"] == "E1" and role == "punish" and e["index"] == s and _hung(item, line, s):
            why.append("N: the piece hung before his move")               # Mo 11, 24, Lo 3, 22, Lm 6
            continue
        if e["kind"] == "E1":
            paid = sum(1 for j in range(0, min(e["index"] + 2, len(line.moves))) if line.boards[j].turn != line.x and line.boards[j].is_capture(line.moves[j]))
            if len(e.get("gave", [])) > paid:
                why.append("N: the price is paid later than it says")     # Lo 6, Lm 5, Me 16, Le 19
                continue
        keep.append(e)
    out["events"] = keep


def _hung(item: dict, line: EV1.Line, i: int) -> bool:
    """The piece the line's move *i* takes stood on its square before his move and could be won there (the static exchange, the turn passed)."""
    from zugzwang.core.why_now import sentence as SE
    b0 = chess.Board(item["fen"])
    sq = line.moves[i].to_square
    p, q = b0.piece_at(sq), line.boards[i].piece_at(sq)
    return p is not None and p == q and SE.exchange(b0, sq, line.x) > 0


# ── rendering ─────────────────────────────────────────────────────────────────────────────────────────────────────────


def _x_name(line_x: str, him: str) -> str:
    return CA1._name(line_x, him)


def _clause(e: dict, form: str, x_name: str) -> str:
    if x_name == "them":
        return CA1.clause(e, form, "White").replace(" White wins", " they win").replace(" White would win", " they would win")
    if e["kind"] == "E5" and e["how"] == "mate" and e.get("pattern"):
        verb = {"plain": "mate", "third": "mates", "past": "mated"}[form]
        where = " on the back rank" if e["pattern"] == "back rank" else ""
        pre = "give a smothered mate" if e["pattern"] == "smothered" else None
        if pre:
            return {"plain": "give", "third": "gives", "past": "given"}[form] + f" a smothered mate in {e['n']}"
        return f"{verb}{where} in {e['n']}"
    return CA1.clause(e, form, x_name)


def _san_at(line: EV1.Line, i: int) -> str:
    return line.san(i)


def tactic_clause(t: dict, form: str, line: EV1.Line, owner: str, show_move: bool) -> str:
    """Q8: the tactic in the plain ("fork your …"), third ("forks their …") or past ("forked their …") form, with what it wins."""
    v = lambda plain, third, past: {"plain": plain, "third": third, "past": past}[form]  # noqa: E731
    mv = f" ({_san_at(line, t['i'])})" if show_move else ""
    k = t["kind"]
    if k == "mate":
        if t.get("pattern") == "back rank":
            return v("mate", "mates", "mated") + (" you" if owner == "your" else "") + f" on the back rank in {t['n']}" + mv
        if t.get("pattern") == "smothered":
            return v("give", "gives", "given") + f" a smothered mate in {t['n']}" + mv
        return v("mate", "mates", "mated") + (" you" if owner == "your" else "") + f" in {t['n']}" + mv
    if k == "fork":
        # the targets named: one it wins first, then the most valuable other (COST-2 B, half A's sample: "forked their king and rook:
        # it would have won a bishop" named the wrong two of three)
        won = {LETTERS[p] for p in t.get("took", [])}
        tt = sorted(t["targets"], key=lambda q: (q[1] not in won, -EV.VALUE[q[1]] if q[1] != chess.KING else -100))
        first = tt[0]
        rest = sorted([q for q in tt[1:]], key=lambda q: -100 if q[1] == chess.KING else -EV.VALUE[q[1]])
        a, b = (rest[0][1], first[1]) if rest[0][1] == chess.KING else (first[1], rest[0][1])
        what2 = f"two {NAME[a]}s" if a == b else f"{NAME[a]} and {NAME[b]}"
        head = v("fork", "forks", "forked") + f" {owner} {what2}" + mv
    elif k == "skewer":
        head = v("skewer", "skewers", "skewered") + f" {owner} {NAME[t['front']]} and {NAME[t['back']]}" + mv
    elif k == "pin":
        head = v("pin", "pins", "pinned") + f" {owner} {NAME[t['pinned']]} to {owner} king" + mv
    elif k == "discovered":
        head = (v("give", "gives", "given") + " a discovered check" + mv) if t.get("check") else \
            (v("uncover", "uncovers", "uncovered") + f" an attack on {owner} {NAME[t['victim']]}" + mv)
    elif k == "hanging":
        return v("take", "takes", "taken") + f" {owner} loose {NAME[t['victim']]} on {chess.square_name(t['square'])}" + mv
    elif k == "loose":
        # COST-4 B (V3.1): the piece his move left loose, taken by X's first move; what it wins only where that is more than the piece
        head = v("take", "takes", "taken") + f" {owner} loose {NAME[t['victim']]} on {chess.square_name(t['square'])}" + mv
        if t.get("gain_move") == _san_at(line, t["i"]) and [LETTERS[p] for p in t.get("took", [])] == [t["victim"]] \
                and not t.get("gave"):
            return head
    elif k == "removed":
        head = v("remove", "removes", "removed") + f" the guard of {owner} {NAME[t['victim']]} on {chess.square_name(t['square'])}" + mv
    elif k == "overloaded":
        head = v("deflect", "deflects", "deflected") + f" {owner} {NAME[t['defender']]} from {owner} {NAME[t['victim']]} on " \
            f"{chess.square_name(t['square'])}" + mv
    elif k == "attack":
        # COST-3 B, the trigger (his COST-2 read, 8): the move that attacks first, then what falls ("lets Black hit your queen on the
        # e-file (17... Rae8): when it moves, you lose the bishop on e2 (19... Rxe2)")
        where = f" {t['along']}" if t.get("along") else ""
        if t.get("uncovers"):
            head = v("uncover", "uncovers", "uncovered") + f" an attack on {owner} {NAME[t['piece']]}" + f" ({_san_at(line, t['i'])})"
        else:
            head = v("hit", "hits", "hit") + f" {owner} {NAME[t['piece']]}{where}" + f" ({_san_at(line, t['i'])})"
        lone = t.get("lost_sq") is not None and len(t.get("took", [])) == 1 and not t.get("gave")
        what = (f"the {NAME[LETTERS[t['took'][0]]]} on {chess.square_name(t['lost_sq'])}" if lone
                else material_phrase(t["took"], t["gave"]))
        lose = "you lose" if owner == "your" else "they lose"
        return head + (": when it moves, " if t.get("moved") else ": ") + f"{lose} {what} ({t['gain_move']})"
    else:
        raise ValueError(k)
    what = material_phrase(t["took"], t["gave"])
    if k in ("loose", "removed", "overloaded") and t.get("gain_move") == _san_at(line, t["i"]):
        # COST-4 B: the gain completes on the tactic's own move, named once ("take your loose knight on a4 (16. Nxa4): you lose a
        # knight for the pawn")
        lose = "you lose" if owner == "your" else ("it would have won" if form == "past" else "it wins")
        return head + f": {lose} {what}"
    if owner == "your":
        return head + f": you lose {what} ({t['gain_move']})"
    return head + (f": it would have won {what} ({t['gain_move']})" if form == "past" else f": it wins {what} ({t['gain_move']})")


FORECAST = {"better": "clearly better", "worse": "clearly worse"}


def sentence(role: str, item: dict, R: dict, a: dict, sw, after: bool = True) -> str | None:
    rd = R[role]
    line = rd["line"]
    him = him_of(item)
    lj = {"root": line.root_fen, "ucis": [m.uci() for m in line.moves], "x": "white" if line.x else "black",
          "events": a["events"]}
    x_name = _x_name(lj["x"], him)
    if a["tactic"] is None and a["then"] is None and a["forecast"] is None:
        if role == "missed" and "C" in item["kinds"] and item.get("_kind") in ("M", "C"):
            role_r = "chance"
        else:
            role_r = role
        if not a["events"]:
            return None
        if role_r == "punish" or role_r == "own":
            return CA1.sentence(role_r, item, lj, him)
        return CA1.sentence(role_r, item, lj, him, after=after)
    mover = CA1.move_label(item["fen"], item["uci"])
    best = CA1.move_label(line.root_fen, lj["ucis"][0]) if lj["ucis"] else None
    chance = role == "missed" and "C" in item["kinds"] and item.get("_kind") in ("M", "C")
    if a["forecast"] is not None:
        f = FORECAST[a["forecast"]]
        if role == "punish":
            return f"{mover} leaves you {f} by the line's end."
        if chance:
            opp = CA1.move_label(item["prev_fen"], item["prev_uci"])
            return f"Their {opp} was a {item['prev_label']}: {best} would have left you {f} by the line's end."
        return (f"Instead, {best} leaves you {f} by the line's end." if after else
                f"{best} was better: it leaves you {f} by the line's end.")
    if a["tactic"] is not None:
        owner = "your" if role == "punish" else "their"
        show = not (role != "punish" and a["tactic"]["i"] == 0)
        if role == "punish":
            body = tactic_clause(a["tactic"], "plain", line, owner, True)
            body += "".join(f"; it also lets {x_name} {_clause(e, 'plain', x_name)}" for e in a["events"])
        elif chance:
            body = tactic_clause(a["tactic"], "past", line, owner, show)
            body += "".join(f"; it would also have {_clause(e, 'past', x_name)}" for e in a["events"])
        else:
            body = tactic_clause(a["tactic"], "third", line, owner, show)
            body += "".join(f"; it also {_clause(e, 'third', x_name)}" for e in a["events"])
    else:
        form = "plain" if role == "punish" else ("past" if chance else "third")
        body = " and ".join(_clause(e, form, x_name) for e in a["events"])
    if role == "punish":
        lead = f"{mover}, then {line.san(a['then'])}, lets" if a["then"] is not None else f"{mover} lets"
        return f"{lead} {x_name} {body}."
    if role == "own":
        return f"{mover} {body}."
    if chance:
        opp = CA1.move_label(item["prev_fen"], item["prev_uci"])
        return f"Their {opp} was a {item['prev_label']}: {best} would have {body}."
    return f"Instead, {best} {body}." if after else f"{best} was better: it {body}."


def role_sentences(item: dict, kind: str, sw=EV.ALL, R: dict | None = None) -> dict:
    """The sentence of each line of the item as kind M, C or G, by role (Q11's counts per line)."""
    R = R if R is not None else reads(item, sw)
    it = dict(item)
    it["_kind"] = kind
    out: dict = {}
    for role in ROLES[kind]:
        if role in R:
            after = bool(item.get("today")) or any(out.values())
            out[role] = sentence(role, it, R, analyse(it, role, R, sw), sw, after=after)
    return out


def new_sentences(item: dict, kind: str, sw=EV.ALL, R: dict | None = None) -> list[str]:
    """COST-2's sentences for the item as kind "M", "C" or "G" (COST-1's P8 order): M the punishment, then the missed line (C's
    sentence in its place when the move is also a missed chance); C its sentence; G the move's own line."""
    R = R if R is not None else reads(item, sw)
    it = dict(item)
    it["_kind"] = kind
    out: list[str | None] = []
    for role in {"M": ("punish", "missed"), "C": ("missed",), "G": ("own",)}[kind]:
        if role not in R:
            continue
        a = analyse(it, role, R, sw)
        after = bool(item.get("today")) or any(out)
        out.append(sentence(role, it, R, a, sw, after=after))
    return [s for s in out if s]


def card(item: dict, kind: str, sw=EV.ALL, R: dict | None = None) -> str | None:
    new = new_sentences(item, kind, sw, R)
    if not new:
        return None
    return " ".join(([item["today"]] if item.get("today") else []) + new)


# ── C, Q10: the good-and-bad line ───────────────────────────────────────────────────────────────────────────────────────


def cost(item: dict, sw=EV.ALL, R: dict | None = None) -> tuple[dict | None, list[str]]:
    """Q10: the move's cost from B, in the line's voice, as it reads after "but" ("lets them win a bishop (14... Nxc4)") and after
    the move alone (" lets them win …", ", then 20. Qxe5, lets them …"), and the piece words it loses."""
    R = R if R is not None else reads(item, sw)
    it = dict(item)
    it["_kind"] = "L"
    # C's sample (c_lines.out): the line's cost is read without today's card. With today's silences, a cost today's card names fell
    # through to the missed line ("17. Rxe7 takes their bishop, but misses 17. c3, which trades queens into an ending you win" where the
    # move allows mate in 1 and today's card says so): the line says the move's real cost, even where today's card says it too.
    it["today"] = None
    if "punish" in R:
        a = analyse(it, "punish", R, sw)
        line = R["punish"]["line"]
        if a["tactic"] is not None:
            t = a["tactic"]
            body = tactic_clause(t, "plain", line, "your", True)
            lost = [NAME[{v: k for k, v in EV1.LETTER.items()}[p]] for p in t.get("took", [])] or (
                [NAME[t["victim"]]] if t["kind"] == "hanging" else [])
        elif a["events"]:
            # checker C (2): a mate threat is the line's cost only where nothing else is said beside it; a loss of material, a trapped
            # piece, a lost ending or a promotion on the line is the cost ("lets them make a mate threat (29. Qxe1, threatening
            # Qe7#)" where 29. Qxe1 wins the trapped knight and the threat is met at once)
            e = next((x for x in a["events"] if not (x["kind"] == "E5" and x.get("how") == "threat")), a["events"][0])
            body = _clause(e, "plain", "them")
            lost = [NAME[{v: k for k, v in EV1.LETTER.items()}[p]] for p in e.get("took", [])] + (
                [e["piece"]] if e["kind"] == "E4" else [])
        else:
            body = None
            lost = []
        if body is not None:
            if a["then"] is not None:
                return {"but": f"after {line.san(a['then'])} it lets them {body}",
                        "alone": f", then {line.san(a['then'])}, lets them {body}"}, lost
            return {"but": f"lets them {body}", "alone": f" lets them {body}"}, lost
        punish_forecast = a["forecast"]
    else:
        punish_forecast = None
    if "missed" in R:
        a = analyse(it, "missed", R, sw)
        line = R["missed"]["line"]
        best = CA1.move_label(line.root_fen, line.moves[0].uci())
        if a["tactic"] is not None:
            t = a["tactic"]
            show = t["i"] != 0
            s = f"misses {best}, which {tactic_clause(t, 'third', line, 'their', show)}"
            return {"but": s, "alone": " " + s}, []
        if a["events"]:
            s = f"misses {best}, which " + " and ".join(_clause(e, "third", "you") for e in a["events"][:1])
            return {"but": s, "alone": " " + s}, []
    if punish_forecast is not None:
        s = f"leaves you {FORECAST[punish_forecast]} by the line's end"
        return {"but": s, "alone": " " + s}, []
    return None, []


_TRADE = "lets them trade queens into "

# E's markers, round 1 (EXPLANATIONS.md "COST-2 E"): Q5's "then" was true in 2 of 16 answers and the real reason in none (the capture
# it names was forced, a desperado, or the loss came anyway); a mate threat was the real reason in 4 of 26. Both off; True restores them.
THEN = False
THREATS = False

# E's markers, round 1: the effect's positional clauses were the false part of the L lines ("aims your bishop at their king" where the
# diagonal is blocked; "takes safe squares from your knights" on a retreat). The line drops the effect's clauses that begin with a phrase on
# _POSITIONAL and keeps the rest (checker E: positional clauses off the list stay, "leaves them a backward pawn"). False restores the effect whole.
CONCRETE = True
_VERB = re.compile(r"(?:, | and )(?=(?:puts|develops|splits|saves|pushes|attacks|aims|wins|undoubles|doubles|trades|threatens|takes|"
                   r"strengthens|sets|removes|protects|opens|loses|loosens|lets|leaves|checks|castles|offers|gets|defends|closes|"
                   r"gives|blocks|keeps|creates|moves|brings|improves|centralises|forks|pins|stops|guards|covers|frees|returns)\b)")
_POSITIONAL = ("aims ", "opens ", "closes ", "takes safe squares", "takes squares", "takes room", "puts more squares",
               "attacks more squares", "leaves fewer squares", "loosens ", "splits ", "undoubles ", "doubles ", "strengthens ",
               "puts your ", "leaves your ", "lets ", "takes your king out", "takes your rook off", "sets back", "removes one of",
               "takes a piece out", "takes their pieces out", "takes the pawn protection", "gets your king", "lets go of")


def concrete(effect: str | None) -> str | None:
    """The effect without its clauses that begin with a phrase on _POSITIONAL, or with "frees", "gives", "develops" or "brings" (NEAR, COST-6 F), split at a verb
    in _VERB, the rest kept and joined again; None where none is left. A list of what to drop: a positional clause off the list stays ("leaves them a backward pawn")."""
    if not effect:
        return None
    keep = [c for c in _VERB.split(effect) if c and not c.startswith(_POSITIONAL + (("frees ", "gives ", "develops ", "brings ") if NEAR else ()))]
    if not keep:
        return None
    return keep[0] if len(keep) == 1 else ", ".join(keep[:-1]) + " and " + keep[-1]
_SAVES = re.compile(r"\b(saves|defends|protects|guards) (?:your|the) (pawn|knight|bishop|rook|queen)s?\b")


def good_bad(item: dict, sw=EV.ALL, R: dict | None = None) -> tuple[str | None, str]:
    """Q10: the line on a move in L, with the move's name first ("12. Bxf7+ checks their king, but lets them …" | "12. Nc3 lets
    them …" | None), and its form: "but", "cost (no effect)", "cost (the effect contradicts it)" or "no cost"."""
    c, lost = cost(item, sw, R)
    eff = item.get("effect")
    mv = CA1.move_label(item["fen"], item["uci"])
    if c is None:
        return None, "no cost"
    if eff:
        # C's sample (c_lines.out): the effect's own "but" clause (move_line's "… but lets them off with a hanging pawn") is cut, the
        # cost being B's ("checks their king and saves your knight but lets them off with a hanging pawn, but misses …")
        eff = eff.split(" but ", 1)[0]
        if CONCRETE:
            eff = concrete(eff)
    if eff:
        hit = [m.group(2) for m in _SAVES.finditer(eff)]
        if any(p in lost for p in hit):
            return mv + c["alone"], "cost (the effect contradicts it)"
        but = c["but"]
        if "trades queens" in eff and but.startswith(_TRADE):
            # "18... Qxe4 trades queens, but lets them trade queens into an ending they win" says the trade twice
            but = "into " + but[len(_TRADE):]
        return f"{mv} {eff}, but {but}", "but"
    return mv + c["alone"], "cost (no effect)"

"""COST-4 B: middlegame mistakes, good moves and missed chances, toward the real reason (EXPLANATIONS.md "COST-4", V2-V3). No engine.

COST-2's markers judged these sets' sentences mostly true but often not *why*: the material counted with no tactic behind it, a later
event named where the move's own cost came first, a queen trade or a forecast that only says what the score shows. This module reads a
COST-2 item (`cards.reads`, the same lines and stored reads) and keeps COST-3's rules (`cards.analyse`: the 5-move cap, the trigger,
cause, the silences, the pieces), then applies the four fixes, each a switch:

- **N** (V3.1), the tactic behind the material: the app's detectors run from X's first move to the cut (not only X's first three
  moves), with three more kinds (a loose piece taken at any capture, a removed guard, an overloaded defender); material is said only
  with its tactic, and a queen trade or a forecast is not said alone;
- **I** (V3.2), the move's own immediate cost first: of the candidates (a tactic with its gain, a trapped piece, a mate, a promotion),
  the nearest whose worth is at least half the drop (P3's), a later one only where no nearer one is; none: nothing said;
- **G** (V3.3), a good move against the second-best stored line: said only where that line does not give the same, and the score gap
  between the two is at least half of what the move wins; "; the next best, {move}, wins nothing";
- **C** (V3.4), a missed chance names their mistake: "Their {move} put their {piece} on {square}, and {best} would have …" or "left
  their {piece} on {square} unguarded", else COST-2's "was a {label}".

With every switch off the sentences are the COST-3 core's (`cards.new_sentences`, a test). COST-3's sets (opening and endgame mistakes,
the good-and-bad line) never come here.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import cards1 as CA1
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import tactics as TA

N, I, G, C = "N", "I", "G", "C"
SWITCHES = (N, I, G, C)
ALL = frozenset(SWITCHES)
#: COST-4's sets (V2): the middlegame for mistakes; good moves and missed chances in every phase
M_PHASES = frozenset({"middlegame"})
#: V3.2: a promotion's worth, a mate's
PROMOTION = 8.0
MATE = float("inf")
#: V3.1: a mate the tactic search names (a bare mate longer than this with no pattern is what the score shows: Q6)
MATE_MAX = 3
#: V3.3, decided at B on half A's sample: a good move's tactic is what the move does, so it starts at the move or at X's next move
#: (index 0 or 2); a pawn picked up three moves on was not why the move was good (COST-2's R2-004, R2-005, R2-009)
G_FIRST = 2
CLIP = 10.0


def sets_of(item: dict) -> list[str]:
    """The COST-4 sets the item is in (V2): "M" (a middlegame mistake with no card or an under-explained one), "G", "C"."""
    out = []
    k = item.get("kinds") or []
    if "M" in k and item.get("m_kind") in ("no_card", "under") and item.get("phase") in M_PHASES:
        out.append("M")
    if "G" in k:
        out.append("G")
    if "C" in k:
        out.append("C")
    return out


def _roles(kind: str) -> tuple[str, ...]:
    return {"M": ("punish", "missed"), "C": ("missed",), "G": ("own",)}[kind]


def _piece_value(word: str) -> float:
    return {"pawn": 1, "knight": 3, "bishop": 3, "rook": 5, "queen": 9}.get(word, 0)


def _letters_value(ls) -> int:
    return sum(EV.VALUE[EV._t(p)] for p in ls)


def _recapture(item: dict, line: EV1.Line) -> bool:
    """V3.3: the line's first move takes back on the square their previous move captured on (a line X starts: the missed line, his own):
    its material is not a gain (his COST-2 markers' R1-018, R2-010: "Kxf7 takes back the bishop at once")."""
    if not item.get("prev_uci") or not item.get("prev_fen") or not line.moves or line.boards[0].turn != line.x:
        return False
    pb = chess.Board(item["prev_fen"])
    pm = chess.Move.from_uci(item["prev_uci"])
    if pm not in pb.legal_moves or not pb.is_capture(pm):
        return False
    return line.boards[0].is_capture(line.moves[0]) and line.moves[0].to_square == pm.to_square


def extended(rd: dict, sc) -> list[dict]:
    """V3.1: every tactic from X's first move to the cut, with the extended kinds, each with what it wins (`events.window_gain`)."""
    line, s, c = rd["line"], rd["s"], rd["c"]
    if not line.moves or c < s:
        return []
    ts = TA.find_all(line, s, window=c - s + 1, extended=True)
    for t in ts:
        t["gain"] = EV.window_gain(line, t, line.x, sc, True)
    return ts


def _analyse_with(it: dict, role: str, R: dict, tactics: list[dict]) -> dict:
    rd = dict(R[role])
    rd["tactics"] = tactics
    return CA.analyse(it, role, {**R, role: rd}, EV.ALL)


MATE_PATTERN_ONLY = True   # D1 (the markers, R1-013, R1-015, R1-034, R1-039, R1-055): a mate is said with its pattern only
HORIZON = 10          # D2 (the markers, R1-023, R1-050, R1-074, R1-076): a gain at the eleventh half-move or later is past five moves


def _holds(t: dict, g: dict, line) -> bool:
    """COST-4 D, the markers' round 1 (decided, for the owner to confirm): the tactic is what wins the material.
    - discovered (no check): right after the uncovering move the slider attacks the square it takes on (R1-027, R1-052: the line was
      still blocked);
    - attack ("hit … when it moves"): the piece hit guarded the piece lost and, moved, guards it no longer; the piece lost is not the
      piece hit (R1-066, R1-081, R1-083: the queen still guarded it; R1-049: the same knight);
    - loose: the line wins the loose piece and nothing more, whatever it gives for it (R1-070, R1-098: a knight or a rook lost by
      another tactic)."""
    k = t["kind"]
    gi = g.get("index")
    if k == "discovered" and not t.get("check") and t.get("capture") is not None:
        cap = line.moves[t["capture"]]
        return cap.to_square in line.boards[t["i"] + 1].attacks(cap.from_square)
    if k == "attack" and t.get("moved"):
        if gi is None or gi >= len(line.moves) or t["i"] + 2 > len(line.moves) - 1:
            return False
        lost = line.moves[gi].to_square
        reply = line.moves[t["i"] + 1]
        if lost == reply.to_square:
            return False
        return lost in line.boards[t["i"] + 1].attacks(t["square"]) and lost not in line.boards[t["i"] + 2].attacks(reply.to_square)
    if k == "loose":
        return list(t.get("took") or []) == [chess.piece_symbol(t["victim"])]
    return True


def candidates(it: dict, role: str, R: dict, sw) -> tuple[list[dict], dict]:
    """The candidates of the line (V3.2), nearest first: {"i": first move's index, "worth": pawns (inf a mate), "tactic" | "event"}, with
    the COST-3 analysis of the line (its silences: a line silenced there has no candidates)."""
    rd = R[role]
    base = CA.analyse(it, role, R, EV.ALL)
    out: list[dict] = []
    silenced = any(w.startswith("S: today's card names the line's mate") or w.startswith("S: a bare mate longer") for w in base["why"])
    if silenced:
        return [], base
    sc = it["lines"][role].get("sc")
    tactics = extended(rd, sc) if N in sw else list(rd.get("tactics") or [])
    for t in tactics:
        a = _analyse_with(it, role, R, [t])
        tt = a["tactic"]
        if tt is None:
            continue
        if tt["kind"] == "mate":
            if (tt.get("n") or 99) > MATE_MAX and not tt.get("pattern"):
                continue
            if N in sw and MATE_PATTERN_ONLY and not tt.get("pattern"):
                continue                                   # D1: a bare mate count is what the score shows
            worth = MATE
        else:
            g = t.get("gain") or {}
            if N in sw and (g.get("index", 0) > rd["c"] or g.get("index", 0) >= HORIZON):
                continue                                   # the cap: nothing named past five moves (D2: ten half-moves)
            if N in sw and not _holds(tt, g, rd["line"]):
                continue
            worth = float(_letters_value(tt.get("took", [])) - _letters_value(tt.get("gave", [])))
            if N in sw and tt["kind"] in ("fork", "pin", "skewer", "discovered", "attack") and g.get("index") == tt["i"]:
                # decided at B on half A's sample: the gain completes on the tactic's own move, so the capture won it, not the tactic
                # ("would have pinned their pawn to their king (31. Rxh6+): it would have won a pawn (31. Rxh6+)")
                continue
        out.append({"i": tt["i"], "worth": worth, "tactic": tt})
    ev = _analyse_with(it, role, R, [])
    for e in ev["events"]:
        k = e["kind"]
        if k == "E1":
            if N in sw:
                continue                                   # V3.1: no bare material
            worth = float(e.get("net") or 0)
        elif k == "E2":
            if N in sw:
                continue                                   # V3.1: no bare queen trade
            worth = 0.0
        elif k == "E3":
            if N in sw and e["index"] >= HORIZON:
                continue                                   # D2
            worth = PROMOTION
        elif k == "E4":
            if N in sw and e["index"] >= HORIZON:
                continue                                   # D2: the trapped piece taken past ten half-moves
            worth = float(_piece_value(e.get("piece", "")))
            if N in sw and rd["net"] < worth:
                # decided at B on the named items (COST-2's R2-058, R2-111): "trap the rook on h8 and win it" where the line gives a
                # knight back; a trapped piece is said only where X's net on the cut line is the whole piece
                continue
        elif k == "E5":
            if e.get("how") != "mate":
                continue
            if N in sw and MATE_PATTERN_ONLY and not e.get("pattern"):
                continue                                   # D1
            worth = MATE
        else:
            continue
        # a trapped piece: the move that traps it (the one before the board it is trapped on), not its capture
        at = e["trapped_at"] - 1 if k == "E4" and e.get("trapped_at") is not None else e["index"]
        out.append({"i": at, "worth": worth, "event": e})
    if N not in sw and ev.get("forecast"):
        out.append({"i": 10 ** 6, "worth": 0.0, "forecast": ev["forecast"]})
    out.sort(key=lambda d: (d["i"], 0 if "tactic" in d else 1))
    return out, base


def choose(cands: list[dict], need: float, sw) -> dict | None:
    """V3.2: the nearest candidate worth at least *need*; with I off, the nearest (COST-3's order: the tactic, else the events)."""
    if not cands:
        return None
    if I not in sw:
        t = next((c for c in cands if "tactic" in c), None)
        return t or cands[0]
    return next((c for c in cands if c["worth"] >= need), None)


def _pawns(pair) -> float | None:
    cp, mate = pair
    if mate is not None:
        return CLIP if mate > 0 else -CLIP
    return None if cp is None else max(-CLIP, min(CLIP, cp / 100.0))


def second_gap(item: dict) -> float | None:
    """V3.3: the stored score after the move minus the second-best line's, his view, in pawns (clipped at 10)."""
    sec = item.get("second")
    if not sec:
        return None
    a = _pawns(item.get("score_after") or [None, None])
    b = _pawns([sec.get("cp"), sec.get("mate")])
    return None if a is None or b is None else a - b


def second_ok(item: dict, c: dict) -> str | None:
    """V3.3: the good move's claim against the second-best stored line; the clause to add ("wins nothing", "does not mate") or None
    (not said)."""
    sec = item.get("second")
    if not sec or not sec.get("ucis"):
        return None
    rd2 = EV.read(sec["root"], sec["ucis"], sec["x"] == "white", None, EV.ALL)
    gap = second_gap(item)
    if gap is None:
        return None
    if c["worth"] == MATE:
        if sec.get("mate") is not None and sec["mate"] > 0:
            return None
        if _mated(rd2["line"]):
            return None
        return "does not mate"
    if rd2["net"] > 0 or c["worth"] - rd2["net"] < 1:
        return None
    if "event" in c and c["event"]["kind"] == "E4":
        o4 = EV1._e4(rd2["line"])
        if o4 is not None and o4.data.get("piece") == c["event"].get("piece"):
            return None
    if gap < min(c["worth"], CLIP) / 2.0:
        return None
    return "wins nothing"


def _mated(line: EV1.Line) -> bool:
    return bool(line.moves) and line.end.is_checkmate() and line.end.turn != line.x


def their_mistake(item: dict, c: dict, line: EV1.Line) -> str | None:
    """V3.4: what their move did to the piece the tactic wins: "put their queen on e7" (the piece they moved) or "left their bishop on
    e7 unguarded" (the piece their move stopped guarding); None where neither holds."""
    if not item.get("prev_uci") or not item.get("prev_fen"):
        return None
    pb = chess.Board(item["prev_fen"])
    pm = chess.Move.from_uci(item["prev_uci"])
    if pm not in pb.legal_moves:
        return None
    root = line.boards[0]
    sqs = _target_squares(c, line)
    moved = root.piece_at(pm.to_square)
    for sq in sqs:
        if sq == pm.to_square and moved is not None and moved.piece_type != chess.KING:
            return f"put their {TA.NAME[moved.piece_type]} on {chess.square_name(sq)}"
    for sq in sqs:
        p = root.piece_at(sq)
        if p is None or p.color == line.x or p.piece_type == chess.KING:
            continue
        if pb.piece_at(sq) == p and pm.from_square in pb.attackers(p.color, sq) and not root.attackers(p.color, sq):
            return f"left their {TA.NAME[p.piece_type]} on {chess.square_name(sq)} unguarded"
    return None


def _target_squares(c: dict, line: EV1.Line) -> list[int]:
    """The squares, on the line's root board, of the pieces the tactic or event wins (only a piece still on its root square)."""
    root = line.boards[0]
    out: list[int] = []
    t = c.get("tactic")
    if t is not None:
        k = t["kind"]
        if k == "fork":
            out += [sq for sq, _pt in t["targets"]]
        elif k == "pin":
            out.append(t["square"])
        elif k in ("hanging", "loose", "removed", "overloaded", "attack"):
            out.append(t["square"])
        elif k == "discovered" and t.get("victim_square") is not None:
            out.append(t["victim_square"])
        elif k == "skewer" and t.get("capture") is not None:
            out.append(line.moves[t["capture"]].to_square)
    e = c.get("event")
    if e is not None and e["kind"] == "E4" and e.get("square") is not None:
        out.append(chess.parse_square(e["square"]))
    # a piece counts only where it stood on the root board and had not moved before the tactic
    keep = []
    for sq in out:
        p = root.piece_at(sq)
        if p is None or p.color == line.x:
            continue
        last = c.get("tactic", {}).get("i", 0) if c.get("tactic") else (c.get("event") or {}).get("index", 0)
        # checker B (4): nothing moved from or onto the square before the tactic (a rook that recaptured onto e8 is not the rook their
        # move put there)
        if all(line.moves[j].from_square != sq and line.moves[j].to_square != sq for j in range(0, min(last, len(line.moves)))):
            keep.append(sq)
    return keep


def analyse4(item: dict, kind: str, role: str, R: dict, sw=ALL) -> dict | None:
    """The line's analysis under the switches, as `cards.sentence` reads one, with "second" and "their" for G's and C's clauses; None
    where nothing is said. Checker B (5): every rule is under its switch, so a set of switches with none of N, I, G, C is COST-3's.
    - I on: the chosen candidate alone (V3.2: the nearest that explains the drop; one clause);
    - I off: COST-3's analysis (its tactic or events, and the clause after a tactic), with N's search and silences when N is on."""
    it = dict(item)
    it["_kind"] = kind
    rd = R[role]
    if I in sw:
        cands, base = candidates(it, role, R, sw)
        need = max(0.0, float(item["drop"])) / 2.0 if (kind in ("M", "C") and role != "own" and item.get("drop") is not None) else 0.0
        if N in sw and role in ("missed", "own") and _recapture(item, rd["line"]):
            cands = [c for c in cands if c["worth"] == MATE]
        if G in sw and kind == "G":
            cands = [c for c in cands if ("tactic" in c and c["i"] <= G_FIRST) or c["worth"] == MATE
                     or ("event" in c and c["event"]["kind"] == "E4" and c["i"] == 0)]
        c = choose(cands, need, sw)
        if c is None:
            return None
        a = {"events": [], "tactic": None, "then": None, "forecast": None, "why": list(base["why"])}
        if "tactic" in c:
            a["tactic"] = c["tactic"]
        elif "event" in c:
            a["events"] = [c["event"]]
        else:
            a["forecast"] = c["forecast"]
    else:
        if N in sw:
            a = _analyse_with(it, role, R, extended(rd, it["lines"][role].get("sc")))
            if a["tactic"] is None:
                a["events"] = [e for e in a["events"] if e["kind"] not in ("E1", "E2")]
            if a["tactic"] is not None and a["tactic"]["kind"] == "mate" and (a["tactic"].get("n") or 99) > MATE_MAX \
                    and not a["tactic"].get("pattern"):
                return None
            a["forecast"] = None
            if role in ("missed", "own") and _recapture(item, rd["line"]) and not (
                    (a["tactic"] or {}).get("kind") == "mate" or any(e["kind"] == "E5" for e in a["events"])):
                return None
        else:
            a = CA.analyse(it, role, R, EV.ALL)
        if a["tactic"] is None and not a["events"] and not a["forecast"]:
            return None
        c = {"tactic": a["tactic"]} if a["tactic"] is not None else ({"event": a["events"][0]} if a["events"] else {})
        c["worth"] = MATE if ((a["tactic"] or {}).get("kind") == "mate" or (a["events"] and a["events"][0]["kind"] == "E5")) \
            else float(_letters_value((a["tactic"] or {}).get("took", [])) - _letters_value((a["tactic"] or {}).get("gave", []))
                       if a["tactic"] is not None else 0.0)
        c["i"] = (a["tactic"] or {}).get("i", 0)
    if G in sw and kind == "G":
        extra = second_ok(item, c)
        if extra is None:
            return None
        a["second"] = extra
    if C in sw and role == "missed" and "C" in (item.get("kinds") or []) and kind in ("M", "C"):
        a["their"] = their_mistake(item, c, rd["line"])
    return a


def sentence4(item: dict, kind: str, role: str, R: dict, a: dict, after: bool) -> str | None:
    it = dict(item)
    it["_kind"] = kind
    s = CA.sentence(role, it, R, a, EV.ALL, after=after)
    if s is None:
        return None
    if a.get("second"):
        sec = item["second"]
        nb = CA1.move_label(sec["root"], sec["ucis"][0])
        s = s[:-1] + f"; the next best, {nb}, {a['second']}."
    if a.get("their"):
        opp = CA1.move_label(item["prev_fen"], item["prev_uci"])
        head = f"Their {opp} was a {item['prev_label']}: "
        if s.startswith(head):
            s = f"Their {opp} {a['their']}, and " + s[len(head):]
    return s


def sentences(item: dict, kind: str, sw=ALL, R: dict | None = None) -> list[str]:
    """COST-4's sentences for the item as kind "M", "C" or "G" (COST-2's order: M the punishment, then the missed line); with every switch
    off, the COST-3 core's (`cards.new_sentences`)."""
    R = R if R is not None else CA.reads(item, EV.ALL)
    out: list[str] = []
    for role in _roles(kind):
        if role not in R:
            continue
        a = analyse4(item, kind, role, R, sw)
        if a is None:
            continue
        after = bool(item.get("today")) or bool(out)
        s = sentence4(item, kind, role, R, a, after)
        if s:
            out.append(s)
    return out

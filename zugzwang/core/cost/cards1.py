"""COST-1 C: the sentences (EXPLANATIONS.md "COST-1", P8). Fixed templates over the events of `events.read_line`; no engine.

- mistake, the punishment: "{his move} lets {X} {clauses}."   "38... Kd7 lets White win a knight two moves later (41. Nxe6)."
- mistake, the missed line: "Instead, {best} {clauses}."       "Instead, 36... Rf1+ trades the rooks into a pawn ending you win."
- missed chance: "Their {move} was a {label}: {best} would have {clauses}."
- good move: "{his move} {clauses}."                           "28. Nd5 wins a knight three moves later (31. Bxe6)."

The first two events by order E5, E3, E4, E2, E1 (E4 says the win of its piece, so an E1 beside it is not said; a line that ends
in mate says the mate alone, half A's read), each not named by today's card (P7); joined with " and ". The card: today's sentence, then these, or these alone where today's card is silent.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV
from zugzwang.core.explain_text import material_phrase

COUNT = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
FORMS = ("plain", "third", "past")


def move_label(fen: str, uci: str) -> str:
    b = chess.Board(fen)
    m = chess.Move.from_uci(uci)
    n = b.fullmove_number
    return f"{n}. {b.san(m)}" if b.turn == chess.WHITE else f"{n}... {b.san(m)}"


def _v(form: str, plain: str, third: str, past: str) -> str:
    return {"plain": plain, "third": third, "past": past}[form]


def _later(e: dict) -> str:
    k = e.get("later") or 0
    if k <= 0:
        return f" at once ({e['move']})"     # COST-1 E: X's first move in the line wins it (the markers asked when)
    return f" {'a move' if k == 1 else COUNT.get(k, str(k)) + ' moves'} later ({e['move']})"


def clause(e: dict, form: str, x_name: str) -> str:
    """One event as a clause, in the plain form ("lets White win a knight"), the third person ("wins a knight") or the past
    ("would have won a knight"). *x_name* is "you", "White" or "Black"."""
    k = e["kind"]
    wins = {"you": "win", "White": "wins", "Black": "wins"}[x_name]
    if k == "E1":
        return _v(form, "win", "wins", "won") + " " + material_phrase(e["took"], e["gave"]) + _later(e)
    if k == "E2":
        # half A's read (2026-12-04): "lets White trade queens into an ending White loses" and "Instead, ... an ending you
        # lose" say nothing about why the move mattered; the result is said only when the line's side wins
        # the past form keeps one tense: "would have traded ... a pawn ending you would win" (checker C, round 1)
        res = (f" {x_name} would win" if form == "past" else f" {x_name} {wins}") if e.get("result") == "wins" else ""
        if e["ending"] == "pawn":
            what = {"rook": " the rooks", "queen": " queens"}.get(e.get("trade") or "", "")
            return _v(form, "trade", "trades", "traded") + what + " into a pawn ending" + res
        # half A's read (2026-12-04): both queens are off the board, so "trades queens" (not "an ending without queens")
        return _v(form, "trade", "trades", "traded") + " queens into an ending" + res
    if k == "E3":
        if e["how"] == "promotes":
            if e.get("piece") == "queen":
                return _v(form, "queen", "queens", "queened") + f" a pawn ({e['move']})"
            return _v(form, "promote", "promotes", "promoted") + f" a pawn to a {e['piece']} ({e['move']})"
        # half A's read: "lets White leave White's h-pawn" read badly; the pawn is X's own
        return _v(form, "get", "gets", "got") + f" {'an' if e['file'] in 'aefh' else 'a'} {e['file']}-pawn that cannot be stopped"
    if k == "E4":
        return (_v(form, "trap", "traps", "trapped") + f" the {e['piece']} on {e['square']} and "
                + _v(form, "win", "wins", "won") + " it")
    if k == "E5":
        if e["how"] == "mate":
            return _v(form, "mate", "mates", "mated") + f" in {e['n']}"
        # "lets White make a mate threat", "leads to a mate threat", "would have led to a mate threat"
        # half A's read: the threat can come late in the line, so it is named with the move that makes it
        return _v(form, "make", "leads to", "led to") + f" a mate threat ({e['move']}, threatening {e['mate_move']})"
    raise ValueError(k)


def chosen(events: list[dict]) -> list[dict]:
    """P8: the events to say: not named by today's card, the first two by ORDER, an E1 dropped beside an E4."""
    # checker C, round 1: an ending without a result ("trades queens into an ending.") says nothing about the cost, as "X
    # loses" did not: E2 is said only with its result, "X wins"
    events = [e for e in events if not (e["kind"] == "E2" and e.get("result") != "wins")]
    if any(e["kind"] == "E5" and e.get("how") == "mate" for e in events):
        # half A's read: a line that ends in mate is about the mate; the material and pawns on the way are not said
        return [e for e in events if e["kind"] == "E5" and not e.get("named")]
    evs = sorted([e for e in events if not e.get("named")], key=lambda e: EV.ORDER.index(e["kind"]))
    if any(e["kind"] == "E4" for e in evs) or any(e["kind"] == "E3" and e.get("how") == "promotes" for e in evs):
        # E4 says the win of its piece; beside a promotion, E1 would read "wins a queen for the pawn" (checker B, round 2)
        evs = [e for e in evs if e["kind"] != "E1"]
    return evs[:2]


def _name(line_x: str, him: str) -> str:
    return "you" if line_x == him else ("White" if line_x == "white" else "Black")


def sentence(role: str, item: dict, line: dict, him: str, after: bool = True) -> str | None:
    """The sentence of one line (role "punish", "missed", "chance" or "own"), or None where it has no event to say."""
    evs = chosen(line["events"])
    if not evs:
        return None
    x_name = _name(line["x"], him)
    if role == "punish":
        body = " and ".join(clause(e, "plain", x_name) for e in evs)
        return f"{move_label(item['fen'], item['uci'])} lets {x_name} {body}."
    best = move_label(line["root"], line["ucis"][0])
    if role == "missed":
        body = " and ".join(clause(e, "third", x_name) for e in evs)
        if not after:
            # checker C, round 1: "Instead," points back at a sentence; with none before it, the best move is named as such
            return f"{best} was better: it {body}."
        return f"Instead, {best} {body}."
    if role == "chance":
        opp = move_label(item["prev_fen"], item["prev_uci"])
        return (f"Their {opp} was a {item['prev_label']}: {best} would have "
                + " and ".join(clause(e, "past", x_name) for e in evs) + ".")
    if role == "own":
        return f"{move_label(item['fen'], item['uci'])} " + " and ".join(clause(e, "third", x_name) for e in evs) + "."
    raise ValueError(role)


def new_sentences(item: dict, kind: str) -> list[str]:
    """COST-1's sentences for the item as kind "M", "C" or "G" (P8): M the punishment, then the missed line (C's sentence in its
    place when the move is also a missed chance); C its sentence; G the move's own line."""
    him = item["colour"] if "colour" in item else ("white" if chess.Board(item["fen"]).turn else "black")
    ls = item["lines"]
    out: list[str | None] = []
    if kind == "M":
        if "punish" in ls:
            out.append(sentence("punish", item, ls["punish"], him))
        if "missed" in ls:
            after = bool(item.get("today")) or any(out)
            out.append(sentence("chance" if "C" in item["kinds"] else "missed", item, ls["missed"], him, after=after))
    elif kind == "C":
        if "missed" in ls:
            out.append(sentence("chance", item, ls["missed"], him))
    elif kind == "G":
        if "own" in ls:
            out.append(sentence("own", item, ls["own"], him))
    return [s for s in out if s]


def card(item: dict, kind: str) -> str | None:
    """Today's sentence, then COST-1's, or COST-1's alone; None where COST-1 has nothing to say."""
    new = new_sentences(item, kind)
    if not new:
        return None
    return " ".join(([item["today"]] if item.get("today") else []) + new)

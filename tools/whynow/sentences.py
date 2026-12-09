"""W5: the fixed sentence per change kind. No engine.

"Their {u} {change}, so {m} {clause}." for a good move; "… so {m} {past clause}." for a missed chance.
"""
from __future__ import annotations

import chess

from zugzwang.core.cost import events1 as EV1

NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
        chess.KING: "king"}
LETTER = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen"}
ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth"}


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
        return f"put the {NAME[c['piece']]} on {sq(c['b'])}"
    if k == "unprotected":
        return f"left the {NAME[c['piece']]} on {sq(c['t'])} unprotected"
    if k == "defender":
        what = f"the {NAME[c['guarded']]} on {sq(c['s'])}" if c.get("guarded") else sq(c["s"])
        return f"took the {NAME[c['piece']]} off {sq(c['a'])}, where it guarded {what}"
    if k == "line":
        return f"opened {direction(c['q'], c['s'])} for your {NAME[c['slider']]} on {sq(c['q'])}"
    raise ValueError(k)


WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


def _pieces(letters: list[str]) -> str:
    names = [LETTER[p] for p in letters]
    if len(names) == 1:
        return f"the {names[0]}"
    parts = []
    for n in dict.fromkeys(names):
        k = names.count(n)
        parts.append(f"a {n}" if k == 1 else f"{WORDS.get(k, k)} {n}s")
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def gain_suffix(g: dict | None) -> str:
    """What it wins, only from the captures (COST-2's Q9, `by_captures`); none where the pieces come from the counts (a promotion)."""
    if not g or not g.get("took") or not g.get("by_captures"):
        return ""
    s = f", winning {_pieces(g['took'])}"
    if g.get("gave"):
        s += f" for {_pieces(g['gave']).replace('the ', 'a ', 1) if len(g['gave']) == 1 else _pieces(g['gave'])}"
    return s


#: WHY-NOW C round 2 (round 1's 3, 9, 10, 14, 16, 19, 37: the gain misstated, or the tactic after the move not what wins): no
#: ", winning …" clause, and a tactic whose move is not his move itself is said only when it mates; a mate's length is the fresh search's.
ROUND2 = True


def tactic_clause(t: dict, line: EV1.Line, g: dict | None, past: bool, mate_n: int | None = None) -> str | None:
    """The clause after "so {m}": now / past; the tactic's own move named when it is not m. Round 2: None where nothing is said."""
    k = t["kind"]
    if ROUND2:
        g = None
        if k != "mate" and t["i"] != 0:
            return None
    if k == "mate":
        n = (mate_n if ROUND2 else t.get("n")) or 1
        pat = t.get("pattern")
        tail = " on the back rank" if pat == "back rank" else (" with a smothered mate" if pat == "smothered" else "")
        if n == 1:
            return ("would have been mate" if past else "is now mate") + tail
        return (f"would have mated in {n}" if past else f"now mates in {n}") + tail
    if k == "fork":
        a, b = (NAME[int(t["targets"][0][1])], NAME[int(t["targets"][1][1])])
        what = f"the {a} and the {b}"
        own = ("would have forked " if past else "now forks ") + what
        lead = f"a fork of {what}"
    elif k == "pin":
        what = f"the {NAME[t['pinned']]}"
        own = ("would have pinned " if past else "now pins ") + what + " to the king"
        lead = f"a pin of {what}"
    elif k == "skewer":
        what = f"the {NAME[t['front']]} and the {NAME[t['back']]}"
        own = ("would have skewered " if past else "now skewers ") + what
        lead = f"a skewer of {what}"
    elif k == "discovered":
        if t.get("check"):
            own = "would have given a discovered check" if past else "now gives a discovered check"
            lead = "a discovered check"
        else:
            what = f"the {NAME[t['victim']]}"
            own = ("would have uncovered an attack on " if past else "now uncovers an attack on ") + what
            lead = f"a discovered attack on {what}"
    elif k == "hanging":
        own = ("would have won" if past else "now wins") + f" the {NAME[t['victim']]} on {sq(t['square'])}"
        return own
    else:
        raise ValueError(k)
    if t["i"] == 0:
        return own + gain_suffix(g)
    return ("would have led to " if past else "now leads to ") + lead + f" ({line.san(t['i'])})" + gain_suffix(g)


def sentence(b0: chess.Board, u: chess.Move, p_now: chess.Board, m: chess.Move, change: dict, t: dict, line: EV1.Line,
             g: dict | None, past: bool, mate_n: int | None = None) -> str | None:
    clause = tactic_clause(t, line, g, past, mate_n)
    if clause is None:
        return None
    return f"Their {numbered(b0, u)} {change_clause(change)}, so {numbered(p_now, m)} {clause}."

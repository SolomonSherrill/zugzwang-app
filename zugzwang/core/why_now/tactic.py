"""WHY-NOW W2 (moved from `tools/whynow/tactic.py`, WHY-NOW-2 Y2): the tactic that wins, by the app's detectors
(`zugzwang/core/themes.py` through `zugzwang/core/cost/tactics.py`, read only). No engine.

As COST-2's Q4 reads them, with two differences fixed by W2: the line starts at index 0 (his move, or the missed best move) and a loose
piece taken by that move or a mate in 1 given by it counts (here the move itself is the tactic); COST-3's trigger ("attack") is not used.
"""
from __future__ import annotations

import chess

from zugzwang.core import line_check as LC
from zugzwang.core.cost import events as CE
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import tactics as TA

KINDS = ("mate", "fork", "skewer", "pin", "discovered", "hanging")
WINDOW = TA.WINDOW


def find_all(line: EV1.Line) -> list[dict]:
    """Every tactic of X's from index 0, the earliest tactic move first, ties by COST-2's order."""
    if not line.moves or line.boards[0].turn != line.x:
        return []
    tl = TA.theme_line(line, 0)
    found = []
    for _, f in (("mate", TA._mate), ("fork", TA._fork), ("skewer", TA._skewer),
                    ("pin", lambda t: TA._pin(t, line.boards[0])), ("discovered", TA._discovered), ("hanging", TA._hanging)):
        try:
            d = f(tl)
        except (AssertionError, IndexError, ValueError):
            d = None
        if d:
            found.append(dict(d))
    found.sort(key=lambda d: (d["i"], TA.ORDER.index(d["kind"])))
    return found


def gain(line: EV1.Line, t: dict, sc: float | None) -> dict | None:
    """What a tactic other than a mate wins: `cost.events.window_gain`'s read (the line cut two moves of X's after the tactic's move,
    or the capture's + 2, settled; COST-1's E1 there; held by sc, X's score in pawns), the gain allowed at index 0 when the tactic is
    at index 0 (a loose piece taken by the move itself). Its pieces by COST-2's Q9 where they add up to the net."""
    x = line.x
    end = max(t["i"] + 4, t.get("capture", t["i"]) + 2)
    w = CE.cut_line(line, min(end, len(line.moves) - 1))
    e = EV1._e1(w)
    if e is None or e.index < t["i"] or not EV1.holds(sc, EV1.balance(line.boards[0], x) + LC.MATERIAL_GAIN - EV1.MU):
        return None
    d = dict(e.data, index=e.index)
    tg = CE.by_captures(w, x)
    if tg is not None and tg[0] and sum(CE.VALUE[CE._t(p)] for p in tg[0]) - sum(CE.VALUE[CE._t(p)] for p in tg[1]) == d["net"]:
        d["took"], d["gave"] = tg
        d["by_captures"] = True
    return d


def winning(line: EV1.Line, sc: float | None) -> tuple[dict | None, dict | None]:
    """W2: the first tactic (by the order above) that wins: a mate, or another with a gain. (None, None) when none does."""
    for t in find_all(line):
        if t["kind"] == "mate":
            return t, None
        g = gain(line, t, sc)
        if g is not None:
            return t, g
    return None, None


def best_gain(line: EV1.Line, sc: float | None) -> tuple[int, bool]:
    """W3 "less": the largest net any tactic on the line wins (0 for none), and whether a tactic mates."""
    best, mates = 0, False
    for t in find_all(line):
        if t["kind"] == "mate":
            mates = True
            continue
        g = gain(line, t, sc)
        if g is not None:
            best = max(best, int(g["net"]))
    return best, mates


def to_json(t: dict | None) -> dict | None:
    if t is None:
        return None
    return {k: ([list(v) for v in val] if k == "targets" else val) for k, val in t.items()}


def mate_index(line: EV1.Line, t: dict) -> int | None:
    """The index of the mating move in the window (X's move after which the board is mate)."""
    for j in range(t["i"], min(len(line.moves), WINDOW), 2):
        if line.boards[j + 1].is_checkmate():
            return j
    return None


__all__ = ["KINDS", "find_all", "gain", "winning", "best_gain", "to_json", "mate_index", "chess"]

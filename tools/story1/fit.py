"""STORY-1 C: each character's rule, its thresholds chosen on half A against the markers' majority (U6): the most games found among the settings of precision 0.80 or more;
the same with each game left out in turn; what the markers said where the rule is wrong. No engine.

    python tools/story1/fit.py            # review/scratch/story1/fit.out
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from itertools import product

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story1 import common as S  # noqa: E402
from tools.story1 import measure as ME  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402

BAR = 0.80


def board_lost(r) -> bool:
    return bool(r["winner"]) and not r["off"]


def longest(r, k, side=None):
    return max((z - a + 1 for s, a, z in r[k] if side is None or s == side), default=0)


def loser(r):
    return {"white": "black", "black": "white"}.get(r["winner"])


def swaps(r, k):
    return len(r[k]) - 1


def top(r):
    return r["lost"][0][0] if r["lost"] else 0.0


RULES = {
    "ONE": (lambda r, a, b, c: board_lost(r) and r["top_from"] <= a * r["n"] and r["top_from"] <= b and r["best_loser"] <= c, [(0.2, 0.3, 0.4, 0.5), (16, 20, 24, 30, 99), (0.55, 0.6, 0.65, 0.7)]),
    "BACK": (lambda r, k, a: r[k] >= a, [("alt60", "alt65", "alt70", "alt75", "alt80"), (1, 2, 3)]),
    "TURN": (lambda r, a, b, c: board_lost(r) and r["best_loser"] >= a and longest(r, "runs60", loser(r)) >= b and r["alt70"] <= c, [(0.60, 0.65, 0.7, 0.75, 0.8), (2, 4, 6, 10), (1, 2, 9)]),
    "LEVEL": (lambda r, a, b, c: board_lost(r) and r["tip"] >= a * r["n"] and r["tip"] >= b and r["dev_before"] <= c, [(0.4, 0.45, 0.5, 0.55, 0.6, 0.7), (16, 20, 24), (0.15, 0.2, 0.225, 0.25, 0.275, 0.3)]),
    "EVEN": (lambda r, a: r["max_dev"] <= a, [(0.1, 0.15, 0.2, 0.225, 0.25, 0.3)]),
    "QUIET": (lambda r, a, b, c: board_lost(r) and r["wild_before"] <= a and r["tip"] >= b and r["checks_before"] <= c, [(0.012, 0.014, 0.016, 0.018, 0.02, 0.025), (24, 30, 36, 44), (0, 1, 2, 4)]),
    "KING": (lambda r, a, b, c: r["term"] == "checkmate" and r["mate_lead"] <= a and r["att_pnr"] >= b and r["hunts"][r["winner"]][5] >= c, [(0, 1, 2, 3, 5), (1, 2, 3), (0, 10, 13, 16, 19, 22)]),
    "SQUEEZE": (lambda r, a, b, c: board_lost(r) and bool(r["lost"]) and top(r) <= a and r["lost_n"] >= b and r["n"] >= c, [(0.10, 0.12, 0.14, 0.16, 0.18, 0.2), (3, 4, 5, 6, 8), (40, 50, 60)]),
    "BLOW": (lambda r, a, b: board_lost(r) and top(r) >= a and top(r) >= b * r["lost_total"], [(0.1, 0.15, 0.2, 0.25, 0.3), (0.3, 0.4, 0.5, 0.6, 0.7, 0.8)]),
    "SERIES": (lambda r, a, b: board_lost(r) and top(r) <= a * max(0.01, r["lost_total"]) and r["lost_n"] >= b, [(0.3, 0.4, 0.5, 0.6), (3, 4, 5, 6)]),
    "ENDING": (lambda r, a, b: r["end"] is not None and r["open_end"] >= a and r["open_end"] >= b * r["n"], [(10, 12, 16, 18, 21, 24, 30), (0, 0.15, 0.2, 0.25, 0.3)]),
    "PAWN": (lambda r, a, b: board_lost(r) and r["promo_lead"] is not None and a <= r["promo_lead"] <= b, [(-3, 0), (0, 1, 2, 3, 5, 8)]),
    "DEVELOP": (lambda r, a, b, c: board_lost(r) and r["l_king_home"] and not r["castled"] and r["dev_gap"] >= a and r["lq12"] >= b and (r["pnr"] or r["n"]) <= c, [(-4, 0, 1, 2), (0, 1, 2, 3, 4), (24, 30, 40, 60)]),
    "CLOCK": (lambda r, a: r["term"] == "timeout" or bool(r.get("clock0")) and (r.get("clock_blow") if r.get("clock_blow") is not None else 1e9) <= a * r["clock0"], [(0, 0.05, 0.1, 0.15, 0.2, 0.25)]),
    "LETGO": (lambda r, k, a: (r["off"] or not r["winner"]) and max((z - x + 1 for s, x, z in r[k] if s != r["winner"]), default=0) >= a, [("runs70", "runs80"), (2, 3, 5, 8)]),
    "UNDECIDED": (lambda r, a: r["off"], [(0,)]),
    # BACK and TURN joined, as the words were kept: the loser once stood well, or who stood well changed
    "SWING": (lambda r, a, b, c: board_lost(r) and r["best_loser"] >= a and longest(r, "runs60", loser(r)) >= b or r["alt70"] >= c, [(0.6, 0.65, 0.7, 0.75), (2, 4, 6), (2, 3, 9)]),           # one change in a game that was drawn or ended off the board is LETGO's own meaning
    # quiet by the free words or the list: the list's markers left it out where another word said more (3 games against 10)
    "QUIET?": (lambda r, a, b: r["wild_live"] <= a and (r["tip"] if r["winner"] else r["n"]) >= b, [(0.016, 0.018, 0.02, 0.022, 0.024, 0.026, 0.028, 0.03), (16, 20, 24, 28, 32)]),
}


def best(rule, grid, data, code, least: int = 2):
    out = None
    for ps in product(*grid):
        hit = [c[code] >= 2 for r, c in data if rule(r, *ps)]
        k, n = sum(hit), len(hit)
        if n and (k / n >= BAR):
            x = (k, -n, ps)
            out = max(out, x, key=lambda y: y[:2]) if out else x
    if out is None:
        for ps in product(*grid):
            hit = [c[code] >= 2 for r, c in data if rule(r, *ps)]
            k, n = sum(hit), len(hit)
            if k >= least:
                x = (k / n, k, ps)
                out = max(out, x, key=lambda y: y[:2]) if out else x
        return (out[2], False) if out else (None, False)
    return out[2], True


def main() -> None:
    data = ME.marked("L")
    free = {r["key"]: c for r, c in ME.marked("B")}
    by = json.loads((S.MARKS / "L.codes.json").read_text())
    for r, c in data:
        c["SWING"] = sum(bool({"BACK", "TURN"} & set(m)) for m in by[str(r["i"])].values())
        c["QUIET?"] = max(c["QUIET"], free.get(r["key"], Counter())["QUIET"])
    L = [f"STORY-1 C: {len(data)} games of half A (B's sixty and the second set), the rules against the majority of three markers given the list", ""]
    for code, (rule, grid) in RULES.items():
        ps, ok = best(rule, grid, data, code)
        pos = sum(c[code] >= 2 for _, c in data)
        if ps is None:
            L.append(f"{code:<10} {pos} games; no setting finds two")
            continue
        hits = [(r, c) for r, c in data if rule(r, *ps)]
        k = sum(c[code] >= 2 for _, c in hits)
        lo_k = lo_n = 0
        for i in range(len(data)):
            rest = data[:i] + data[i + 1:]
            q, _ = best(rule, grid, rest, code)
            if q and rule(data[i][0], *q):
                lo_n += 1
                lo_k += data[i][1][code] >= 2
        wrong = [(r, c) for r, c in hits if c[code] < 2]
        said = Counter(x for _, c in wrong for x, v in c.items() if v >= 2)
        L.append(f"{code:<10} {pos} games; {ps}{'' if ok else '  UNDER 0.80'}: precision {S.rate(k, len(hits))}, finds {S.rate(k, pos)}; one game left out: {S.rate(lo_k, lo_n)}")
        L.append(f"           one marker of three said it in {sum(c[code] == 1 for _, c in wrong)} of the {len(wrong)} wrong; there they said {dict(said.most_common(6))}; wrong games {[r['i'] for r, _ in wrong]}; missed {[r['i'] for r, c in data if c[code] >= 2 and not rule(r, *ps)]}")
    # who changed the lead: "back and forth" where it changed twice or more, "a turnaround" where once
    for name, f in (("BACK, alt70 of 2 or more", lambda r: r["alt70"] >= 2), ("BACK, alt75 of 2 or more", lambda r: r["alt75"] >= 2), ("BACK, alt80 of 2 or more", lambda r: r["alt80"] >= 2), ("TURN, the rest of SWING's", lambda r: r["alt70"] < 2 and board_lost(r) and r["best_loser"] >= 0.65 and longest(r, "runs60", loser(r)) >= 4)):
        hit = [c[name[:4]] >= 2 for r, c in data if f(r)]
        L.append(f"{name}: {S.rate(sum(hit), len(hit))}")
    L += ["", "The rules as story.py has them now (kinds()), on the same games: some were narrowed after a round of marks or a check, by what was found there; here is what that did on half A"]
    G = S.games([(r["corpus"], r["key"]) for r, _ in data])
    K = {k: ST.kinds(ST.Shape(ST.View(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination), g.clocks)) for k, g in G.items()}
    for kind, code in (("one side", "ONE"), ("swing", "SWING"), ("both ways", "BACK"), ("level", "LEVEL"), ("quiet", "QUIET?"), ("king", "KING"), ("ending", "ENDING"), ("pawn", "PAWN"), ("let go", "LETGO"), ("undecided", "UNDECIDED")):
        hits = [(r, c) for r, c in data if kind in K[r["corpus"], r["key"]]]
        k, wrong = sum(c[code] >= 2 for _, c in hits), [c for _, c in hits if c[code] < 2]
        L.append(f"{kind:<10} ({code}): precision {S.rate(k, len(hits)) if hits else 'no game'}, finds {S.rate(k, sum(c[code] >= 2 for _, c in data))}; where it is wrong they said {dict(Counter(x for c in wrong for x, v in c.items() if v >= 2 and x not in ('BLOW', 'SERIES')).most_common(4))}")
    none = [r for r, _ in data if not K[r["corpus"], r["key"]] & set(ST.BASE)]
    L.append(f"no leading character holds in {S.rate(len(none), len(data))} of them")
    (S.SCRATCH / "fit.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

"""SHIP-2 C: word-for-word parity on 300 of his games: every card of the tree before this run against this tree's, each change put in one of the run's listed kinds.

    python tools/ship2/parity.py THEN NOW COSTNOW [--games 300]      # say.py's studies, and cost.py's run of this tree; review/scratch/ship2/parity.out

THEN is main's cards (the study made on c6316e87), NOW this tree's. COSTNOW checks the builds: the sets are one constant (config.COST_SETS), so the same texts
come from a checkout, a packaged build and the website (tests/test_ship2.py and desktop/src/lib/build.test.ts hold it); its rows are only counted here. No engine."""
from __future__ import annotations

import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.ship2 import common as S2  # noqa: E402

COUNT = re.compile(r"\bby move \d+")
START = re.compile(r", starting with \d+\.(?:\.\.)?\S+?(?=[.,]|$)")


def kind(a: str | None, b: str | None, sa: str | None, sb: str | None, form: str | None) -> str | None:
    """The listed kind of a changed card, or None."""
    if b is None:
        return "B: a far-off count gone silent" if COUNT.search(a or "") else "B: a gain the first two moves do not complete, gone silent"
    if a is None:
        return "B: a tactic named where the card was silent"
    if sb == "brilliant":
        return "F: a brilliant's reason"
    if form in ("settled", "missed"):
        return "B: the move that wins it named"
    if form in ("loses", "leaves"):
        return "E: the lost piece named as whose piece"
    if sb == "engine_line":
        bare = lambda s: re.sub(r"\s+", " ", START.sub("", COUNT.sub("", s))).replace(" .", ".").replace(" ,", ",")   # noqa: E731
        if bare(a) == bare(b):
            return "B: the engine's line says its first move, not a count"
        return "E: the engine's line without \"at least\" or a count of worth"
    if sb in ("only_move", "allowed_by") and (COUNT.search(a) or sa == "loss"):
        return "B: a count gone, the next text speaks"
    return None


def main() -> int:
    then, now, cost = sys.argv[1:4]
    n = int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 300
    A = {(r["corpus"], r["key"], r["ply"]): r for r in S2.rows(then)}
    B = [r for r in S2.rows(now) if r["corpus"] == "his"]
    games = set(sorted({r["key"] for r in B}, key=lambda k: S2.order("ship2-parity", k, 0))[:n])
    c, ex, total, same = Counter(), defaultdict(list), 0, 0
    for r in B:
        if r["key"] not in games:
            continue
        total += 1
        o = A["his", r["key"], r["ply"]]
        if o["card"] == r["card"]:
            same += 1
            continue
        k = kind(o["card"], r["card"], o["source"], r["source"], r["form"]) or "NOT LISTED"
        c[k] += 1
        ex[k].append((r, o["card"], r["card"]))
    L = [f"SHIP-2 parity, {then} against {now}: {len(games)} of his games, {total} moves; word for word the same {same}; changed {total - same}"]
    for k, v in sorted(c.items()):
        L.append(f"  {v}  {k}")
        for r, a, b in sorted(ex[k], key=lambda x: S2.order("p", x[0]["key"], x[0]["ply"]))[: 40 if k == "NOT LISTED" else 2]:
            L.append(f"       {r['key']} {r['ply']}: {a!r} -> {b!r}")
    from tools.ship2 import cost as CO
    from zugzwang import config as C
    R = [r for r in CO.out_rows(cost) if r["key"] in games]
    said = sum(bool(r["sentence"] or r["line"]) for r in R)
    L.append(f"the cost's sets in every build: {sorted(C.COST_SETS)}; {len(R)} of these games' bad moves (half B) with a set, {said} with a text of the cost")
    L.append("the games: " + " ".join(sorted(games)))
    (S2.SCRATCH / "parity.out").write_text("\n".join(L) + "\n")
    print("\n".join(L[:-1]))
    return int(bool(c["NOT LISTED"]))


if __name__ == "__main__":
    raise SystemExit(main())

"""SHIP-2 B, E: what changed between two passes of tools/ship2/say.py: counts by kind of change, and a seeded sample of each. No engine.

    python tools/ship2/changed.py THEN NOW [--half A] [--n 8]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.ship2 import common as S2  # noqa: E402


def shape(s: str | None) -> str:
    """A sentence without its moves, squares, sides and pieces."""
    if not s:
        return "(none)"
    s = re.sub(r"\d+\.(?:\.\.)?\s?\S+(?: \S*[a-h][1-8]\S*)*", "#", s)
    s = re.sub(r"\b(?:White|Black)\b", "Side", s)
    s = re.sub(r"\b(?:a |an |the |your |two |three )*(?:pawn|knight|bishop|rook|queen)s?\b(?: on [a-h][1-8])?", "P", s)
    s = re.sub(r"by move \d+", "by move N", s)
    s = re.sub(r"^[KQRBNa-hO][\w=+#x-]*(?= would)", "#", s)
    return s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("then")
    ap.add_argument("now")
    ap.add_argument("--half")
    ap.add_argument("--n", type=int, default=4)
    a = ap.parse_args()
    A = {(r["corpus"], r["key"], r["ply"]): r for r in S2.rows(a.then)}
    n, ex = Counter(), defaultdict(list)
    for r in S2.rows(a.now):
        if a.half and r["half"] != a.half:
            continue
        o = A[r["corpus"], r["key"], r["ply"]]
        if o["card"] == r["card"]:
            continue
        k = (shape(o["card"]), shape(r["card"]))
        n[k] += 1
        ex[k].append((o, r))
    print(f"{sum(n.values())} cards changed, {len(n)} kinds")
    for k, c in n.most_common():
        print(f"\n== {c}  {k[0]}  ->  {k[1]}")
        for o, r in sorted(ex[k], key=lambda x: S2.order("changed", x[1]["key"], x[1]["ply"]))[: a.n if c > 10 else 1]:
            print(f"   {r['label']} | {r['fen']} | {r['played']} | after {' '.join(r['after'][:8])}\n      was: {o['card']}\n      now: {r['card']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

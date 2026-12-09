"""COST-4 B: a seeded sample of half A's sentences per set, COST-3's core beside COST-4's (no engine).

    python tools/cost4/sample.py [--n 25] [--seed 20261209] [--sets M,G,C]
"""
from __future__ import annotations

import argparse
import random
import sys

from tools.cost4 import common as C  # noqa: E402
from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import reason as RS


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25)
    ap.add_argument("--seed", type=int, default=20261209)
    ap.add_argument("--sets", default="M,G,C")
    ap.add_argument("--said", action="store_true", help="only items COST-4 says something on")
    a = ap.parse_args()
    by: dict[str, list] = {k: [] for k in a.sets.split(",")}
    for it in C.items():
        if C.half(it["key"]) != 0:
            continue
        for k in RS.sets_of(it):
            if k in by:
                by[k].append(it)
    rng = random.Random(a.seed)
    for k, its in by.items():
        rng.shuffle(its)
        shown = 0
        print(f"\n## {k} (half A population {len(its)})")
        for it in its:
            R = CA.reads(it, EV.ALL)
            old = " ".join(CA.new_sentences(it, k, EV.ALL, R)) or None
            new = " ".join(RS.sentences(it, k, RS.ALL, R)) or None
            if a.said and not new:
                continue
            print(f"- {it['key']} ply {it['ply']} {it['phase']} {it['label']} drop {it.get('drop')}\n  today: {it.get('today')}\n"
                  f"  cost3: {old}\n  cost4: {new}")
            shown += 1
            if shown >= a.n:
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())

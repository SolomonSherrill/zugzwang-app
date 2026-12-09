"""COST-2 C: a seeded sample of the good-and-bad lines (Q10) over a run's items, per label and phase, today's line and its effect
beside, keyed by platform game id and ply (EXPLANATIONS.md "COST-2", "a sample at every stage"). No engine: it reads run.py's output
(after fill.py).

    python tools/cost2/lines.py .work/cost2/items2.jsonl 5 > review/scratch/cost2/c_lines.out

Half A's games only (half B is the markers'). Per label (inaccuracy, mistake, miss, blunder) and phase, n lines drawn from those with a
line ("but", the cost alone), and the counts of every form.
"""
from __future__ import annotations

import json
import os
import random
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost2 import common as C  # noqa: E402

LABELS = ("inaccuracy", "mistake", "miss", "blunder")
PHASES = ("opening", "middlegame", "endgame")
SEED = 20261206


def main() -> int:
    from tools.cost1 import marks as MK
    from tools.cost2 import cards as CA
    path, n = sys.argv[1], int(sys.argv[2])
    forms: dict = defaultdict(Counter)
    pool: dict = defaultdict(list)
    for line in open(path):
        it = json.loads(line)
        if "L" not in it["kinds"] or C.half(it["key"]) != 0:
            continue
        text, form = CA.good_bad(it)
        forms[(it["label"], it["phase"])][form] += 1
        if text:
            pool[(it["label"], it["phase"])].append((it, text, form))
    rng = random.Random(SEED)
    print(f"# COST-2 C: the good-and-bad lines over {os.path.basename(path)}, half A's games; {n} per label and phase, seed {SEED}")
    print()
    print("| label | phase | but | cost (no effect) | cost (the effect contradicts it) | no cost |")
    print("|---|---|---|---|---|---|")
    for lab in LABELS:
        for ph in PHASES:
            f = forms[(lab, ph)]
            print(f"| {lab} | {ph} | {f['but']} | {f['cost (no effect)']} | {f['cost (the effect contradicts it)']} | {f['no cost']} |")
    for lab in LABELS:
        for ph in PHASES:
            got = pool[(lab, ph)]
            pick = sorted(rng.sample(got, min(n, len(got))), key=lambda g: C.item_order(g[0]["key"], g[0]["ply"], "L"))
            print()
            print(f"## {lab}, {ph} ({len(got)} with a line)")
            for it, text, form in pick:
                print(f"{it['key']} ply {it['ply']} {it['label']}")
                print(f"  today: {it.get('today')}")
                print(f"  today's line: {it.get('today_line')}  (the effect: {it.get('effect')})")
                print(f"  new line ({form}): {text}")
                for role in ("missed", "punish"):
                    lj = it["lines"].get(role)
                    if lj and lj["ucis"]:
                        print(f"   {role}: {MK.numbered(lj['root'], lj['ucis'], 16)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

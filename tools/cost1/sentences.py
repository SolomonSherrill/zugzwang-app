"""COST-1 C: a seeded sample of the sentences over a run.py output, per kind, keyed by platform game id and ply (EXPLANATIONS.md
"COST-1", P8; "a sample at every stage"). No engine.

    python tools/cost1/sentences.py .work/cost1/c_sampleA.jsonl 15 > review/scratch/cost1/c_sentences.out
"""
from __future__ import annotations

import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost1 import cards as CA  # noqa: E402
from tools.cost1 import common as C  # noqa: E402


def rendered(items: list[dict]) -> list[tuple[str, dict, list[str]]]:
    out = []
    for it in items:
        for k in it["kinds"]:
            if k == "M" and it.get("m_kind") == "explained":
                continue
            s = CA.new_sentences(it, k)
            if s:
                out.append((k, it, s))
    return out


def main() -> int:
    items = [json.loads(line) for line in open(sys.argv[1])]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    got = rendered(items)
    print(f"# COST-1 sentences over {os.path.basename(sys.argv[1])}: {len(items)} items, with a sentence "
          + ", ".join(f"{k} {v}" for k, v in sorted(Counter(k for k, _i, _s in got).items())) + f"; {n} per kind, seed {C.SEED}")
    rnd = random.Random(C.SEED)
    for kind in ("M", "C", "G"):
        pool = [g for g in got if g[0] == kind]
        rnd.shuffle(pool)
        print(f"\n## {kind}")
        for _k, it, s in pool[:n]:
            print(f"{it['key']} ply {it['ply']} {it['phase']} {it['label']}{' ' + it['m_kind'] if kind == 'M' else ''}")
            print(f"  today: {it.get('today')}")
            print(f"  new:   {' '.join(s)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

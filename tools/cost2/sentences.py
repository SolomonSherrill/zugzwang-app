"""COST-2 B/C: a seeded sample of the sentences and good-and-bad lines over a run.py output, per kind, keyed by platform game id
and ply, COST-1's sentence beside (EXPLANATIONS.md "COST-2", "a sample at every stage"). No engine.

    python tools/cost2/sentences.py .work/cost2/sampleA.jsonl 12 > review/scratch/cost2/b_sentences.out
"""
from __future__ import annotations

import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost1 import cards as CA1  # noqa: E402
from tools.cost2 import cards as CA  # noqa: E402

SEED = 20261206


def cost1_view(it: dict) -> dict:
    """The item as COST-1's cards read it (its events from the whole lines, no switch on)."""
    from tools.cost2 import events as EV
    o = dict(it)
    o["lines"] = {}
    for role, ln in it["lines"].items():
        rd = EV.read(ln["root"], ln["ucis"], ln["x"] == "white", ln.get("sc"), frozenset())
        evs = [dict(e) for e in rd["events"]]
        for e in evs:
            e["named"] = CA._named(e, it.get("today"))
        o["lines"][role] = {"root": ln["root"], "ucis": ln["ucis"], "x": ln["x"], "events": evs}
    return o


def main() -> int:
    items = [json.loads(line) for line in open(sys.argv[1])]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    got = Counter()
    pools: dict = {"M": [], "C": [], "G": [], "L": []}
    for it in items:
        for k in it["kinds"]:
            if k == "M" and it.get("m_kind") == "explained":
                continue
            if k == "L":
                line, form = CA.good_bad(it)
                got[("L", form)] += 1
                if line:
                    pools["L"].append((it, line, form))
                continue
            s = CA.new_sentences(it, k)
            got[(k, bool(s))] += 1
            if s:
                pools[k].append((it, s))
    print(f"# COST-2 sentences over {os.path.basename(sys.argv[1])}: {len(items)} items; " +
          ", ".join(f"{k[0]} {k[1]} {v}" for k, v in sorted(got.items(), key=str)) + f"; {n} per kind, seed {SEED}")
    rnd = random.Random(SEED)
    for kind in ("M", "C", "G", "L"):
        pool = pools[kind]
        rnd.shuffle(pool)
        print(f"\n## {kind}")
        for row in pool[:n]:
            it = row[0]
            print(f"{it['key']} ply {it['ply']} {it['phase']} {it['label']}{' ' + it['m_kind'] if kind == 'M' else ''}")
            print(f"  today: {it.get('today')}")
            if kind == "L":
                print(f"  today's line: {it.get('today_line')}  (the effect: {it.get('effect')})")
                print(f"  new line ({row[2]}): {row[1]}")
            else:
                c1 = CA1.new_sentences(cost1_view(it), kind)
                print(f"  COST-1: {' '.join(c1)}")
                print(f"  COST-2: {' '.join(row[1])}")
            for r, ln in sorted(it["lines"].items()):
                from tools.cost1 import marks as MK
                print(f"   {r}: {MK.numbered(ln['root'], ln['ucis'], 16)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""COST-5 C (and B's quiet-mistake counts): what the core says over the M5 and I5 sets, from `run.py`'s items. No engine, no sentence printed.

    python tools/cost5/coverage.py A|B      # his games and the Lichess sample, always apart; the items' set beside it (.set.txt)

"Points" are the expected points his move lost (`win_prob` before minus after, his side), POINTS-0's measure.
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402


def kind(r: dict) -> str:
    if "error" in r:
        return "error"
    if r.get("sentence"):
        return "said"
    return r["silent"] + (f" ({r['quiet']})" if r.get("quiet") else "")


def main() -> int:
    half = sys.argv[1]
    xs = list(C.rows(C.DATA / f"items{half}.jsonl"))
    print(f"COST-5 coverage, half {half}, {C.now()}: {len(xs)} moves (every game id and ply in cov{half}.set.txt)")
    for src in ("his", "lichess"):
        for st in ("M5", "I5"):
            sub = [x for x in xs if x["source"] == src and x["set"] == st]
            if not sub:
                continue
            tot = sum(x["points"] for x in sub)
            by = defaultdict(list)
            for x in sub:
                by[kind(x["r"])].append(x["points"])
            print(f"  {src} {st}: {len(sub)} moves in {len({x['key'] for x in sub})} games, {tot:.1f} points lost")
            for k, v in sorted(by.items(), key=lambda e: (e[0] != "said", -len(e[1]))):
                lo, hi = C.wilson(len(v), len(sub))
                print(f"    {len(v):5} ({len(v) / len(sub):6.1%} [{lo:.1%}, {hi:.1%}]) {sum(v):7.1f} points ({sum(v) / tot:6.1%})  {k}")
    (C.SCRATCH / f"cov{half}.set.txt").write_text("# platform game id, ply, set, source\n" + "\n".join(
        f"{x['key']} ply {x['ply']} {x['set']} {x['source']}" for x in xs) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

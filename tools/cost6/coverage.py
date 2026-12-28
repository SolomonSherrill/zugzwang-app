"""COST-6 D (Z5): what M5 says before (COST-5's rules as merged) and after, on half B: his games and the fixed Lichess sample apart, with points. No engine.

    python tools/cost6/coverage.py [A|B]       # COST-5's items beside judge.py's (his.B, fixed.B)

"Points" are the expected points the moves lost (win probability before minus after). "Under or no card": every middlegame mistake M5 may speak on.
"""
from __future__ import annotations

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5.coverage import kind  # noqa: E402
from tools.cost6 import common as C  # noqa: E402


def main() -> int:
    half = sys.argv[1] if len(sys.argv) > 1 else "B"
    old = {(x["source"], x["key"], x["ply"]): x for x in C.rows(C.C5.DATA / f"items{half}.jsonl") if x["set"] == "M5"}
    print(f"COST-6 coverage, half {half}, {C.now()}")
    for which, src in (("his", "his"), ("fixed", "lichess")):
        new = {(x["source"], x["key"], x["ply"]): x for x in C.rows(C.DATA / f"{which}.{half}.items.jsonl")}
        assert set(new) == {k for k in old if k[0] == src}
        tot = sum(x["points"] for x in new.values())
        n = len(new)
        print(f"  {src}: {n} moves in {len({k[1] for k in new})} games, {tot:.1f} points lost")
        for lab, xs in (("before", {k: old[k] for k in new}), ("after", new)):
            s = [x for x in xs.values() if x["r"].get("sentence")]
            q = [x for x in xs.values() if x["r"].get("quiet") == "material by no named tactic"]
            lo, hi = C.wilson(len(s), n)
            p = sum(x["points"] for x in s)
            print(f"    {lab:6} said {len(s)} ({len(s) / n:.1%} [{lo:.1%}, {hi:.1%}]), {p:.1f} points ({p / tot:.1%}); material by no named tactic {len(q)} ({sum(x['points'] for x in q):.1f} points)")
        s0, s1 = {k for k in new if old[k]["r"].get("sentence")}, {k for k in new if new[k]["r"].get("sentence")}
        print(f"    new {len(s1 - s0)} ({dict(Counter(new[k]['r']['named'] for k in s1 - s0))}), gone {len(s0 - s1)} "
              f"({dict(Counter(kind(new[k]['r']) for k in s0 - s1))}), the words changed {sum(old[k]['r']['sentence'] != new[k]['r']['sentence'] for k in s0 & s1)}")
        for k in sorted(s1 - s0):
            print(f"      + {k[1]} ply {k[2]}: {new[k]['r']['sentence']}")
        for k in sorted(s0 - s1):
            print(f"      - {k[1]} ply {k[2]}: {old[k]['r']['sentence']} ({kind(new[k]['r'])})")
        for k in sorted(k for k in s0 & s1 if old[k]["r"]["sentence"] != new[k]["r"]["sentence"]):
            print(f"      ~ {k[1]} ply {k[2]}: {old[k]['r']['sentence']} -> {new[k]['r']['sentence']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

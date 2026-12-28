"""COST-6 E: what a change of the rules does to sentences already judged, with no engine: every said sentence whose draft is now another.

    python tools/cost6/compare.py his.A fixed.A his.B fixed.B oct      # judge.py's files; the control's and the rounds' marks beside each
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import common as C  # noqa: E402
from zugzwang.core.cost import allowed as A  # noqa: E402


def main() -> int:
    for w in sys.argv[1:]:
        n = moved = gone = 0
        for x in C.rows(C.DATA / f"{w}.items.jsonl"):
            o = x["r"].get("sentence")
            if not o:
                continue
            n += 1
            d = A.draft({k: v for k, v in x.items() if k != "r"})
            s = d.get("sentence")
            if s == o:
                continue
            late = s and x["r"]["change"]["kind"] in [c["kind"] for c in d["near"][1:]]     # (or the judge's test of the cause chose the later change)
            moved, gone = moved + bool(s), gone + (not s)
            print(f"  {w} {x['key']} ply {x['ply']}: {o} -> {s or '(' + d['silent'] + ')'}{' [the old change is a later one]' if late else ''}")
        print(f"{w}: {n} said, {moved} reworded, {gone} silent now")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

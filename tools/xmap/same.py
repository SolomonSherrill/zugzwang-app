"""EXPLAIN-MAP: does the code checked out here still say what the baseline's pass said? No engine.

    python tools/xmap/say.py --limit 300 --workers 5 && python tools/xmap/same.py     # -> review/scratch/xmap/c_same.out; exit 1 on a difference

Compares .work/xmap/said.limit.jsonl (say.py --limit: every k-th game of his, the first Lichess games) with said.jsonl, field by field,
before why-now's searches; the cost text and the plan line too.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

FIELDS = ("label", "loss", "card", "card_text", "grey", "effects", "compared", "rule", "adjacent", "why_now", "cost", "plan")


def main() -> int:
    new = {(r["corpus"], r["key"], r["ply"]): r for r in C.rows(C.SAID.with_suffix(".limit.jsonl"))}
    n, d = 0, Counter()
    for r in C.rows(C.SAID):
        s = new.get((r["corpus"], r["key"], r["ply"]))
        if s is not None:
            n += 1
            d.update(f for f in FIELDS if r[f] != s[f])
    head = subprocess.run(["git", "-C", str(C.ROOT), "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True).stdout.strip()
    s = f"== EXPLAIN-MAP: the code at {head} against the baseline's pass ({time.strftime('%Y-%m-%d %H:%M')}): {n} of {len(new)} moves compared, fields that differ: {dict(d) or 'none'}"
    print(s)
    (C.SCRATCH / "c_same.out").write_text(s + "\n")
    return 1 if d or n != len(new) else 0


if __name__ == "__main__":
    raise SystemExit(main())

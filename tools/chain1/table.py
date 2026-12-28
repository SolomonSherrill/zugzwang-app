"""CHAIN-1 B: the silent near ones of half A by what kept them silent, with counts and points. No engine.

    python tools/chain1/table.py [--half A]        # review/scratch/chain1/b_silent.A.out
"""
from __future__ import annotations

import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.chain1 import common as K  # noqa: E402


def silent(which: str = "his", half: str | None = None) -> list[dict]:
    return [r for i in (0, 1) if (K.DATA / f"silent.{which}.{i}.jsonl").exists() for r in K.rows(f"silent.{which}.{i}") if half in (None, "both") or r["half"] == half]


def main() -> int:
    half = sys.argv[sys.argv.index("--half") + 1] if "--half" in sys.argv else "A"
    R = silent("his", half)
    out = [f"CHAIN-1 B, {time.strftime('%F %T')}: his silent mistakes and blunders, half {half}: {len(R)}, {sum(r['loss'] or 0 for r in R):.1f} points"]
    for col in K.COLUMNS:
        for lab in ("blunder", "mistake"):
            q = [r for r in R if r["column"] == col and r["label"] == lab]
            out.append(f"{lab:8s} {col:14s} {len(q):5d}  {sum(r['loss'] or 0 for r in q):6.1f} points")
    for col in K.COLUMNS[:4]:
        q = [r for r in R if r["column"] == col]
        out.append(f"\n== {col}: {len(q)}")
        for name, key in (("today's card", lambda r: r["silencer"]), ("the allowed text", lambda r: r["cost_silent"] if r["sets"] else "not asked for in this phase")):
            c, p = Counter(), Counter()
            for r in q:
                k = str(key(r))[:110]
                c[k] += 1
                p[k] += r["loss"] or 0
            out.append(f"  {name}:")
            out += [f"    {n:4d}  {p[k]:5.1f}  {k}" for k, n in c.most_common(18)]
    text = "\n".join(out)
    K.SCRATCH.mkdir(parents=True, exist_ok=True)
    (K.SCRATCH / f"b_silent.{half}.out").write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

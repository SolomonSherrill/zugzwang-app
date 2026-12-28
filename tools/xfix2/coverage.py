"""EXPLAIN-FIX-2 G: coverage by label and by family before EXPLAIN-FIX, after it and now; what the checks left still silence. No engine.

    python tools/xfix2/coverage.py THEN[,THEN] NOW[,NOW]      # review/scratch/xfix2/coverage.out
"""
from __future__ import annotations

import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402

LABELS = ("blunder", "mistake", "miss", "inaccuracy")


def main() -> int:
    A = {(r["corpus"], r["key"], r["ply"]): r for r in X.rows(*sys.argv[1].split(","))}
    B = X.rows(*sys.argv[2].split(","))
    out = []
    for corpus, whose, half in (("his", "his", "B"), ("his", "his", None), ("lichess", None, None)):
        R = [r for r in B if r["corpus"] == corpus and (whose is None or r["whose"] == whose) and (half is None or r["half"] == half)]
        out.append(f"{corpus}{' half ' + half if half else ''}: {len(R)} moves\nlabel | moves | points | silent points before EXPLAIN-FIX | after it | now | silent share now")
        for lab in LABELS:
            L = [r for r in R if r["label"] == lab]
            p = [sum(r["loss"] or 0 for r in L if s(r)) for s in (lambda r: True, lambda r: not r["old_families"],
                 lambda r: not A[(r["corpus"], r["key"], r["ply"])]["families"], lambda r: not r["families"])]
            out.append(f"{lab} | {len(L)} | {p[0]:.1f} | {p[1]:.1f} | {p[2]:.1f} | {p[3]:.1f} | {p[3] / p[0]:.1%}" if p[0] else f"{lab} | 0")
        n = defaultdict(Counter)
        for r in R:
            for i, fam in enumerate((r["old_families"], A[(r["corpus"], r["key"], r["ply"])]["families"], r["families"])):
                for f in set(fam):
                    n[(r["form"] and f"loss: {r['form']}") if i == 2 and f == "loss" else f][i] += 1
        out.append("family | before EXPLAIN-FIX | after it | now")
        out += [f"{f} | {c[0]} | {c[1]} | {c[2]}" for f, c in sorted(n.items(), key=lambda x: str(x[0]))]
        wide = [r for r in R if r["label"] in X.ERRORS and X.plain_loss(r["fen"], r["played"], r["after"], traded=True)]
        out.append(f"the same with a trade counted once it is over: {len(wide)}, with no card before: {sum(not r['old_families'] for r in wide)}, after EXPLAIN-FIX: "
                   f"{sum(not A[(r['corpus'], r['key'], r['ply'])]['card'] for r in wide)}, now: {sum(not r['card'] for r in wide)}")
        plain = [r for r in R if r["plain"] and r["label"] in X.ERRORS]
        out.append(f"plain losses on an error: {len(plain)}, with no card before: {sum(not r['old_families'] for r in plain)}, after EXPLAIN-FIX: "
                   f"{sum(not A[(r['corpus'], r['key'], r['ply'])]['card'] for r in plain)}, now: {sum(not r['card'] for r in plain)}")
        s, pts = Counter(), Counter()
        for r in R:
            if not r["families"] and r["old_families"]:
                s[r["silencer"]] += 1
                pts[r["silencer"]] += r["loss"] or 0
        out.append("still silent, had a sentence before EXPLAIN-FIX, by check | moves | points")
        out += [f"{k} | {v} | {pts[k]:.1f}" for k, v in s.most_common()] + [""]
    p = X.ROOT / "review" / "scratch" / "xfix2" / "coverage.out"
    p.write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

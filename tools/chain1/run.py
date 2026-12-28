"""CHAIN-1 C, D: the rules on the silent moves (EXPLANATIONS.md "CHAIN-1").

    python tools/chain1/run.py drafts his|li A|B                     # what could be said, before any search
    python tools/chain1/run.py judge his|li A|B NAME --shard K/2     # said.NAME.K.jsonl; the app's engine, one process a shard, two at most
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.chain1 import common as K  # noqa: E402
from tools.chain1.table import silent  # noqa: E402


def main() -> int:
    from zugzwang.core.chain import item as IT
    from zugzwang.core.chain import prove as PR
    a = sys.argv[1:]
    R = silent(a[1], a[2])
    if a[0] == "drafts":
        c, by = Counter(), Counter()
        for r in R:
            ds = IT.drafts(r)
            by[r["column"], "draft" if ds else "none"] += 1
            if ds:
                c[ds[0]["span"], ds[0]["role"], ds[0]["kind"]] += 1
        print(len(R), dict(by))
        print("\n".join(f"{n:4d} {k}" for k, n in c.most_common()))
        return 0
    k, n = map(int, a[a.index("--shard") + 1].split("/"))
    eng, c, t0 = K.Engine(f"chain.{a[3]}.{k}"), Counter(), time.time()
    many = lambda b, q: eng.multi(b, q, PR.DEPTH)  # noqa: E731
    with open(K.DATA / f"said.{a[3]}.{k}.jsonl", "w") as f:
        for i, r in enumerate(R):
            if i % n != k:
                continue
            n0, s0 = eng.n, eng.seconds
            out = IT.judge(r, many, eng.test)
            c["said" if "sentence" in out else "silent"] += 1
            f.write(json.dumps({**{q: r[q] for q in ("corpus", "key", "ply", "half", "label", "phase", "loss", "column", "fen", "uci", "best", "pv", "after", "sb", "sa", "prev", "reply", "next")},
                                "out": out, "searches": eng.n - n0, "seconds": round(eng.seconds - s0, 3)}) + "\n")
    eng.close()
    print(f"judge {a[1:4]} {k}/{n}, {time.strftime('%F %T')}: {dict(c)}; {eng.n} searches, {eng.seconds:.0f} s of engine, {time.time() - t0:.0f} s in all")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

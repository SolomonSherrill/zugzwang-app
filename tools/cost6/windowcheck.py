"""COST-6 Z2: what the window (tools/cost6/window.py) changes against the whole-game analysis: the same mistakes of the October games analysed both ways.

    python tools/cost6/windowcheck.py N       # N mistakes by sha1("cost6-windowcheck:" + id + ply), M5's; two engines
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import analyse as AL  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6 import judge as J  # noqa: E402
from tools.cost6 import window as WI  # noqa: E402


def main() -> int:
    n = int(sys.argv[1])
    whole = {x["id"]: x["moves"] for x in C.rows(C.DATA / "oct.population.jsonl")}
    items = {(m["key"], m["ply"]): m for ms in whole.values() for m in ms if m["in"] and m["set"] == "M5"}
    said = {(x["key"], x["ply"]): x["r"].get("sentence") for x in C.rows(C.DATA / "oct.items.jsonl")}
    ks = sorted((k for k in items if k in said), key=lambda k: C.sha(f"cost6-windowcheck:{k[0]}:{k[1]}"))
    ks = [k for k in ks if said[k]][: n // 2] + [k for k in ks if not said[k]][: n - n // 2]
    by = {g["id"]: g for g in C.rows(C.FRESH) if g["id"] in {k[0] for k in ks}}
    t0 = time.time()
    ex = ProcessPoolExecutor(C.WORKERS, initializer=AL._init)
    got = list(ex.map(WI.one, [(by[a], p) for a, p in ks], chunksize=2))
    for p in list(ex._processes.values()):                   # two engines at a time: the first pool ends before the second starts
        p.terminate()
    pop = [m for r in got for m in r.get("moves", []) if m["in"] and m["set"] == "M5"]
    ex2 = ProcessPoolExecutor(C.WORKERS, initializer=J.init)
    now = {}
    with open(C.CACHE, "a") as cf:
        for x, new in ex2.map(J.one, pop, chunksize=4):
            now[(x["key"], x["ply"])] = x
            cf.writelines(json.dumps(s) + "\n" for s in new)
    c: Counter = Counter()
    out = []
    for k, r in zip(ks, got):
        a, b = said[k], (now.get(k) or {}).get("r", {}).get("sentence")
        g = "said whole" if a else "silent whole"
        c[f"{g}: the label the same" if r.get("label") == items[k]["label"] else f"{g}: the label differs"] += 1
        c[f"{g}: " + ("the same sentence" if a and a == b else "silent both ways" if a == b else "silent in the window" if a and not b else "said in the window" if b and not a else "another sentence")] += 1
        if a != b:
            out.append(f"    {k[0]} ply {k[1]}: {a} -> {b}")
    print(f"COST-6 windowcheck: {len(ks)} mistakes of the October games analysed whole, analysed again in their window; {time.time() - t0:.0f} s, {C.now()}, load {C.load_avg()}")
    for k in sorted(c):
        print(f"  {c[k]:4} {k}")
    print("\n".join(out))
    (C.SCRATCH / "windowcheck.set.txt").write_text(f"# COST-6 windowcheck, {C.now()}: measured, shown to nobody (platform game id, ply)\n" + "\n".join(f"{a}  ply={p}" for a, p in ks) + "\n")
    from tools.why0.common import finish
    finish(ex2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

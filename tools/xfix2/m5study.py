"""EXPLAIN-FIX-2 D: M5's sentences as a study for tools/xfix2/marks.py, and the list of those that changed since EXPLAIN-FIX. No engine.

    python tools/xfix2/m5study.py OUT OLD_STUDIES NEW_STUDIES THEN.json NOW.json[,NOW.json]
      # OUT: the study's name (M5 on the moves whose card EXPLAIN-FIX left silent); review/scratch/xfix2/m5_changed.out: every change
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402


def main() -> int:
    out, old, new, then, now = sys.argv[1:6]
    was = {f"{r['key']} {r['ply']}": r for r in X.rows(*old.split(",")) if r["corpus"] == "his"}
    cur = {f"{r['key']} {r['ply']}": r for r in X.rows(*new.split(",")) if r["corpus"] == "his"}
    a = json.loads(Path(then).read_text())
    b: dict = {}
    for p in now.split(","):
        b.update(json.loads(Path(p).read_text()))
    rows = [{**cur[k], "families": ["M5"], "texts": [t], "reword": True, "form": None} for k, t in sorted(b.items())
            if t and k in cur and k in was and not was[k]["card"]]
    (X.DATA / f"{out}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    shutil.copy(X.DATA / f"{new.split(',')[0]}.meta.json", X.DATA / f"{out}.meta.json")

    def state(d, k):
        return "not in the set" if k not in d else "said" if d[k] else "no sentence"
    n, lines = Counter(), []
    for k in sorted(set(a) | set(b)):
        s = (state(a, k), state(b, k), "same" if a.get(k) == b.get(k) else "changed")
        n[s] += 1
        if a.get(k) != b.get(k):
            lines.append(f"{k} | {s[0]} -> {s[1]} | {a.get(k) or '-'} | {b.get(k) or '-'} | card then: {was[k]['card'] if k in was else '?'} | card now: {cur[k]['card'] if k in cur else '?'}")
    head = ["EXPLAIN-FIX-2 D: COST-5's set M5 over all his games, EXPLAIN-FIX's tree against this run's (tools/xfix2/m5.py, m5study.py)"]
    head += [f"  {x} -> {y}, {z}: {v}" for (x, y, z), v in n.most_common()]
    priced = sum(1 for t in b.values() if t and " wins it for " in t or t and ", winning your " in t and " for " in t)
    head += [f"  said now: {sum(1 for t in b.values() if t)}, {priced} of them with a price; on moves whose card EXPLAIN-FIX left silent: {len(rows)}"]
    p = X.ROOT / "review" / "scratch" / "xfix2" / "m5_changed.out"
    p.write_text("\n".join(head + lines) + "\n")
    print("\n".join(head))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

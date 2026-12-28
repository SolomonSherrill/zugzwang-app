"""COST-6 F: the app's code gives the cells' judged texts again: every item of cells.near.jsonl read anew from the stored reads. No engine.

    python tools/cost6/cellsame.py            # a read not stored is counted, never made
"""
from __future__ import annotations

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ["COST6_NEAR"] = "1"

from tools.cost6 import cells as F  # noqa: E402
from tools.cost6 import common as C  # noqa: E402


def main() -> int:
    from tools.cost5 import engine as E
    from zugzwang.core import line_check as LC
    from zugzwang.core.cost import cards as CA
    from zugzwang.core.cost import events1 as EV1
    from zugzwang.core.cost import item as IT
    if not CA.NEAR:
        raise SystemExit("cards.NEAR is off in this tree")
    reads = {r["k"]: r["v"] for r in C.rows(F.READS)}
    E._CACHE.update({r["k"]: r["v"] for r in C.rows(C.CACHE)})       # E has no engine here: a search not stored is a LookupError
    fresh = {(x["key"], x["ply"]): x["it"] for x in C.rows(F.ITEMS)}

    def read(depth):
        return lambda b: tuple(reads[f"{b.fen()}|{depth}"])
    n: Counter = Counter()
    for x in C.rows(F.SAID):
        was = x.get("said") or {}
        try:
            s = IT.say(IT.fill(fresh[(x["key"], x["ply"])], read(EV1.END_DEPTH), read(LC.STABLE_DEPTH), E.search))
        except LookupError:
            n["a read not stored"] += 1
            continue
        same = all(s.get(k) == was.get(k) for k in ("sentence", "line"))
        n["same" if same else "different"] += 1
        n["with a text"] += bool(s.get("sentence") or s.get("line"))
        if not same:
            print("  ", x["key"], x["ply"], [(was.get(k), s.get(k)) for k in ("sentence", "line") if s.get(k) != was.get(k)])
    print(f"cellsame: {dict(n)}, {C.now()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

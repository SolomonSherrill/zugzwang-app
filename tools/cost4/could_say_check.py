"""COST-4 E: `item.could_say` never silences a good move COST-4 says with its real reads (no engine, 2 workers).

    python tools/cost4/could_say_check.py > review/scratch/cost4/e_could_say.out

Every good move of his in the copy with a second stored line (.work/cost4/items4.jsonl, its depth-18 reads as COST-2 made them): the G
sentence with its reads, and `could_say` on the same item with its reads cleared, as the app has it before the cost engine. A move said
with reads but not "could say" would be a sentence the pre-check loses; prints each (platform game id, ply) and the counts.
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from tools.cost4 import common as C  # noqa: E402


def one(line: str):
    from zugzwang.core.cost import item as IT
    from zugzwang.core.cost import reason as RS
    it = json.loads(line)
    if "G" not in (it.get("kinds") or []) or not it.get("second"):
        return None
    said = bool(RS.sentences(it, "G"))
    bare = dict(it, sets=["G"])
    bare["lines"] = {r: dict(lj, sc=None, sc_how=None, stable=None) for r, lj in it["lines"].items() if r == "own"}
    return it["key"], it["ply"], said, IT.could_say(bare)


def main() -> int:
    t0, load0 = time.time(), C.load_avg()
    lines = open(C.ITEMS4).read().splitlines()
    n = said = could = lost = 0
    bad = []
    with ProcessPoolExecutor(C.WORKERS) as ex:
        for r in ex.map(one, lines, chunksize=200):
            if r is None:
                continue
            n += 1
            said += r[2]
            could += r[3]
            if r[2] and not r[3]:
                lost += 1
                bad.append(r)
    print(f"# COST-4 could_say_check.py ({time.strftime('%Y-%m-%d')}): good moves with a second line {n}; said with their reads "
          f"{said}; read by the app (could say) {could}; said but not read (lost) {lost}; {time.time() - t0:.0f} s, {C.WORKERS} "
          f"workers, no engine; load {load0} -> {C.load_avg()}")
    for k, p, _s, _c in bad:
        print(f"LOST {k} ply {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

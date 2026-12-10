"""SHIP-1 B (BRILLIANT.md "SHIP-1", R3): the brilliants version 15 adds on the copy, against BRIL-4B's count (27), item by item. No engine.

    python tools/ship1/v15_compare.py <relabel changed.tsv.gz> <backfill set.txt> <BRIL-4B's count.12.set.txt> [--out ...]

The relabel 14 -> 15's changed rows (cls_v3_relabel.py) and the catch-up's labels (tools/backfill_brilliant.py's set), keyed by platform
game id and ply, against BRIL-4B's keyed set of both rules' additions.
"""
from __future__ import annotations

import argparse
import gzip
import re
from collections import Counter
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("changed")
    ap.add_argument("backfill")
    ap.add_argument("bril4b")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "review" / "scratch" / "ship1" / "b_compare.out"))
    a = ap.parse_args()
    rel, other = set(), Counter()
    with gzip.open(a.changed, "rt") as f:
        next(f)
        for line in f:
            g, p, before, after, *_ = line.rstrip("\n").split("\t")
            if after == "brilliant" and before != "brilliant":
                rel.add((g, int(p)))
            else:
                other[(before, after)] += 1
    back = set()
    for line in Path(a.backfill).read_text().splitlines():
        m = re.match(r"\w+ (\S+) ply (\d+)\t.*->\s*brilliant", line)
        if m:
            back.add((m.group(1), int(m.group(2))))
    want = {(g, int(p)) for g, p in (x.split() for x in Path(a.bril4b).read_text().split("\n") if x.strip())}
    got = rel | back
    with open(a.out, "w") as f:
        print(f"== SHIP-1 B, R3: version 15's additions on the copy against BRIL-4B's count ({Path(a.bril4b).name}, {len(want)})", file=f)
        print(f"   the relabel 14 -> 15: {len(rel)} to brilliant; other changes {dict(other) or 0}", file=f)
        print(f"   the catch-up at 15.1: {len(back)} to brilliant", file=f)
        print(f"   in all {len(got)}; in BRIL-4B's set and added: {len(got & want)}; BRIL-4B's not added: {len(want - got)}; "
              f"added, not in BRIL-4B's: {len(got - want)}", file=f)
        for g, p in sorted(want - got):
            print(f"   not added: {g} ply {p}", file=f)
        for g, p in sorted(got - want):
            print(f"   added, not BRIL-4B's: {g} ply {p}", file=f)
        for g, p in sorted(got):
            print(f"   {g} ply {p} ({'relabel' if (g, p) in rel else 'catch-up'})", file=f)
    print(open(a.out).read())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""POS-1 B2: L1 precision from the marker's marks (POSITIONAL.md "Pass rules", L1). No engine.

    python tools/pos1/l1_report.py <l1_items.tsv> <marks.tsv> [--qc]

Precision per feature = correct / items ("unclear" counts as not correct), Wilson 95 %; the bar 0.90 (point estimate) on at
least 30 items (50 for the fuzzy three). With --qc: the markers' check against planted errors (caught = marked wrong).
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.pos1.assoc import wilson  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402


def main() -> int:
    items_p, marks_p = sys.argv[1], sys.argv[2]
    qc = "--qc" in sys.argv
    items = {}
    with open(items_p) as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            r = dict(zip(head, line.rstrip("\n").split("\t")))
            items[r["item"]] = r
    marks = {}
    with open(marks_p) as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].strip().isdigit():
                marks[p[0].strip()] = (p[1].strip().lower(), p[2].strip().lower() if len(p) > 2 else "",
                                       p[3].strip() if len(p) > 3 else "")
    missing = [i for i in items if i not in marks]
    print(f"{len(items)} items, {len(marks)} marks, unmarked {len(missing)}")
    if qc:
        caught = sum(1 for i, r in items.items() if r["planted"] == "1" and marks.get(i, ("",))[0] == "wrong")
        planted = sum(1 for r in items.values() if r["planted"] == "1")
        false_alarm = sum(1 for i, r in items.items() if r["planted"] == "0" and marks.get(i, ("",))[0] != "correct")
        clean = len(items) - planted
        lo, hi = wilson(caught, planted)
        print(f"planted errors caught (marked wrong): {caught}/{planted} = {caught / planted:.3f} [{lo:.3f}, {hi:.3f}]")
        print(f"true claims not marked correct: {false_alarm}/{clean}")
        for i, r in sorted(items.items(), key=lambda kv: int(kv[0])):
            m = marks.get(i, ("?", "", ""))
            ok = (m[0] == "wrong") == (r["planted"] == "1")
            if not ok:
                print(f"  item {i} {r['feature']} planted={r['planted']} marked {m[0]}: {m[2]}")
        return 0
    by = defaultdict(lambda: [0, 0, 0, 0])
    for i, r in items.items():
        m = marks.get(i, ("missing", "", ""))
        b = by[r["feature"]]
        b[0] += 1
        b[1] += m[0] == "correct"
        b[2] += m[0] == "wrong"
        b[3] += m[1] == "yes"
    print(f"{'feature':22s} items correct wrong  precision [Wilson 95%]   missed-something   L1")
    for f in Fe.FEATURES:
        n, c, w, ms = by[f]
        need = 50 if f in Fe.FUZZY else 30
        lo, hi = wilson(c, n)
        ok = n >= need and c / max(1, n) >= 0.90
        print(f"{f:22s} {n:5d} {c:7d} {w:5d}  {c / max(1, n):.3f} [{lo:.3f}, {hi:.3f}]   {ms:3d}             "
              f"{'PASS' if ok else 'FAIL'}")
    for i, r in sorted(items.items(), key=lambda kv: int(kv[0])):
        m = marks.get(i, ("missing", "", ""))
        if m[0] != "correct" or m[1] == "yes":
            print(f"  item {i} {r['feature']} {r['key']} ply {r['ply']} {r['side']}: {m[0]}, missed {m[1]}: {m[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

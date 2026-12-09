"""LEVEL-1 D5 (FIXPLAN LV1-GUARD): COST-3's drawn texts (round 1's 40, `d_items.json`, and round 2's fresh 40 with #23,
`d2_items.json`) made again by the app's code (`cost/item.say`, the cap and the trigger on), one line per text keyed by platform
game id + ply + set. Run once before the guard fix and once after; --diff names every text that changed. No engine, no read.

    python tools/level1/guard_replay.py <out.txt>
    python tools/level1/guard_replay.py --diff <before.txt> <after.txt>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    if sys.argv[1] == "--diff":
        a = dict(l.split("\t", 1) for l in Path(sys.argv[2]).read_text().splitlines() if "\t" in l)
        b = dict(l.split("\t", 1) for l in Path(sys.argv[3]).read_text().splitlines() if "\t" in l)
        ch = [k for k in a if a[k] != b.get(k)]
        print(f"texts: {len(a)}; changed by the fix: {len(ch)}")
        for k in ch:
            print(f"{k}\n  before: {a[k]}\n  after:  {b.get(k)}")
        return 0
    from tools.cost2 import common as C
    from tools.cost3.changed import build, texts
    want = {}
    for rnd, f in (("round 1", "d_items.json"), ("round 2", "d2_items.json")):
        for i, x in enumerate(json.load(open(C.MAIN / ".work" / "cost3" / f)), 1):
            want[(x["game"], x["ply"])] = (rnd, i, x["set"])
    out = []
    with open(C.DATA / "items2.jsonl") as fh:
        for ln in fh:
            o = json.loads(ln)
            k = (str(o["key"]), o["ply"])
            if k not in want:
                continue
            rnd, i, name = want[k]
            s = "L" if name == "L" else "M"
            t = texts(build(o, [s]), True)["sentence" if s == "M" else "line"]
            out.append(f"{rnd} #{i} {k[0]} ply {k[1]} {name}\t{t}")
    out.sort(key=lambda l: (l.split()[1], int(l.split()[2][1:])))
    Path(sys.argv[1]).write_text("\n".join(out) + "\n")
    print(f"{len(out)} texts written to {sys.argv[1]} (of {len(want)} drawn)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

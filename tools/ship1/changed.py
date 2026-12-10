"""SHIP-1 C (EXPLANATIONS.md "SHIP-1", Z1): the WHY-NOW sentences `rules.HITS_WON` changes. No engine.

    python tools/ship1/changed.py [--out review/scratch/ship1/c_changed.out]

Every item of WHY-NOW-2's test run (`.work/whynow2/items.jsonl`) where their move made his work, replayed with the core as the app
says it (the stored mate given, C's and D's fixes on), once with HITS_WON off (WHY-NOW-2's sentences) and once on; each sentence that
differs, by platform game id and ply, before and after. The set: `<out>.set.txt`.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.whynow2 import common as C  # noqa: E402
from tools.whynow2.corpus import stored_mate_of, stored_rows  # noqa: E402
from tools.whynow2.replay import replay  # noqa: E402
from zugzwang.core.why_now import rules  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=str(C.DATA / "items.jsonl"))
    ap.add_argument("--out", default=str(C.ROOT / "review" / "scratch" / "ship1" / "c_changed.out"))
    ap.add_argument("--equal", action="store_true", help="rules.HITS_EQUAL on in the 'on' pass (the decided-against variant)")
    ap.add_argument("--undo", action="store_true", help="the shipped rules (HITS_WON on) with HITS_EQUAL off vs on: what its undo changes")
    a = ap.parse_args()
    rules.HITS_EQUAL = a.equal
    items = [json.loads(x) for x in open(a.items)]
    made = [it for it in items if replay(it) is not None]
    rows = stored_rows(C.COPY, {(it["key"], it["ply"]) for it in made})
    said = {}
    for on in (False, True):
        if a.undo:
            rules.HITS_WON, rules.HITS_EQUAL = True, on
        else:
            rules.HITS_WON = on
        for it in made:
            r = replay({**it, "stored_mate": stored_mate_of(it, rows)})
            said[(it["key"], it["ply"], it["kind"], on)] = r.get("sentence") or ("(silent: " + r.get("silent", "?") + ")")
    rules.HITS_WON, rules.HITS_EQUAL = True, False
    changed = []
    n = Counter()
    for it in made:
        k = (it["key"], it["ply"], it["kind"])
        b, c = said[k + (False,)], said[k + (True,)]
        n[it["kind"] + (" said before" if not b.startswith("(silent") else " silent before")] += 1
        if b != c:
            changed.append((k, b, c))
    with open(a.out, "w") as f:
        what = ("the shipped rules (HITS_WON on) with HITS_EQUAL off vs on (its undo)" if a.undo else
                f"rules.HITS_WON off (WHY-NOW-2) vs on (HITS_EQUAL {'on' if a.equal else 'off'})")
        print(f"== SHIP-1 C, Z1: {what}, on {len(made)} items of {Path(a.items).name} where their move "
              f"made his work (the copy {C.COPY.name}; no engine)", file=f)
        print(f"   items: {dict(sorted(n.items()))}", file=f)
        print(f"   sentences changed: {len(changed)} (G {sum(1 for k, *_ in changed if k[2] == 'G')}, "
              f"C {sum(1 for k, *_ in changed if k[2] == 'C')})", file=f)
        for k, b, c in changed:
            print(f"-- {k[2]} {k[0]} ply {k[1]}\n   before: {b}\n   after:  {c}", file=f)
    with open(Path(a.out).with_suffix(".set.txt"), "w") as f:
        for k, *_ in changed:
            print(f"{k[0]}\t{k[1]}\t{k[2]}", file=f)
    print(open(a.out).read()[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

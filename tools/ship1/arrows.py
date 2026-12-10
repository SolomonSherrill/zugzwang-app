"""SHIP-1 C (EXPLANATIONS.md "SHIP-1", Z2, his #6): the cards whose grey "their last move" arrow `rules.GREY_ONLY_NEW` leaves out. No engine.

    python tools/ship1/arrows.py [--out review/scratch/ship1/c_arrows.out]

Every sentence said today (WHY-NOW-2's items, the core as the app says it: Z1's rule, C's and D's fixes on), its marks with
GREY_ONLY_NEW on: the arrow left out where their move ended on his capture square or a square already marked, counted by reason and
listed by platform game id and ply.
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(C.ROOT / "review" / "scratch" / "ship1" / "c_arrows.out"))
    a = ap.parse_args()
    items = [json.loads(x) for x in open(C.DATA / "items.jsonl")]
    made = [it for it in items if replay(it) is not None]
    rows = stored_rows(C.COPY, {(it["key"], it["ply"]) for it in made})
    said, dropped, why = 0, [], Counter()
    for it in made:
        r = replay({**it, "stored_mate": stored_mate_of(it, rows)})
        if not r.get("sentence"):
            continue
        said += 1
        mk = r["marks"]
        if mk["their"] is None:
            to = it["prev_uci"][2:4]
            reason = ("his capture square" if it["uci"][2:4] == to else "a red square" if to in mk["red"] else
                      "the yellow square" if to == mk["yellow"] else "a check arrow's end")
            why[(it["kind"], reason)] += 1
            dropped.append((it["kind"], it["key"], it["ply"], reason, r["sentence"]))
    with open(a.out, "w") as f:
        print(f"== SHIP-1 C, Z2: the grey arrow left out (rules.GREY_ONLY_NEW on), of {said} sentences said today "
              f"({Path(C.DATA / 'items.jsonl').name}, the copy {C.COPY.name}; no engine)", file=f)
        print(f"   arrows left out: {len(dropped)} (G {sum(1 for d in dropped if d[0] == 'G')}, C {sum(1 for d in dropped if d[0] == 'C')}); "
              f"by reason: {dict(sorted(why.items()))}", file=f)
        for d in dropped:
            print(f"-- {d[0]} {d[1]} ply {d[2]} ({d[3]}): {d[4]}", file=f)
    print(open(a.out).read()[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

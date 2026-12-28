"""SHIP-2 B, E: tests/fixtures/xfix2_cases.json brought to this run's words: each case's sentence as the code says it now (printed beside the old one, to be read),
a case that is silent now dropped, and three seeded cases of each counting sentence from a study's rows. No engine, no ids in the fixture.

    python tools/ship2/fixture.py STUDY [--write]
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tests import test_xfix2 as X2  # noqa: E402
from tools.ship2 import common as S2  # noqa: E402
from tools.ship2.marks import hit  # noqa: E402

FILE = S2.ROOT / "tests" / "fixtures" / "xfix2_cases.json" if hasattr(S2, "ROOT") else X2.Path(X2.__file__).parent / "fixtures" / "xfix2_cases.json"


def main() -> int:
    out, had = [], set()
    for i, c in enumerate(json.loads(FILE.read_text())):
        card = X2._card(c)
        now = card["sentence"] if card else None
        if now != c["now"]:
            print(f"{i} {c['kind']}\n   was {c['now']}\n   now {now}")
        if card:
            out.append({**c, "now": now, "source": card["source"]})
            had.add((c["fen"], c["played"]))
    R = [r for r in S2.rows(sys.argv[1]) if r["card"] and r["source"] == "loss" and (r["fen"], r["played"]) not in had]
    for kind, test in (("settled", lambda r: r["form"] == "settled" and not hit(r)), ("missed", lambda r: r["form"] == "missed"),
                       ("settled", lambda r: r["form"] == "settled" and hit(r))):
        n = 0
        for r in sorted((r for r in R if test(r)), key=lambda r: S2.X.order("ship2-fixture", r["key"], r["ply"])):
            c = {"kind": kind, "side": r["side"], "label": r["label"], "fen": r["fen"], "played": r["played"], "pv": r["pv"], "after": r["after"], "sb": r["sb"],
                 "sa": r["sa"], "prev": r["prev"], "prev2": r.get("prev2"), "before": (r["old_texts"] or [None])[0], "now": r["card"], "source": r["source"]}
            card = X2._card(c)
            if card and card["sentence"] == r["card"]:           # (one that needs more of the game than a case carries is not a case)
                out.append(c)
                print(f"new {kind}: {r['card']}")
                n += 1
            if n == 3:
                break
    if "--write" in sys.argv:
        FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

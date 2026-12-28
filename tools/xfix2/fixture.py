"""EXPLAIN-FIX-2: tests/fixtures/xfix2_cases.json from a study's rows: positions, stored lines and scores, no ids (tests/test_xfix2.py). No engine.

    python tools/xfix2/fixture.py STUDY[,STUDY] [N]      # the four examples of the prompt, and N (3) seeded a form or wording
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402

FOUR = ("This allows Black to win a queen: 17...Bxd6.", "This allows White to win a queen: 10.Nxh4.", "This allows White to win a bishop: 21.Qxf5.",
        "You left the queen on c7 hanging — Qxc7 wins it.")
KINDS = {"loses": lambda r, t: r.get("form") == "loses", "leaves": lambda r, t: r.get("form") == "leaves", "not saved": lambda r, t: r.get("form") == "not saved",
         "mate": lambda r, t: r.get("form") == "mate", "settled": lambda r, t: r.get("form") == "settled", "missed": lambda r, t: r.get("form") == "missed",
         "now wins": lambda r, t: r["source"] == "engine_line" and re.search(r" now wins? ", t), "at least": lambda r, t: "at least" in t,
         "now mates": lambda r, t: r["source"] in ("rules", "engine_line") and re.search(r" now mates? ", t),
         "same piece": lambda r, t: r["source"] == "rules" and r["silencer"] is None and "drops the" in t}


def main() -> int:
    R = [r for r in X.rows(*sys.argv[1].split(",")) if r["card"] and r["label"] in X.ERRORS]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    out = []

    def add(kind, r):
        out.append({"kind": kind, "side": r["side"], "label": r["label"], "fen": r["fen"], "played": r["played"], "pv": r["pv"], "after": r["after"],
                    "sb": r["sb"], "sa": r["sa"], "prev": r["prev"], "prev2": r.get("prev2"), "before": (r["old_texts"] or [None])[0], "now": r["card"], "source": r["source"]})
    for t in FOUR:
        for r in sorted((r for r in R if r["old_texts"] and r["old_texts"][0] == t and r["plain"]), key=lambda r: X.order("fixture", r["key"], r["ply"])):
            if out and out[-1]["before"] == t and t != FOUR[1]:
                break
            add("example", r)
    for k, f in KINDS.items():
        # ("still hanging" is read from more of the game than a case carries)
        for r in sorted((r for r in R if f(r, r["card"]) and "still" not in " ".join(r["old_texts"])), key=lambda r: X.order("fixture", k, r["key"], r["ply"]))[:n]:
            add(k, r)
    p = X.ROOT / "tests" / "fixtures" / "xfix2_cases.json"
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(out)} cases")
    for c in out:
        print(c["kind"], "|", c["before"], "|", c["now"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

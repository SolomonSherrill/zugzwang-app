"""COST-6 F: round 1's marks of the five cells by the shape of the sentence (what it claims, how far off), to choose the rules for round 2. No engine.

    python tools/cost6/cellview.py Mo.1 Me.1 …
"""
from __future__ import annotations

import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import marks as M5  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6 import rounds as R  # noqa: E402

FAR = {"at once": 0, "a move later": 1, "two moves later": 2, "three moves later": 3, "four moves later": 4, "five moves later": 5}


def shape(s: str) -> tuple[str, str]:
    """(the claim's kind, how far off)."""
    far = next((str(v) for k, v in FAR.items() if k in s), "-")
    kind = ("line's end" if "by the line's end" in s else "trades" if re.search(r"trades? (queens )?into", s) or "trade queens" in s or "trade into" in s
            else "loose" if "your loose" in s else "tactic" if re.search(r"fork|skewer|pin |discovered|trap|hit your", s) else "queens a pawn" if "queens a pawn" in s else "wins")
    side = "missed" if re.search(r"was better|misses|would have", s) else "allows"
    return f"{side}: {kind}", far


def main() -> int:
    by: dict = {}
    for name in sys.argv[1:]:
        xs = list(C.rows(R.path(name)))
        a, b, c = (R.answers(name, m) for m in (1, 2, 3))
        for n, x in enumerate(xs, 1):
            v = [a[n], b[n]] + ([c[n]] if M5.split(a[n], b[n]) else [])
            t, y = M5.result(v)
            k, far = shape(x["sentence"])
            for key in (("kind", k), ("far", k.split(":")[0] + " " + far), ("both", f"{k} {far}"), ("cell", name)):
                by.setdefault(key, Counter()).update(n=1, true=t == "true", why=bool(y))
    for (g, k), v in sorted(by.items()):
        print(f"  {g:5} {k:32} true {v['true']:3}/{v['n']:<3} the real reason {v['why']:3}/{v['n']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

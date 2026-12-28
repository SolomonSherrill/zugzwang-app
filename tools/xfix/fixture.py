"""EXPLAIN-FIX B: tests/fixtures/xfix_cases.json: EXPLAIN-MAP's nineteen false items (b_true.out) as positions and lines, no ids. No engine.

    python tools/xfix/fixture.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix import say as X  # noqa: E402
from tools.xmap import common as C  # noqa: E402

CLASS = {40: 1, 60: 1, 207: 1, 303: 1, 221: 2, 275: 2, 6: 3, 130: 3, 268: 3, 43: 4, 67: 5, 70: 6, 163: 6, 291: 7, 196: 8, 300: 8, 24: 9, 154: 9, 198: 9}


def main() -> int:
    from tools.xmap import say as S
    C.as_packaged()
    X._init(None)
    want = {}
    for line in (C.ROOT / "review" / "scratch" / "xmap" / "b_true.set.txt").read_text().splitlines():
        n, family, key, ply = line.split("\t")
        if int(n) in CLASS:
            want[key, int(ply)] = (int(n), family)
    out = []
    for run in S.his_runs():
        if run[2] in {k for k, _p in want}:
            for r in S.his((run, {}))["rows"]:
                if (r["key"], r["ply"]) in want:
                    n, family = want[r["key"], r["ply"]]
                    out.append({"item": n, "class": CLASS[n], "family": family, **{k: r[k] for k in ("fen", "played", "best", "pv", "after", "sb", "sa", "label", "prev", "phase")},
                                "before": r["old_texts"], "after_fix": r["texts"]})
    out.sort(key=lambda r: r["item"])
    (C.ROOT / "tests" / "fixtures" / "xfix_cases.json").write_text(json.dumps(out, indent=0) + "\n")
    print(len(out), "cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

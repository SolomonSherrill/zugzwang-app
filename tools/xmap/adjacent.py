"""EXPLAIN-MAP E11: the adjacent-ply test on the "why it works now" lines that start with the move played (say.py tests the card's own).

    python tools/xmap/adjacent.py      # -> .work/xmap/adjacent_why.jsonl: corpus, key, ply, adjacent. No engine.

`plans.reply_contradicted` on the opponent's first reply in the line. A one-move line, or a line that starts with a move not played, names no
reply that could be tested: "not checkable".
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402


def main() -> int:
    C.as_packaged()
    from tools.xmap import say
    from zugzwang.core.database import Database, MoveAnalysis
    from zugzwang.core.explain import stored_ply_row
    from zugzwang.positional.plans import reply_contradicted
    want: dict = defaultdict(list)
    for r in C.rows(C.SAID):
        w = r["why_now"]
        if w and w["said"]:
            want[(r["corpus"], r["key"])].append((r["ply"], r["played"], w["line"]))
    db = Database(C.COPY, read_only=True)

    def games():
        for run_id, gid, key, *_x in say.his_runs():
            if ("his", key) in want:
                yield "his", key, db.load_move_analyses(run_id), db.load_review_run(gid, run_id).final_lines or []
        names = set(MoveAnalysis.__dataclass_fields__)
        for s in C.LICHESS.read_text().splitlines():
            d = json.loads(s)
            if ("lichess", d["id"]) in want:
                yield "lichess", d["id"], [MoveAnalysis(**{k: v for k, v in p.items() if k in names}) for p in d["plies"]], d["final_lines"]

    n: Counter = Counter()
    with open(C.ADJACENT, "w") as f:
        for corpus, key, plies, final in games():
            rows = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines} for m in plies}
            for ply, played, line in want[(corpus, key)]:
                a = "not checkable"
                if len(line) > 1 and line[0] == played:
                    a = reply_contradicted(rows, ply, line[1], final) or "holds"
                n[(corpus, a)] += 1
                f.write(json.dumps({"corpus": corpus, "key": key, "ply": ply, "adjacent": a}) + "\n")
    print(dict(n))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

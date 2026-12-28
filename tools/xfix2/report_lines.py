"""EXPLAIN-FIX-2 C10: the game report's lines, as the checkout in the working directory writes them, for every game of his in the copy; then the
lines that differ between two runs. No engine.

    cd <checkout> && python <this file> dump OUT.json        # game -> {"lines", "byPiece", "shown": sentences of the cards shown}
    python tools/xfix2/report_lines.py diff THEN.json EXPLAIN_FIX.json NOW.json
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.getcwd())


def dump(out: Path) -> int:
    from tools.cost5 import common as C
    from tools.why0 import common as W
    from zugzwang.core.game_report import build_report
    C.refuse_live(C.COPY)
    if "--before" in sys.argv:                 # the sentences as before EXPLAIN-FIX (its undo)
        from zugzwang.core import claim_truth as T
        T.CHECKS = False
    import sqlite3
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    meta = {i: (res or "", term or "") for i, res, term in con.execute("SELECT id, result, termination FROM games")}
    got, bad = {}, Counter()
    for row in sorted(W.owner_runs(C.COPY), key=lambda r: str(r[2])):
        g = W.owner_game(row, C.COPY)
        try:
            res, term = meta[row[1]]
            r = build_report(g.plies, game_plies=len(g.plies), result=res, termination=term, player_color=g.player, depth=g.depth, final_lines=g.final_lines)
        except Exception as e:  # noqa: BLE001
            bad[f"{type(e).__name__} {e}"[:120]] += 1
            continue
        got[str(g.key)] = {"lines": r["lines"], "byPiece": bool((r.get("decided") or {}).get("byPiece")),
                           "shown": {str(c["ply"]): c["sentences"] for c in r["moments"]["shown"]}}
    out.write_text(json.dumps(got))
    print(f"{len(got)} reports, {dict(bad)}")
    return 0


def diff(a: str, b: str, c: str) -> int:
    A, B, D = (json.loads(Path(p).read_text()) for p in (a, b, c))
    for name, x in (("before EXPLAIN-FIX", A), ("after EXPLAIN-FIX", B), ("now", D)):
        n = Counter()
        for r in x.values():
            n["lines"] += len(r["lines"])
            n["decided at a dropped piece"] += r["byPiece"]
            n["cards shown"] += len(r["shown"])
            n["cards with a sentence"] += sum(bool(s) for s in r["shown"].values())
        print(f"{name}: {len(x)} reports, {dict(n)}")
    n = Counter()
    for k in sorted(D):
        a_, b_, d_ = (set(x[k]["lines"]) if k in x else set() for x in (A, B, D))
        n["lines EXPLAIN-FIX lost, back word for word"] += len((a_ - b_) & d_)
        n["lines EXPLAIN-FIX lost, still away"] += len((a_ - b_) - d_)
        n["games with a line changed since EXPLAIN-FIX"] += b_ != d_
    print(dict(n))
    return 0


if __name__ == "__main__":
    raise SystemExit(dump(Path(sys.argv[2])) if sys.argv[1] == "dump" else diff(*sys.argv[2:5]))

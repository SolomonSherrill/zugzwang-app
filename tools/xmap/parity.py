"""EXPLAIN-MAP E2 (b): say.py's rows against the sidecar's own rpc_explain_move on 300 moves drawn by sha1, field by field. No engine.

    python tools/xmap/parity.py          # review/scratch/xmap/b_parity.out and b_parity.set.txt; exit 1 on one difference
"""
from __future__ import annotations

import heapq
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

N = 300


def main() -> int:
    sw = C.as_packaged()
    sys.path.insert(0, str(C.ROOT / "sidecar"))
    from features.review import ReviewMixin
    from zugzwang.core.database import Database
    from tools.xmap.say import his_runs
    pick = heapq.nsmallest(N, (r for r in C.rows(C.SAID) if r["corpus"] == "his" and not r["book"]), key=lambda r: C.order("parity", r["key"], r["ply"]))
    srv = type("S", (ReviewMixin,), {"_level_for": lambda self, *a: None})()       # the Maia line is no family (E3)
    srv._db = Database(C.COPY, read_only=True)
    runs = {r[2]: (r[1], r[0]) for r in his_runs()}
    bad, spoke = [], 0
    for r in pick:
        gid, run_id = runs[r["key"]]
        a = srv.rpc_explain_move(gid, r["ply"], run_id)
        card = a["card"]
        # MoveCard.svelte: todayCard, effectsLineShown, descriptions only with no card
        app = {"card": card["source"] if card else None, "card_text": card["sentence"] if card else None, "grey": card["grey"] if card else None,
               "effects": a["effects_line"] if r["label"] not in ("mistake", "miss", "blunder") else None,
               "compared": [[d["descriptor"], d["text"]] for d in a["descriptions"]] if not card else []}
        spoke += bool(card or app["effects"] or app["compared"])
        if a["claims"] and not card:
            bad.append(f"{r['key']} ply {r['ply']}: a claim with no card")
        for k, v in app.items():
            if v != r[k]:
                bad.append(f"{r['key']} ply {r['ply']} {k}: app {v!r}, map {r[k]!r}")
        if a["plan"] is not None:
            bad.append(f"{r['key']} ply {r['ply']}: a plan line in a packaged build")
    out = [f"== EXPLAIN-MAP E2 (b): {len(pick)} moves of his games against rpc_explain_move ({time.strftime('%Y-%m-%d %H:%M')}); FROZEN {sw['FROZEN']}",
           f"  moves where something shows: {spoke}", f"  differences: {len(bad)}", *("  " + x for x in bad[:40])]
    print("\n".join(out))
    (C.SCRATCH / "b_parity.out").write_text("\n".join(out) + "\n")
    (C.SCRATCH / "b_parity.set.txt").write_text("".join(f"{r['key']}\t{r['ply']}\n" for r in pick))
    return 1 if bad or len(pick) < N else 0


if __name__ == "__main__":
    raise SystemExit(main())

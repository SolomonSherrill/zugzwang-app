"""CONCEPTS-0 C6: what a candidate would add beside what the app says today (his games, half B). No engine.

    .venv/bin/python tools/concepts0/coverage.py     # review/scratch/concepts0/coverage_app.out

Joins the candidates (reasons_his.jsonl) to EXPLAIN-MAP's baseline (review/scratch/xmap/baseline.jsonl in the main checkout) on the game id and the ply: of his moves
outside the book that lost 0.05 or more, how many this study's quiet definition takes, what the app says there, what a candidate would add, and how far the two studies' "quiet" agree.
EXPLAIN-MAP's Lichess games are another set than this study's, so Lichess has no such join.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.concepts0 import common as C  # noqa: E402

REAL = (11, 57)       # round 1, his: the markers' real reason (r1.out)


def main() -> int:
    base = C.MAIN / "review" / "scratch" / "xmap" / "baseline.jsonl"
    meta = json.loads(base.with_name("baseline.meta.json").read_text())
    app = {}
    for x in open(base):
        r = json.loads(x)
        if r["corpus"] == "his" and r["whose"] == "his" and r["half"] == "B" and r["label"] != "book" and r["loss"] is not None and r["loss"] >= 0.05:
            app[r["key"], r["ply"]] = r
    items = {(r["key"], r["ply"]): r for r in map(json.loads, open(C.DATA / "reasons_his.jsonl")) if r["set"] == "M" and r["half"] == 1}
    joined = {k: (app[k], items[k]) for k in items if k in app}
    pts = lambda ks: sum(app[k]["loss"] for k in ks)      # noqa: E731
    out = [f"CONCEPTS-0 C6 beside the app: EXPLAIN-MAP's baseline sha256 {meta['sha256'][:12]}, copy {meta['copy_sha256'][:12]}, made {meta['made_at']}",
           f"his moves in half B, not book, 0.05 or more lost: {len(app)}, {pts(app):.1f} points",
           f"this study's quiet items: {len(items)}, of them in the baseline {len(joined)}: {C.rate(len(joined), len(app))} of the moves, {pts(joined) / pts(app):.3f} of the points"]
    q = Counter((v["tactical"], k in items) for k, v in app.items())
    out.append(f"quiet by EXPLAIN-MAP's E8: {q[False, True] + q[False, False]}; of this study's items E8 also calls quiet {C.rate(q[False, True], len(joined))}; of E8's quiet moves this study takes {C.rate(q[False, True], q[False, True] + q[False, False])}")
    rows = defaultdict(list)
    for k, (a, r) in joined.items():
        for g in ("all", "phase " + r["phase"], "label " + str(a["label"])):
            rows[g].append(k)
    out.append("of the joined items: the app gives no reason today; a candidate (rules 1) there; its points; the points a TRUE reason would cover at round 1's rate " + f"({REAL[0]}/{REAL[1]})")
    for g, ks in sorted(rows.items()):
        none = [k for k in ks if app[k]["no_reason"]]
        add = [k for k in none if "concept" in items[k]["r"]]
        out.append(f"  {g:22s} n {len(ks):4d}  no reason {C.rate(len(none), len(ks))}  candidate there {C.rate(len(add), len(ks))}  points {pts(add):.2f} of {pts(ks):.2f}; x rate {pts(add) * REAL[0] / REAL[1]:.2f}")
    allnone = [k for k in app if app[k]["no_reason"]]
    add = [k for k in joined if app[k]["no_reason"] and "concept" in items[k]["r"]]
    out.append(f"of all his half-B moves above with no reason today ({len(allnone)}, {pts(allnone):.1f} points) a candidate reaches {C.rate(len(add), len(allnone))}, {pts(add) / pts(allnone):.3f} of their points; by the plan's own rule 0")
    print("\n".join(out))
    (C.SCRATCH / "coverage_app.out").write_text("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

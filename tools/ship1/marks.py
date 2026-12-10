"""SHIP-1 C (EXPLANATIONS.md "SHIP-1", Z1): the markers on the sentences Z1 rewords (`c_changed.set.txt`, at most 20). No engine.

    python tools/ship1/marks.py dossier      # review/scratch/ship1/marks/r1.Z1.md: each changed sentence as the app now says it
    python tools/ship1/marks.py tally        # the two markers' answers (r1.Z1.m1.tsv, r1.Z1.m2.tsv; a third, m3, on the splits): bar 0.90 true

The dossier is WHY-NOW-2 D's (`tools/whynow2/marks.block`), each item's sentence today's (rules.HITS_WON on, C's and D's fixes on).
Each marker answers one line per item: "n<TAB>true|partly|false<TAB>yes|no<TAB>note".
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.whynow2 import common as C  # noqa: E402
from tools.whynow2 import marks as M  # noqa: E402

OUT = C.ROOT / "review" / "scratch" / "ship1"
MARKS = OUT / "marks"
BAR = 0.90


def items() -> list[dict]:
    from tools.whynow2.corpus import stored_mate_of, stored_rows
    from tools.whynow2.replay import replay
    from zugzwang.core.why_now import rules
    from zugzwang.core.why_now import tactic as TC
    rules.HITS_WON, rules.D_FIXES, rules.C_FIXES = True, True, True
    want = []
    for line in (OUT / "c_changed.set.txt").read_text().splitlines():
        k, p, kind = line.split("\t")
        want.append((k, int(p), kind))
    every = {(it["key"], it["ply"], it["kind"]): it for it in map(json.loads, open(C.DATA / "items.jsonl"))}
    rows = stored_rows(C.COPY, {(k, p) for k, p, _ in want})
    out = []
    for w in want:
        x = {**every[w], "stored_mate": stored_mate_of(every[w], rows)}
        r = replay(x)
        if r.get("sentence"):
            out.append({**x, "sentence": r["sentence"], "named": r["named"], "won": r["won"], "change": r["change"],
                        "said_tactic": TC.to_json(r["tactic"]), "marks": r["marks"]})
    return out[:20]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("dossier", "tally"))
    a = ap.parse_args()
    xs = items()
    if a.what == "dossier":
        MARKS.mkdir(parents=True, exist_ok=True)
        p = MARKS / "r1.Z1.md"
        p.write_text("# SHIP-1 Z1 markers, round 1: the sentences his #7's rule rewords\n\n"
                     + "\n".join(M.block(i + 1, it) for i, it in enumerate(xs)))
        with open(MARKS / "r1.Z1.set.txt", "w") as f:
            for i, it in enumerate(xs, 1):
                print(f"{i}\t{it['key']}\t{it['ply']}\t{it['kind']}\t{it['sentence']}", file=f)
        print(p, len(xs))
        return 0
    ans = [M.read_tsv(MARKS / f"r1.Z1.m{j}.tsv") if (MARKS / f"r1.Z1.m{j}.tsv").exists() else {} for j in (1, 2, 3)]
    rows = []
    for n, it in enumerate(xs, 1):
        if n not in ans[0] or n not in ans[1]:
            print(f"  item {n}: an answer is missing")
            continue
        t = [ans[0][n][0], ans[1][n][0]]
        w = [ans[0][n][1], ans[1][n][1]]
        if t[0] != t[1] and n in ans[2]:
            t.append(ans[2][n][0])
        if w[0] != w[1] and n in ans[2]:
            w.append(ans[2][n][1])
        tt = M.majority(t) if len(t) == 3 else (t[0] if t[0] == t[1] else "split")
        ww = M.majority(w) if len(w) == 3 else (w[0] if w[0] == w[1] else "split")
        rows.append((n, it, tt, ww))
    k = len(rows)
    nt = sum(1 for r in rows if r[2] == "true")
    lo, hi = M.wilson(nt, k)
    with open(OUT / "marks.out", "w") as f:
        print(f"SHIP-1 Z1 markers, round 1: {k} items marked of {len(xs)}; true {nt}/{k} = {nt / k if k else 0:.3f} "
              f"(Wilson 95% [{lo:.3f}, {hi:.3f}]); bar {BAR}: {'MET' if k and nt / k >= BAR else 'NOT MET'}; worth saying "
              f"{sum(1 for r in rows if r[3] == 'yes')}/{k}", file=f)
        for n, it, tt, ww in rows:
            notes = " | ".join(a[n][2] for a in ans if n in a and a[n][2])
            print(f"  {n}\t{it['key']} ply {it['ply']} {it['kind']}\t{tt}\t{ww}\t{it['sentence']}\t{notes}", file=f)
    print(open(OUT / "marks.out").read())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

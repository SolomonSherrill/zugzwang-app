"""EXPLAIN-FIX C: a study's changes by family and by check (EXPLANATIONS.md "EXPLAIN-FIX", F12). No engine.

    python tools/xfix/tally.py NAME [--corpus his|lichess] [--whose his|opponent|mover] [--show REASON N]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix.say import DATA  # noqa: E402
from tools.xmap.marks import san_line, score  # noqa: E402


def fam(r: dict, which: str) -> str | None:
    f = r[f"{which}families"]
    if "why_now" in f:
        return f"why_now {r['kind']}" if r["kind"] else "why_now"
    return next((x for x in f if x not in ("effects", "compared")), None) or ("effects" if "effects" in f else None)


def why(r: dict) -> str:
    return r["why_reason"] or (r["card_reason"] if r["old_families"] and r["old_families"][0] in ("rules", "engine_line") else None) or "other"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--corpus", default="his")
    ap.add_argument("--whose", default=None)
    ap.add_argument("--show", nargs=2)
    ap.add_argument("--family")
    a = ap.parse_args()
    t: dict = defaultdict(Counter)
    pts: dict = defaultdict(float)
    reasons: dict = defaultdict(Counter)
    ex = []
    for line in open(DATA / f"{a.name}.jsonl"):
        r = json.loads(line)
        if r["corpus"] != a.corpus or (a.whose and r["whose"] != a.whose):
            continue
        o = fam(r, "old_")
        k = f"{o} ({r['old_rule']})" if o == "rules" else o
        first = lambda q: q[0] if q else None  # noqa: E731
        t[k]["shown before"] += 1
        same = first(r["texts"]) == first(r["old_texts"])
        what = "same" if same else "silent" if not r["families"] else "another family" if fam(r, "") != o else "changed"
        t[k][what] += 1
        if not same:
            reasons[k][f"{what}: {why(r)}"] += 1
            if what != "changed":
                pts[k] += r["loss"] or 0
            if a.show and a.show[0] in f"{what}: {why(r)}" and (not a.family or a.family in str(k)):
                ex.append(r)
    for k in sorted(t, key=lambda x: -t[x]["shown before"]):
        c = t[k]
        print(f"{k} | before {c['shown before']} | same {c['same']} | silent {c['silent']} | another family {c['another family']} | changed {c['changed']} | "
              f"points on those no longer said {pts[k]:.1f}")
        for w, n in reasons[k].most_common(9):
            print(f"      {n} {w}")
    ex.sort(key=lambda r: hashlib.sha1(f"xfix-show:{r['key']}:{r['ply']}".encode()).hexdigest())
    for r in ex[: int(a.show[1]) if a.show else 0]:
        print(f"\n{r['key']} {r['ply']} {r['label']} {r['whose']} [{why(r)}]\n  WAS {r['old_texts']}\n  NOW {r['texts']}\n  FEN {r['fen']}  prev {san_line(r['prev'][0], [r['prev'][1]]) if r['prev'] else None}"
              f"\n  best {san_line(r['fen'], r['pv'], 14)}  {score(r['sb'])}\n  play {san_line(r['fen'], [r['played'], *r['after']], 14)}  {score(r['sa'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

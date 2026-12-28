"""EXPLAIN-FIX-2 F: the owner's text read, ten half-B moves no marker saw. No engine.

    python tools/xfix2/read.py OLD_STUDY NEW_STUDY M5_STUDY NOW.json[,NOW.json] THEN.json      # review/scratch/xfix2/read.txt and read.set.txt
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402
from tools.xfix2 import marks as M  # noqa: E402
from tools.xmap.marks import san_line  # noqa: E402

#: in two halves: the public scan takes the whole for a link to a game
HOST = "lichess.org" + "/analysis"


def main() -> int:
    old, new, m5, now, then = sys.argv[1:6]
    (X.SCRATCH / "read.set.txt").unlink(missing_ok=True)
    ef = json.loads(Path(then).read_text())                  # M5's sentences on EXPLAIN-FIX's tree
    was = {(r["key"], r["ply"]): r for r in X.rows(old) if r["corpus"] == "his"}
    said: dict = {}
    for p in now.split(","):
        said.update(json.loads(Path(p).read_text()))
    R = M.fresh([r for r in X.rows(new) if r["corpus"] == "his" and r["whose"] == "his" and r["half"] == "B" and r["label"] in X.ERRORS], "read")
    # (this run's own read is not in the way of itself: main() removes its set file first)
    # round m1 took every M5 move no marker ever saw: these are moves this run's markers did not see, whose sentence lost its price
    mine = X.done("read")
    F5 = [r for r in X.rows(m5) if r["whose"] == "his" and r["half"] == "B" and (r["key"], r["ply"]) not in mine
          and " for " in (ef.get(f"{r['key']} {r['ply']}") or "")]
    silenced = [r for r in R if not was[(r["key"], r["ply"])]["card"]]

    def m5_of(r):
        return said.get(f"{r['key']} {r['ply']}")
    kinds = (("a plain loss", 3, [r for r in silenced if r["plain"] and r["source"] == "loss" and r["form"] in ("loses", "leaves", "not saved") and not m5_of(r)]),
             ("\"does not stop\" or \"now mates\"", 3, [r for r in R if r["card"] and r["reword"] and (" now mate" in r["card"] or "does not stop" in r["card"]) and not m5_of(r)]),
             ("M5 without a price", 2, [r for r in F5 if " for " not in r["texts"][0]]),
             ("still silent", 2, [r for r in silenced if r["old_texts"] and not r["families"] and not m5_of(r)]))
    out, ids, used, n = [], [], set(), 0
    for kind, want, c in kinds:
        k = 0
        for r in sorted(c, key=lambda r: X.order("read", kind, r["key"], r["ply"])):
            if r["key"] in used or k == want:
                continue
            used.add(r["key"])
            k += 1
            n += 1
            o = was[(r["key"], r["ply"])]
            black = " b " in r["fen"]
            m5now = kind.startswith("M5")
            sent = r["texts"][0] if m5now else r["card"]
            then_ = ef.get(f"{r['key']} {r['ply']}") if m5now else o["card"]
            out.append(f"""{n}. {kind}
   https://{HOST}/{r['fen'].replace(' ', '_')}{'?color=black' if black else ''}
   The move: {san_line(r['fen'], [r['played']], 1)} ({r['label']})
   The stored line after it: {san_line(r['fen'], [r['played'], *r['after']], 12)}
   The best line instead: {san_line(r['fen'], r['pv'], 8)}
   Before EXPLAIN-FIX: {r['old_texts'][0] if r['old_texts'] else '(nothing)'}
   After EXPLAIN-FIX:  {then_ or '(nothing)'}
   Now:                {sent or '(nothing)'}
""")
            ids.append(f"{n}\t{kind}\t{r['corpus']}\t{r['key']}\t{r['ply']}")
        if k < want:
            print(f"{kind}: only {k} of {want}")
    d = X.ROOT / "review" / "scratch" / "xfix2"
    (d / "read.txt").write_text("\n".join(out))
    (d / "read.set.txt").write_text("\n".join(ids) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

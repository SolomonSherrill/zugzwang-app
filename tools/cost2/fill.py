"""COST-2: the items read again with the code as committed, the reads the run did not make supplied (EXPLANATIONS.md "COST-2", Q15).

    python tools/cost2/fill.py .work/cost2/items.jsonl .work/cost2/items2.jsonl

The lines are the stored ones; a line's depth-18 end read and its stable read depend on its last position only. Where the committed
code needs a read the run did not make (`events.needs_read`; `cards.analyse`'s needs_stable under any switch step), one Stockfish 18
process makes it (its process ID appended to .work/cost2/pids.txt). The summary line counts them.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost2 import common as C  # noqa: E402
from tools.cost2 import run as RUN  # noqa: E402


def main() -> int:
    from tools.cost1 import events as EV1
    from tools.cost2 import cards as CA
    from tools.cost2 import events as EV
    src, dst = sys.argv[1], sys.argv[2]
    C.refuse_live(C.COPY)
    started = False
    made = Counter()
    n = 0
    t0 = time.time()
    load0 = C.load_avg()
    with open(src) as f, open(dst, "w") as out:
        for line in f:
            it = json.loads(line)
            n += 1
            for role, lj in it["lines"].items():
                if not lj["ucis"]:
                    continue
                ln = EV1.make_line(lj["root"], lj["ucis"], lj["x"] == "white")
                c, _f = EV.cut(ln)
                if lj.get("sc") is None and lj.get("sc_how") is None and EV.needs_read(ln, EV.cut_line(ln, c)):
                    if not started:
                        RUN._init()
                        started = True
                    sc, how = RUN.end_sc(ln, RUN.read18)
                    lj["sc"], lj["sc_how"] = RUN._j(sc), how
                    made["read18"] += 1
            for role, lj in it["lines"].items():
                if role == "own" or not lj["ucis"] or lj.get("stable") is not None:
                    continue
                need = False
                for step in RUN.STEPS:
                    sw = frozenset(step)
                    R = CA.reads(it, sw)
                    for k in [k for k in it["kinds"] if k in ("M", "C", "L")]:
                        if k == "C" and role != "missed":
                            continue
                        if CA.analyse({**it, "_kind": k}, role, R, sw).get("needs_stable"):
                            need = True
                if need:
                    if not started:
                        RUN._init()
                        started = True
                    ln = EV1.make_line(lj["root"], lj["ucis"], lj["x"] == "white")
                    sc, _how = RUN.end_sc(ln, RUN.read22)
                    lj["stable"] = RUN._j(sc)
                    made["read22"] += 1
            out.write(json.dumps(it) + "\n")
    if started:
        RUN._ENGINE.quit()
        with open(C.PIDS, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} fill.py done: its engine quit\n")
    print(f"# COST-2 fill.py ({time.strftime('%Y-%m-%d')}): items {n}; reads the run had not made, made here: "
          f"{dict(made) or 0}; {time.time() - t0:.0f} s, one engine; load at the start {load0}, at the end {C.load_avg()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""COST-1 E: the events read again with the fixed code from run.py's stored lines, no engine (EXPLANATIONS.md "COST-1").

    python tools/cost1/rederive.py .work/cost1/items.jsonl .work/cost1/items2.jsonl     # first pass: the 411 missing reads made
    python tools/cost1/rederive.py .work/cost1/items2.jsonl .work/cost1/items3.jsonl    # with the code as committed: no new read

items3.jsonl, the second pass on items2.jsonl with the code as committed, is the file E's R2, the coverage after the fixes
(review/scratch/cost1/e_coverage.out) and F's read are drawn from. The first pass ran under an earlier state of the fixes; it only
supplied the reads (a read depends on the line's last position, not on the code).

Each stored line is replayed (make_line on its root and moves); its end's score is the one run.py read and stored (the line's last
position does not change, so neither does its read). A line whose events now need a read run.py did not make gets it from one
Stockfish 18 process, the end search P6 fixes (its process ID appended to .work/cost1/pids.txt); the summary line counts them. The
time per move is run.py's, unchanged.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost1 import events as EV  # noqa: E402
from tools.cost1 import run as RUN  # noqa: E402


def stored_search(sc, x: bool, missing: list, engine_search):
    def search(board):
        if sc is None:
            missing.append(1)
            return engine_search(board)
        v = sc if board.turn == x else -sc
        if abs(v) >= 1e9:
            return None, (1 if v > 0 else -1)
        return round(v * 100), None
    return search


def main() -> int:
    src, dst = sys.argv[1], sys.argv[2]
    n = changed = 0
    miss = Counter()
    import time
    from tools.cost1 import common as C
    C.refuse_live(C.COPY)
    eng = None

    def engine_search(board):
        nonlocal eng
        if eng is None:
            search, eng = EV.engine_end_search(str(C.STOCKFISH))
            engine_search.search = search
            with open(C.PIDS, "a") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} rederive.py {os.getpid()} stockfish {eng.transport.get_pid()}\n")
        return engine_search.search(board)
    with open(src) as f, open(dst, "w") as out:
        for line in f:
            it = json.loads(line)
            n += 1
            before = json.dumps(it["lines"], sort_keys=True)
            for role, lj in list(it["lines"].items()):
                x = lj["x"] == "white"
                ln = EV.make_line(lj["root"], lj["ucis"], x)
                missing: list = []
                rd = EV.read_line(ln, stored_search(lj["end"]["sc"], x, missing, engine_search))
                nj = RUN._line_json(rd)
                if missing:
                    miss[role] += 1
                for e, ej in zip(rd.events, nj["events"]):
                    ej["named"] = EV.named(e, it["today"])
                if lj["end"]["how"] == "search" and not missing:
                    nj["end"] = lj["end"]
                it["lines"][role] = nj
            if json.dumps(it["lines"], sort_keys=True) != before:
                changed += 1
            out.write(json.dumps(it) + "\n")
    if eng is not None:
        eng.quit()
        with open(C.PIDS, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} rederive.py done: its engine quit\n")
    print(f"# COST-1 rederive: items {n}, items whose lines' events changed {changed}; lines that needed a read run.py "
          f"did not make (read here): {dict(miss) or 0}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""COST-6 Z2: the fresh Lichess games chosen by the look, analysed whole as the app analyses a game (WHY-0's worker: Stockfish 18, depth 14, one thread).

    python tools/cost6/analyse.py N [--new]      # N more games: .work/xp/COST-6/lichess_oct_analysed.jsonl (its own cache)

A game is chosen where one of its looked-at mistakes has a draft (`cost.allowed.draft`: a sentence that could be said, its test not made), in the look's order;
--new: where the draft names one of COST-6 D's kinds.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import common as C  # noqa: E402
from tools.cost6.look import order  # noqa: E402


def drafts(x: dict) -> list[str]:
    """What the drafts of a looked-at game name."""
    from zugzwang.core.cost import allowed as A
    from zugzwang.core.cost import item as IT
    out = []
    for it in x["items"]:
        a, z = IT._pawns(*it["score_before"]), IT._pawns(*it["score_after"])
        d = A.draft({**it, "drop": None if a is None or z is None else a - z, "reply": None, "reply_label": None})
        if d.get("sentence"):
            out.append(d["named"])
    return out


def _init() -> None:
    os.nice(5)
    from tools.why0 import analyse_lichess as AN
    AN._init()
    with open(C.PIDS, "a") as f:
        f.write(f"{C.now()} analyse.py worker {os.getpid()} stockfish {AN.ENGINE.transport.get_pid()}\n")


def one(g: dict) -> str:
    from tools.why0 import analyse_lichess as AN
    return AN.one(g)


def main() -> int:
    n = int(sys.argv[1])
    new = "--new" in sys.argv
    from zugzwang.core.cost import allowed as A
    kinds = getattr(A, "NEW_KINDS", ())
    done = {x["id"] for x in C.rows(C.ANALYSED)} if C.ANALYSED.exists() else set()
    named: Counter = Counter()
    pick = set()
    looked = sorted(C.rows(C.LOOK), key=lambda x: order(x["id"]))
    for x in looked:
        d = drafts(x)
        named.update(d)
        if x["id"] not in done and any((not new) or k in kinds for k in d):
            pick.add(x["id"])
    want = [x["id"] for x in looked if x["id"] in pick][:n]
    by = {g["id"]: g for g in C.rows(C.FRESH) if g["id"] in set(want)}
    print(f"analyse: {len(looked)} games looked at, {sum(len(x['items']) for x in looked)} mistakes, drafts {dict(named.most_common())}; {len(done)} games done, "
          f"{len(pick)} more could speak, {len(want)} now, {C.now()}, load {C.load_avg()}", flush=True)
    t0, sec = time.time(), 0.0
    ex = ProcessPoolExecutor(C.WORKERS, initializer=_init)
    with open(C.ANALYSED, "a") as f:
        for k, line in enumerate(ex.map(one, [by[i] for i in want], chunksize=1), 1):
            f.write(line + "\n")
            f.flush()
            s = json.loads(line).get("seconds") or {}
            sec += sum(s.values())
            if k % 50 == 0:
                print(f"  {k}/{len(want)}, {time.time() - t0:.0f} s, load {C.load_avg()}", flush=True)
    print(f"  done: engine processes' seconds {sec:.0f}; {time.time() - t0:.0f} s, {C.now()}", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

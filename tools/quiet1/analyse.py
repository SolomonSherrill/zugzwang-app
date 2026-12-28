"""QUIET-1 Q1: the fresh Lichess games analysed as the app analyses a game (CONCEPTS-0's worker on this run's games).

    python tools/quiet1/analyse.py [n=1000] [workers=2]     # .work/xp/QUIET-1/lichess_analysed.jsonl, its own cache; at most two engines
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.concepts0 import analyse_lichess as A  # noqa: E402
from tools.quiet1 import common as Q  # noqa: E402

OUT = Q.DATA / "lichess_analysed.jsonl"


def init() -> None:
    A._init()
    with open(Q.PIDS, "a") as f:
        f.write(f"{time.strftime('%F %T')} analyse worker {os.getpid()} stockfish {A.ENGINE.transport.get_pid()}\n")


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    workers = min(2, int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    done = {r["id"] for r in Q.rows(OUT)} if OUT.exists() else set()
    gs = sorted(Q.rows(Q.DATA / f"fresh_{Q.MONTH}.jsonl"), key=lambda g: Q.sha("quiet1-pick:" + g["id"]))[:n]
    todo = [g for g in gs if g["id"] not in done]
    print(f"{len(gs)} games picked, {len(done)} done, {len(todo)} to analyse; {workers} engines at one thread, load {Q.load_avg()}", flush=True)
    t0, err = time.monotonic(), 0
    ex = ProcessPoolExecutor(workers, initializer=init)
    with open(OUT, "a") as f:
        for k, line in enumerate(ex.map(A.one, todo, chunksize=1), 1):
            err += '"error"' in line[:60]
            f.write(line + "\n")
            f.flush()
            if k % 50 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)} games, {time.monotonic() - t0:.0f} s, {err} errors, load {Q.load_avg()}", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    json  # noqa: B018
    raise SystemExit(main())

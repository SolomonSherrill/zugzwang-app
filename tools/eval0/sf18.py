"""EVAL-0: the Stockfish 18 labels (EVAL.md "Stockfish 18 labels").

    python tools/eval0/sf18.py [workers]

The judge slice: 10,000 half-B population positions per source, the first in the order of sha1("eval0-sf18:" + key); the
half-A slice: 5,000 per source, the same order. Stockfish 18 at depth 18, one thread, Hash 64 MB, a new game per position, at
most `workers` engines under nice 5. Writes `.work/eval0/sf18.jsonl` and the sets `review/scratch/eval0/sf18_{A,B}.set.txt`.
"""
from __future__ import annotations

import json
import os
import sys
import time
from multiprocessing import Pool

import chess
import chess.engine

from tools.eval0 import common as C

PER = {1: 10000, 0: 5000}
DEPTH = 18
_eng = None


def pick(rows, status):
    out = {0: [], 1: []}
    for h in (0, 1):
        for src in ("game", "db"):
            cand = [r for r, s in zip(rows, status) if s == "ok" and r["half"] == h and r["src"] == src]
            cand.sort(key=lambda r: C.sha("eval0-sf18:" + r["key"]))
            out[h] += cand[:PER[h]]
    return out


def _init():
    global _eng
    os.nice(5)
    _eng = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _eng.configure({"Threads": 1, "Hash": 64})


def _one(r):
    t = time.time()
    info = _eng.analyse(chess.Board(r["fen"]), chess.engine.Limit(depth=DEPTH), game=object())
    sc = info["score"].white()
    return {"key": r["key"], "cp18": sc.score(), "mate18": sc.mate(), "depth18": info.get("depth"),
            "nodes18": info.get("nodes"), "secs": time.time() - t}


def main(workers: int = 4) -> None:
    rows = [json.loads(line) for line in open(C.DATA / "cand.jsonl")]
    status = json.load(open(C.DATA / "pop.json"))["status"]
    sl = pick(rows, status)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    for h in (0, 1):
        (C.SCRATCH / f"sf18_{'AB'[h]}.set.txt").write_text("".join(r["key"] + "\n" for r in sl[h]))
    todo = sl[1] + sl[0]
    t0 = time.time()
    with open(C.DATA / "sf18.jsonl", "w") as out, Pool(workers, initializer=_init) as pool:
        for i, res in enumerate(pool.imap(_one, todo, chunksize=8)):
            out.write(json.dumps(res) + "\n")
            if i % 2000 == 0:
                print(f"{i}/{len(todo)} {time.time() - t0:.0f}s load {os.getloadavg()[0]:.1f}", flush=True)
    print(f"done: {len(todo)} positions (half B {len(sl[1])}, half A {len(sl[0])}) at depth {DEPTH}, "
          f"{time.time() - t0:.0f}s wall, {workers} engines at one thread, load {os.getloadavg()}", flush=True)


if __name__ == "__main__":
    main(*(int(x) for x in sys.argv[1:]))

"""WHY-NOW-2: the core's test and sentence (`zugzwang/core/why_now/run.judge`) on every item of the population.

    python tools/whynow2/test.py                        # .work/whynow2/population.jsonl -> .work/whynow2/items.jsonl

Stockfish 18 in at most 2 worker processes (Y9), each with one engine (nice 5), its process ID appended to .work/whynow2/pids.txt.
Searches at depth 14, 16 MB hash, one thread, 20 s cap, cached by (FEN, move) within a worker. One JSON line per item.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.whynow2 import common as C  # noqa: E402

_ENGINE = None
_CACHE: dict = {}


def _init() -> None:
    global _ENGINE
    os.nice(5)
    import chess.engine
    _ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _ENGINE.configure({"Threads": 1, "Hash": C.HASH_MB})
    with open(C.PIDS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} test.py worker {os.getpid()} stockfish {_ENGINE.transport.get_pid()}\n")


def search(board, move=None) -> dict:
    """{cp, mate, pv}: the side to move's view, the best move's or *move*'s."""
    import chess.engine
    k = (board.fen(), move.uci() if move else None)
    if k not in _CACHE:
        info = _ENGINE.analyse(board, chess.engine.Limit(depth=C.DEPTH, time=C.SECONDS), game=object(),
                               root_moves=[move] if move else None)
        s = info["score"].relative
        _CACHE[k] = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
    return _CACHE[k]


def one(it: dict) -> dict:
    from zugzwang.core.why_now import run as RUN
    try:
        return RUN.judge(it, search)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return {**it, "error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-800:]}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--inp", default=str(C.DATA / "population.jsonl"))
    ap.add_argument("--out", default=str(C.DATA / "items.jsonl"))
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    items = [json.loads(s) for s in open(a.inp)]
    items = [it for it in items if "error" not in it and not it.get("no_side") and "out" not in it]
    items.sort(key=lambda it: C.item_order(it["key"], it["ply"], it["kind"]))
    if a.limit:
        items = items[:a.limit]
    t0 = time.time()
    print(f"test: {len(items)} items, {C.WORKERS} engines, load at start {C.load_avg()}", flush=True)
    with open(a.out, "w") as f, ProcessPoolExecutor(C.WORKERS, initializer=_init) as ex:
        for r in ex.map(one, items, chunksize=4):
            f.write(json.dumps(r) + "\n")
            f.flush()
        print(f"done in {time.time() - t0:.0f} s, load at end {C.load_avg()}", flush=True)
        from tools.why0.common import finish
        finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

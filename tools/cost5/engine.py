"""COST-5 X12: Stockfish 18 at depth 14, one thread, 16 MB, through one cache keyed by (FEN, move, depth)."""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402

_CACHE: dict = {}
_ENGINE = None
_NEW: list = []
STATS = {"searches": 0, "seconds": 0.0, "cached": 0}


def load_cache() -> None:
    if C.LIVE_CACHE.exists() and not _CACHE:
        for x in C.rows(C.LIVE_CACHE):
            _CACHE[x["k"]] = x["v"]


def init() -> None:
    """One worker: its engine (its process ID recorded), the cache as it stood at the start."""
    global _ENGINE
    import chess.engine
    os.nice(5)
    load_cache()
    _ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _ENGINE.configure({"Threads": 1, "Hash": C.HASH_MB})
    with open(C.PIDS, "a") as f:
        f.write(f"{C.now()} worker {os.getpid()} stockfish {_ENGINE.transport.get_pid()}\n")


def search(board, move=None) -> dict:
    import chess.engine
    k = f"{board.fen()}|{move.uci() if move else ''}|{C.DEPTH}"
    if k in _CACHE:
        STATS["cached"] += 1
        return _CACHE[k]
    if _ENGINE is None:
        raise LookupError(f"not in the cache: {k}")
    t0 = time.time()
    info = _ENGINE.analyse(board, chess.engine.Limit(depth=C.DEPTH, time=C.SECONDS), game=object(),
                           root_moves=[move] if move else None)
    s = info["score"].relative
    v = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
    dt = time.time() - t0
    STATS["searches"] += 1
    STATS["seconds"] += dt
    _CACHE[k] = v
    _NEW.append({"k": k, "v": v, "s": round(dt, 4)})
    return v


def drain() -> list:
    out = list(_NEW)
    _NEW.clear()
    return out

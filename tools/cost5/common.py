"""COST-5's shared paths and settings (EXPLANATIONS.md "COST-5", X1, X2, X11, X12). Data files under .work/xp/COST-5/ only."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zugzwang.core.coach import half_of  # noqa: E402

MAIN = Path(os.environ.get("COST5_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "xp" / "COST-5"
COPY = MAIN / ".work" / "xp" / "copy.db"        # X1: the program's shared copy; read only
LICHESS = MAIN / ".work" / "why0" / "lichess_analysed.jsonl"
SCRATCH = ROOT / "review" / "scratch" / "cost5"
POP = DATA / "population.jsonl"
ITEMS = DATA / "items.jsonl"
LIVE_CACHE = DATA / "search_cache.jsonl"         # X12: every search, keyed by (FEN, move, depth)
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
WORKERS = 2
DEPTH = 14
HASH_MB = 16
SECONDS = 20.0


def half(key: str) -> int:
    """X2: 0 = half A, 1 = half B."""
    return half_of(key)


def item_order(key: str, ply: int) -> str:
    """X11: sha1("cost5-item:" + game id + ":" + ply)."""
    return hashlib.sha1(f"cost5-item:{key}:{ply}".encode()).hexdigest()


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def rows(path: Path):
    with open(path) as f:
        for line in f:
            yield json.loads(line)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d

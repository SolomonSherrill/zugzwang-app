"""COST-1's shared paths and settings (EXPLANATIONS.md "COST-1", P1 and P12). Writes under .work/cost1/ only."""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("COST1_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "cost1"
COPY = DATA / "copy.db"                  # a backup-API copy of the newest backup (P1); never the live database
SCRATCH = ROOT / "review" / "scratch" / "cost1"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
WORKERS = 5                              # half of the Mac's 10 cores (P12)
SEED = 20261204


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def half(key: str) -> int:
    """P1: 0 is half A, 1 is half B; sha1("cost1:" + platform game id), first byte & 1 (game-clustered)."""
    return hashlib.sha1(("cost1:" + key).encode()).digest()[0] & 1


def item_order(key: str, ply: int, kind: str) -> str:
    """P10: the items' order, sha1("cost1-item:" + game id + ply + kind)."""
    return sha(f"cost1-item:{key}:{ply}:{kind}")


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"

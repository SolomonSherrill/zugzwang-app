"""WHY-NOW's shared paths and settings (EXPLANATIONS.md "WHY-NOW", W1 and W10). Writes under .work/whynow/ only."""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("WHYNOW_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "whynow"
COPY = DATA / "copy.db"                  # W1: a backup-API copy of the newest backup; never the live database
SCRATCH = ROOT / "review" / "scratch" / "whynow"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
WORKERS = 2                              # W10: a quarter of the Mac's 10 cores, rounded down
DEPTH = 14                               # W3: the depth of the after-score the labels read
HASH_MB = 16
SECONDS = 20.0


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def half(key: str) -> int:
    """W1: 0 = half A, 1 = half B: sha1("whynow:" + platform game id), first byte & 1."""
    return hashlib.sha1(("whynow:" + key).encode()).digest()[0] & 1


def item_order(key: str, ply: int, kind: str) -> str:
    """W7: sha1("whynow-item:" + game id + ":" + ply + ":" + kind)."""
    return sha(f"whynow-item:{key}:{ply}:{kind}")


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"

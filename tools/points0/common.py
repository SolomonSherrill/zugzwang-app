"""POINTS-0's shared paths and settings (COACH.md "POINTS-0", N1, N4). Writes under .work/points0/ only. No engine."""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("POINTS0_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "points0"
COPY = DATA / "copy.db"                  # N1: a backup-API copy of the newest backup; never the live database
BACKUP = Path.home() / ".zugzwang" / "backups" / "zugzwang-20261202-231815-app-weekly.db"
MAIA = (MAIN / ".work" / "level1" / "maia_rows.jsonl.gz", MAIN / ".work" / "level1" / "maia_rows_other.jsonl.gz")
MOVES = DATA / "moves.jsonl.gz"           # every move of his, with every cut's category (B)
GAMES = DATA / "games.jsonl.gz"           # every game of the population, with its per-game facts
SCRATCH = ROOT / "review" / "scratch" / "points0"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
SEED = 20261209                           # N4
N_BOOT = 1000                             # N4
WORKERS = 2                               # pure Python over stored rows (no engine): two processes beside BRIL-4 and UX-1


def half(key: str) -> int:
    """N4: the coach's half_of: 0 = half A, 1 = half B."""
    from zugzwang.core.coach import half_of
    return half_of(key)


def read_order(key: str, ply: int) -> str:
    """N9: sha1("points0-read:" + platform key + ":" + ply)."""
    return hashlib.sha1(f"points0-read:{key}:{ply}".encode()).hexdigest()


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"

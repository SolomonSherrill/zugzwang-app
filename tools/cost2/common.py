"""COST-2's shared paths and settings (EXPLANATIONS.md "COST-2", Q1 and Q15). Writes under .work/cost2/ only."""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cost1.common import half  # noqa: E402,F401  (Q1: COST-1's halves, sha1("cost1:" + platform game id))

MAIN = Path(os.environ.get("COST2_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "cost2"
COPY = DATA / "copy.db"                  # a backup-API copy of the newest backup (Q1); never the live database
SCRATCH = ROOT / "review" / "scratch" / "cost2"
COST1_SCRATCH = ROOT / "review" / "scratch" / "cost1"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
WORKERS = 5                              # half of the Mac's 10 cores (Q15)


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def item_order(key: str, ply: int, kind: str) -> str:
    """Q13: the items' order, sha1("cost2-item:" + game id + ply + kind)."""
    return sha(f"cost2-item:{key}:{ply}:{kind}")


def cost1_games() -> set[str]:
    """Q1: the games COST-1's markers (R1, R2) and his COST-1 read drew from: never drawn again."""
    out = set()
    for name in ("marks.set.txt", "marks2.set.txt", "read.set.txt"):
        for line in (COST1_SCRATCH / name).read_text().splitlines():
            m = re.match(r"^\S+ (\S+) ply \d+ ", line)
            if m and not line.startswith("#"):
                out.add(m.group(1))
    return out


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"

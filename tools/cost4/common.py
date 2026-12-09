"""COST-4's shared paths and settings (EXPLANATIONS.md "COST-4", V1 and V9). Writes under .work/cost4/ only."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cost1.common import half  # noqa: E402,F401  (V1: COST-1's halves, sha1("cost1:" + platform game id))

MAIN = Path(os.environ.get("COST4_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "cost4"
COPY = DATA / "copy.db"                  # V1: a backup-API copy of the newest verified backup; never the live database
ITEMS2 = MAIN / ".work" / "cost2" / "items2.jsonl"   # COST-2's items (V1: the copy's digest is COST-2's)
ITEMS4 = DATA / "items4.jsonl"
SCRATCH = ROOT / "review" / "scratch" / "cost4"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
WORKERS = 2                              # V9: a quarter of the Mac's 10 cores


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def item_order(key: str, ply: int, kind: str) -> str:
    """V6: the items' order, sha1("cost4-item:" + game id + ply + set)."""
    return sha(f"cost4-item:{key}:{ply}:{kind}")


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"


def items(path: Path = ITEMS4):
    with open(path) as f:
        for line in f:
            yield json.loads(line)


_SET = re.compile(r"^\S+ (\S+) ply \d+ ")


def seen_games() -> set[str]:
    """V6 and V8: every game a COST-1, COST-2, COST-3 or COST-4 marker item, read card or checker item came from: never drawn again."""
    out: set[str] = set()
    files = [ROOT / "review" / "scratch" / "cost1" / n for n in ("marks.set.txt", "marks2.set.txt", "read.set.txt")]
    files += [ROOT / "review" / "scratch" / "cost2" / n for n in ("marks.set.txt", "marks2.set.txt", "read.set.txt")]
    files += [ROOT / "review" / "scratch" / "cost3" / n for n in ("d_changed.out", "d2_changed.out")]
    files += sorted(SCRATCH.glob("*.set.txt"))
    for p in files:
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            if line.startswith("#"):
                continue
            m = _SET.match(line)
            if m:
                out.add(m.group(1))
    return out

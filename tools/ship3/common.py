"""SHIP-3's shared paths: CHAIN-1's tools on this run's own folder and games (EXPLANATIONS.md "SHIP-3", V3, V4)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.chain1 import common as K  # noqa: E402

XP = K.XP
DATA = XP / "SHIP-3"
SCRATCH = ROOT / "review" / "scratch" / "ship3"
MARKS = DATA / "marks"
DRAWN = XP / "drawn" / "SHIP-3.txt"
LOCK = K.C.MAIN / ".work" / "locks" / "gate"
MONTH = "2026-06"
DUMP = DATA / "dl" / f"li_{MONTH}.prefix.zst"
FRESH = DATA / f"fresh_{MONTH}.jsonl"
GAMES = DATA / "lichess_jun_analysed.jsonl"

# CHAIN-1's study, judge and markers' tools, on this run's files
CHAIN1_DATA = K.DATA
K.DATA, K.SCRATCH, K.MARKS = DATA, SCRATCH, MARKS
K.GAMES = {**K.GAMES, "jun": GAMES}


def rows(p) -> list[dict]:
    return [json.loads(x) for x in open(p) if x.endswith("\n")] if Path(p).exists() else []


def wait_for_gate() -> None:
    """No engine of this run's beside a gate or a timing (the prompt's "Data and safety")."""
    while LOCK.exists():
        time.sleep(5)


def pid(what: str, n: int) -> None:
    with open(DATA / "pids.txt", "a") as f:
        f.write(f"{time.strftime('%F %T')} {what} {n}\n")

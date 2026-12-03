"""EFFECTS-1's shared paths and helpers (EVAL.md "EFFECTS-1"). Reads EVAL-0's data and code read only; writes under .work/effects1/."""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("EFFECTS1_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "effects1"
EVAL0 = MAIN / ".work" / "eval0"
COPY = EVAL0 / "copy.db"                 # EVAL-0's backup-API copy of the newest backup (2026-12-02); never the live database
LICHESS = MAIN / ".work" / "why0" / "lichess_analysed.jsonl"
SCRATCH = ROOT / "review" / "scratch" / "effects1"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
WORKERS = 5                              # half of the Mac's 10 cores
TAU = 0.05                               # EVAL-0's noise, chosen on its half A


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"

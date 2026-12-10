"""SKILLS-0's shared paths and settings (COACH.md "SKILLS-0", S1, S2). Writes under .work/skills0/ only."""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("SKILLS0_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "skills0"
COPY = DATA / "copy.db"                  # S1: a backup-API copy of the newest backup; never the live database
MAIA_DIR = DATA / "data"                 # S1: ZUGZWANG_DATA_DIR holding maia/maia3-23m.npz, downloaded fresh
BACKUP = Path.home() / ".zugzwang" / "backups" / "zugzwang-20261202-231815-app-weekly.db"
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
SCRATCH = Path(os.environ.get("SKILLS0_SCRATCH", str(ROOT / "review" / "scratch" / "skills0")))   # a checker points it at $TMPDIR
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
PIDS = DATA / "pids.txt"
SEED = 20261209                          # S2, S7.6
N_BOOT = 1000
COSTLY = 0.10                            # S2


def half(key: str) -> int:
    """S2: the coach's half_of: 0 = half A, 1 = half B."""
    from zugzwang.core.coach import half_of
    return half_of(key)


def order(tag: str, *parts) -> str:
    """S7.2, S8, S11: sha1("skills0-<tag>:" + parts joined by ":")."""
    return hashlib.sha1(("skills0-" + tag + ":" + ":".join(str(p) for p in parts)).encode()).hexdigest()


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"


def record_pid(what: str, pid: int) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    with open(PIDS, "a") as f:
        f.write(f"{pid} {what}\n")

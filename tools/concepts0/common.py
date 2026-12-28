"""CONCEPTS-0's shared paths, seeds and halves (EXPLANATIONS.md "CONCEPTS-0"). Writes under .work/xp/CONCEPTS-0/ and the run's scratch only."""
from __future__ import annotations

import hashlib
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("CONCEPTS0_MAIN", str(Path.home() / "zugzwang")))
COPY = MAIN / ".work" / "xp" / "copy.db"          # the shared copy: read only, never written
DATA = MAIN / ".work" / "xp" / "CONCEPTS-0"
SCRATCH = ROOT / "review" / "scratch" / "concepts0"
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
DUMPS = {m: Path.home() / "chess-data" / f"lichess_db_standard_rated_{m}.pgn.zst" for m in ("2026-08", "2026-09")}
SEED = 20261225
N_BOOT = 1000
WORKERS = 3


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def digest(s: str) -> bytes:
    return hashlib.sha1(s.encode()).digest()


def half(key: str) -> int:
    """The coach's half_of: 0 = half A (choose), 1 = half B (judge)."""
    from zugzwang.core.coach import half_of
    return half_of(key)


def refuse_live(path: Path) -> None:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {k / n if n else 0:.3f} [{lo:.3f}, {hi:.3f}]"

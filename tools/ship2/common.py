"""SHIP-2's shared paths and what earlier rounds saw (EXPLANATIONS.md "SHIP-2", S12)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.xfix2 import common as X  # noqa: E402

C = X.C
DATA = C.MAIN / ".work" / "xp" / "SHIP-2"
MARKS = DATA / "marks"
SCRATCH = ROOT / "review" / "scratch" / "ship2"


def rows(*names: str) -> list[dict]:
    return [json.loads(x) for n in names for x in open(DATA / f"{n}.jsonl")]


def order(*k) -> str:
    return X.order("ship2", *k)

"""EFFECTS-2's shared paths (EVAL.md "EFFECTS-2"). Reads EVAL-0's and EFFECTS-1's data read only; writes under .work/effects2/."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.effects1 import common as E1  # noqa: E402

MAIN = E1.MAIN
DATA = MAIN / ".work" / "effects2"
SCRATCH = ROOT / "review" / "scratch" / "effects2"
WORKERS = 5                              # half of the Mac's 10 cores
sha = E1.sha
load_avg = E1.load_avg
refuse_live = E1.refuse_live
COPY = E1.COPY

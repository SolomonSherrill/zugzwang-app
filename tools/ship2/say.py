"""SHIP-2 B, E: what the card says by this checkout's code on every error, as tools/xfix2/say.py reads it, its rows in this run's folder. No engine.

    python tools/ship2/say.py NAME [--half A|B] [--workers 6] [--limit N]      # .work/xp/SHIP-2/NAME.jsonl
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.ship2 import common as S2  # noqa: E402
from tools.xfix2 import say  # noqa: E402

if __name__ == "__main__":
    S2.DATA.mkdir(parents=True, exist_ok=True)
    say.X.DATA = S2.DATA            # where main() writes; what it reads (old2.pkl) was fixed at import
    raise SystemExit(say.main())

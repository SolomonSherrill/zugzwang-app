"""COST-2 Q15: the depth-18 end reads COST-1 made (.work/cost1/items3.jsonl), by end position, side to move's view, for run.py's
cache (a read depends on the line's last position only: COST-1's decided 14). No engine.

    python tools/cost2/seed.py      # writes .work/cost2/end18_seed.json
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost2 import common as C  # noqa: E402

SRC = C.MAIN / ".work" / "cost1" / "items3.jsonl"


def main() -> int:
    out: dict = {}
    n = 0
    with open(SRC) as f:
        for line in f:
            it = json.loads(line)
            for lj in it["lines"].values():
                e = lj["end"]
                if e.get("how") != "search" or e.get("sc") is None:
                    continue
                b = chess.Board(lj["root"])
                for u in lj["ucis"]:
                    b.push_uci(u)
                x = lj["x"] == "white"
                v = e["sc"] if b.turn == x else -e["sc"]
                out[b.fen()] = [None, 1 if v > 0 else -1] if abs(v) >= 1e8 else [round(v * 100), None]
                n += 1
    C.DATA.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(C.DATA / "end18_seed.json", "w"))
    print(f"# COST-2 seed.py: {n} stored depth-18 reads, {len(out)} end positions")
    return 0


if __name__ == "__main__":
    sys.exit(main())

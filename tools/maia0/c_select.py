"""MAIA-0 C: which half-B games and plies form each cell (MAIA.md "C. Human-likeness"). No engine, no Maia.

    python tools/maia0/c_select.py <li.jsonl> <out_games.jsonl> [per_cell=300] [sf_per_cell=100]

Cells: speed (bullet, blitz, rapid, classical) x the mover's 200-point band. For each cell, half-B games of the "all"
sample in hash order (common.hash_order) until per_cell games have contributed the mover's plies in that band. A game
can serve two cells (one per side). Its first sf_per_cell games per cell also get the Stockfish baselines. Writes the
selected games with, per side, the cell it serves and whether it is in the Stockfish subset; prints games per cell.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import BANDS, band200, hash_order  # noqa: E402

SPEEDS = ["bullet", "blitz", "rapid", "classical"]


def main() -> int:
    src, out = sys.argv[1], sys.argv[2]
    per_cell = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    sf_n = int(sys.argv[4]) if len(sys.argv) > 4 else 100
    games = []
    with open(src) as f:
        for line in f:
            g = json.loads(line)
            if g["all"] and g["half"] == 1:
                games.append(g)
    games.sort(key=lambda g: hash_order(g["id"]))
    count: Counter = Counter()
    chosen: dict[str, dict] = {}
    for g in games:
        for side, r in (("w", g["we"]), ("b", g["be"])):
            cell = (g["speed"], band200(r))
            if count[cell] < per_cell:
                rec = chosen.setdefault(g["id"], {**g, "cells": {}})
                rec["cells"][side] = {"speed": cell[0], "band": cell[1], "sf": count[cell] < sf_n}
                count[cell] += 1
    with open(out, "w") as fo:
        for g in chosen.values():
            fo.write(json.dumps(g, separators=(",", ":")) + "\n")
    print(f"{src}: {len(games):,} half-B games of the all-sample; {len(chosen):,} selected for "
          f"{sum(count.values()):,} (game, side) cell slots, at most {per_cell} per cell ({sf_n} with Stockfish)")
    table = defaultdict(dict)
    for (s, b), n in count.items():
        table[s][b] = n
    print("speed      " + " ".join(f"{b:>9}" for b in BANDS))
    for s in SPEEDS:
        print(f"{s:<10} " + " ".join(f"{table[s].get(b, 0):>9}" for b in BANDS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

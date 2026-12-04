"""COST-1 C: record the items of named plies of one game, as run.py makes them, for the tests (EXPLANATIONS.md "COST-1", C).

    python tools/cost1/cases.py <platform game id> <ply> [<ply> ...] > tests/fixtures/cost1_cases.json

Stockfish 18, one process (its process ID appended to .work/cost1/pids.txt). The fixture holds positions and lines from his games:
it is not published (release/export_public.py EXCLUDED).
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost1 import common as C  # noqa: E402
from tools.cost1 import run as RUN  # noqa: E402


def main() -> int:
    from tools.why0 import common as W
    key, plies = sys.argv[1], {int(p) for p in sys.argv[2:]}
    C.refuse_live(C.COPY)
    rows = [r for r in W.owner_runs(C.COPY) if str(r[2]) == key]
    if not rows:
        sys.exit(f"no run for {key}")
    RUN._init()
    searched: dict = {}
    real = RUN._SEARCH

    def keep(board):
        cp, mate = real(board)
        searched[board.fen()] = [cp, mate]
        return cp, mate
    RUN._SEARCH = keep
    items = [it for it in RUN.game_items(rows[0]) if it["ply"] in plies]
    RUN._ENGINE.quit()
    ends = set()
    for it in items:
        for ln in it["lines"].values():
            import chess
            b = chess.Board(ln["root"])
            for u in ln["ucis"]:
                b.push_uci(u)
            ends.add(b.fen())
    json.dump({"items": items, "end_searches": {k: v for k, v in searched.items() if k in ends}}, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())

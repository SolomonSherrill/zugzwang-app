"""COST-6 D (Z5): what wins the material on half A's "material by no named tactic" moves: 60 for a fresh reader to name. No engine.

    python tools/cost6/kinds.py        # .work/xp/COST-6/marks/kinds.md; review/scratch/cost6/kinds.set.txt
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost5.marks import neg, sans  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6.control import _num, boards, one_per_game  # noqa: E402

QUIET = "material by no named tactic"


def block(n: int, x: dict) -> str:
    from zugzwang.core.cost import allowed as A
    from zugzwang.core.cost import events1 as EV1
    b0, u, b1, _r = boards(x)
    line = EV1.make_line(b1.fen(), x["after"], b1.turn)
    led = A.ledger(x, line)
    words = "a pawn promotes in it" if led is None else f"they take {' '.join(led[0]) or 'nothing'}, you take {' '.join(led[1]) or 'nothing'} (like cancelled for like)"
    return "\n".join([f"## Item {n}", "", f"He plays {'White' if b0.turn else 'Black'}. His move: {_num(b0, u)} (his score {neg(x['score_before'])} before it, {neg(x['score_after'])} after it).",
                      "", f"The board before his move: {b0.fen()}", "", "```", str(b0), "```", "", f"The engine's best line after his move: {_num(b0, u)}, then {sans(b1.fen(), x['after'], 14)}", "",
                      f"The material over the line: {words}.", "", f"The engine's best line had he played its best move: {sans(b0.fen(), x['pv'])}", ""])


def main() -> int:
    gone = C.seen()
    pool = [x for x in C.rows(C.DATA / "his.A.items.jsonl") if x["r"].get("quiet") == QUIET and (x["key"], x["ply"]) not in gone]
    pool.sort(key=lambda x: C.sha(f"cost6-d:{x['key']}:{x['ply']}"))
    xs = one_per_game(pool, 60)
    (C.MARKS / "kinds.md").write_text("\n".join(block(i, x) for i, x in enumerate(xs, 1)))
    (C.SCRATCH / "kinds.set.txt").write_text("# COST-6 D: half A, the 60 a fresh reader named (n, platform game id, ply)\n" + "\n".join(f"{i} {x['key']} ply {x['ply']}" for i, x in enumerate(xs, 1)) + "\n")
    print(f"kinds: {len(pool)} moves, {len(xs)} drawn, {C.now()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

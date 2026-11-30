"""POS-2 C: the owner's read of the plan lines, review/reads/POS-2-plans.md (POSITIONAL.md "POS-2", C). No engine.

    python tools/pos2/plans_read.py <plans.tsv> <out.md>

20 of the copy's plan lines (tools/pos2/plans_measure.py's <prefix>.plans.tsv, POS_PLANS on there only) drawn with seed
20261130, one per game: the position link, the card's sentence, the plan line, the line it rests on with its depth, and an
empty verdict column.
"""
from __future__ import annotations

import random
import sys

import chess


def main() -> int:
    src, out = sys.argv[1:3]
    rows = [x.rstrip("\n").split("\t") for x in open(src)][1:]
    rng = random.Random(20261130)
    rng.shuffle(rows)
    seen, pick = set(), []
    for r in rows:
        if r[0] in seen:
            continue
        seen.add(r[0])
        pick.append(r)
        if len(pick) == 20:
            break
    pick.sort(key=lambda r: (r[0], int(r[1])))
    md = ["# POS-2 — the engine's plans on Review's card, for the owner (2026-11-30)", "",
          "**For the owner; the plan line is behind the switch `POS_PLANS`, off. It ships only after this read.** Twenty plan "
          "lines from your games (seed 20261130, one per game), as Review's card would show them under its sentence with the "
          "switch on. Each is drawn from the move's stored engine line (the best line from the position before the move, the "
          "run's depth) and the board: the feature holds on that board, and the line's move does what the sentence says. "
          "Only features that passed every step of the study on a fresh sample of Lichess games are used.", "",
          "**The question:** is the plan line true, and useful beside the card's sentence? Write \"ok\", or what is off, in the "
          "last column.", "",
          "| # | position | the card's sentence | the plan line | the line it rests on | your read |",
          "|---|---|---|---|---|---|"]
    for n, r in enumerate(pick, 1):
        key, ply, rule, target, line, depth, plan, sent, fen = r[:9]
        b = chess.Board(fen)
        move = f"{b.fullmove_number}{'.' if b.turn == chess.WHITE else '…'}"
        md.append(f"| P{n} | [{key} at ply {ply}](https://www.chess.com/game/live/{key}) (before move {move}) | {sent} | "
                  f"{plan} | {line} (depth {depth}) | |")
    md += ["", "Ply 0 is White's first move; the position is the one before that ply. The line is written from that position."]
    open(out, "w").write("\n".join(md) + "\n")
    print(f"{len(pick)} plan lines -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

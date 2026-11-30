"""POS-1 B3: the owner's read (review/reads/POS-1-features.md): a seeded 20 across the fuzzy features. No engine.

    python tools/pos1/owner_read.py <l1_items_round1.tsv> <l1_marks_round1.tsv> <out.md>

7 weak squares, 7 bad bishops, 6 restricted pieces, drawn (seed 20261130) from the round-1 L1 items, each with its Lichess
link at the position, the feature in plain words, what it names, the marker's verdict and an empty column for the owner.
"""
from __future__ import annotations

import random
import sys

import chess

PLAIN = {
    "weak_square": ("weak square", "a square in that side's half (its 3rd or 4th rank, files b to g) that none of its pawns "
                    "can ever guard again, and that the opponent already attacks"),
    "bad_bishop": ("bad bishop", "a bishop whose own side has at least 3 pawns on the bishop's square colour, at least 2 of "
                   "them blocked, and no fewer pawns on that colour than on the other"),
    "restricted_piece": ("restricted piece", "a knight, bishop, rook or queen, off its starting square, with at most one "
                         "move to a square where no pawn, and no cheaper enemy piece, can take it"),
}
TAKE = {"weak_square": 7, "bad_bishop": 7, "restricted_piece": 6}
TICK = chr(96)


def main() -> int:
    items_p, marks_p, out = sys.argv[1:4]
    rows = [line.rstrip("\n").split("\t") for line in open(items_p)][1:]
    marks = {p[0]: p for p in (line.rstrip("\n").split("\t") for line in open(marks_p))}
    rng = random.Random(20261130)
    picked = []
    for f, k in TAKE.items():
        pool = [r for r in rows if r[1] == f]
        picked += rng.sample(pool, k)
    lines = ["# POS-1 — the fuzzy features, for the owner (2026-11-30)", "",
             "**For the owner; it blocks nothing.** Twenty positions from Lichess games (half B of the study's sample, seed "
             "20261130), where one of the three \"fuzzy\" features fired: what POS-1 calls a weak square, a bad bishop or "
             "a restricted piece. An independent marker checked each against the feature's written definition (the "
             "\"marker\" column). The question for you is different: **is it the thing a chess player means by that "
             "name?** Please write \"ok\", or what is off, in the last column. Your answers decide whether a definition "
             "is tightened before any later run (POS-2, EXPLAIN-2) could lean on it.", "",
             "What each feature means here:", ""]
    for f, (name, txt) in PLAIN.items():
        lines.append(f"- **{name}**: {txt}.")
    lines += ["", "The link opens the game at the position (before the move numbered there).", "",
              "| # | position | to move | feature | side | what it names | marker | your read |",
              "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(picked, 1):
        item, f, key, ply, side, fen, claim = r
        b = chess.Board(fen)
        names = claim.split(": ", 1)[1]
        m = marks.get(item, ["", "?", "", ""])
        lines.append(f"| P{i} | [{key} at ply {ply}](https://lichess.org/{key}#{ply}) | {'White' if b.turn else 'Black'} | "
                     f"{PLAIN[f][0]} | {side} | {names} | {m[1]} | |")
    lines += ["", "Keys: Lichess game id + ply (the position before that ply; ply 0 is White's first move). Items from "
              + TICK + "review/scratch/pos1/l1_items_round1.tsv" + TICK + "."]
    open(out, "w").write("\n".join(lines) + "\n")
    print(f"{len(picked)} rows -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

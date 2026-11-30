"""POS-2 B: a blind marker's dossier from an examples TSV (tools/pos2/l4_tight.py --examples): the items in a seeded
shuffled order, renumbered, with the feature's name and never the candidate's; the key that maps the items back is
written beside it for the scoring only (the marker is not given it).

    python tools/pos2/dossier.py <examples.tsv> <out prefix> [--parts N] [--seed S] [--prefix M]

Writes <out prefix>.part<i>.txt (the board, the pieces, the board evidence, the engine evidence, the sentence) and
<out prefix>.key.tsv (item, original item, candidate, key, ply).
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.pos1.l1_sample import board_text, pieces_text  # noqa: E402
from zugzwang.positional import tight as T  # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    opts = {"--parts": "1", "--seed": "20261130", "--prefix": "M"}
    for flag in list(opts):
        if flag in args:
            i = args.index(flag)
            opts[flag] = args[i + 1]
            del args[i:i + 2]
    src, out = args
    rows = [line.rstrip("\n").split("\t") for line in open(src)][1:]
    rng = random.Random(int(opts["--seed"]))
    rng.shuffle(rows)
    parts = int(opts["--parts"])
    per = -(-len(rows) // parts)
    with open(out + ".key.tsv", "w") as fk:
        fk.write("item\toriginal\tcand\tkey\tply\n")
        for p in range(parts):
            chunk = rows[p * per:(p + 1) * per]
            with open(f"{out}.part{p + 1}.txt", "w") as fo:
                fo.write("# The items\n")
                for j, (orig, cand, key, ply, fen, board, engine, sentence) in enumerate(chunk, p * per + 1):
                    item = f"{opts['--prefix']}{j}"
                    fk.write(f"{item}\t{orig}\t{cand}\t{key}\t{ply}\n")
                    b = chess.Board(fen)
                    feat = T.FEATURE_OF.get(cand, cand).replace("_", " ")
                    fo.write(f"\n## {item} — {feat}\nposition: {'White' if b.turn else 'Black'} to move\n"
                             f"FEN: {fen}\n{board_text(b)}\n{pieces_text(b)}\nboard evidence: {board}\n"
                             f"engine evidence: the engine's best line for the side to move, {engine}\n"
                             f"sentence: {sentence}\n")
    print(f"{len(rows)} items in {parts} parts -> {out}.part*.txt; key {out}.key.tsv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

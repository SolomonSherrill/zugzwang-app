"""POS-1 D: the L5 marker's dossier from l5_examples.tsv (board, pieces, the board evidence, the line, the sentence).

    python tools/pos1/l5_dossier.py <l5_examples.tsv> <out.txt>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.pos1.l1_sample import board_text, pieces_text  # noqa: E402


def main() -> int:
    src, out = sys.argv[1:3]
    rows = [line.rstrip("\n").split("\t") for line in open(src)][1:]
    with open(out, "w") as fo:
        fo.write("# POS-1 L5 check: the items\n")
        for item, feature, key, ply, fen, board, engine, sentence in rows:
            b = chess.Board(fen)
            fo.write(f"\n## {item} — {feature}\nposition: before ply {ply} ({'White' if b.turn else 'Black'} to move)\n"
                     f"FEN: {fen}\n{board_text(b)}\n{pieces_text(b)}\nboard evidence: {board}\n"
                     f"engine evidence: the stored best line for the side to move, {engine}\nsentence: {sentence}\n")
    print(f"{len(rows)} items -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

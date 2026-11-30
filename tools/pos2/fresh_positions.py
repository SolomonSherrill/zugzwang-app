"""POS-2 B: one position per fresh-B game (POSITIONAL.md "POS-2"). No engine.

    python tools/pos2/fresh_positions.py <fresh_2026-08.jsonl> <fresh_2026-09.jsonl> <out.jsonl> [--n 20000]

For every game of fresh B (half 1), one ply t drawn uniformly from 8 .. len - 1 by sha1("pos2-ply:" + id); the position
before ply t (ply 0 = White's first move), skipped when the game is over there. Then <n> of those games drawn with seed
20261130 (all of them if fewer). Writes key, ply, fen, Lichess's eval of that position (the comment after ply t - 1, pawns
from White's side or "#n") and the mover's rating, one JSON object a line, in key order.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys

import chess


def main() -> int:
    args = sys.argv[1:]
    n = 20000
    if "--n" in args:
        i = args.index("--n")
        n = int(args[i + 1])
        del args[i:i + 2]
    *srcs, out = args
    rows = []
    games = 0
    for src in srcs:
        with open(src) as f:
            for raw in f:
                g = json.loads(raw)
                if g["half"] != 1:
                    continue
                games += 1
                sans = g["san"]
                if len(sans) < 10:
                    continue
                h = int.from_bytes(hashlib.sha1(("pos2-ply:" + g["id"]).encode()).digest()[:4], "big")
                t = 8 + h % (len(sans) - 8)
                b = chess.Board()
                try:
                    for s in sans[:t]:
                        b.push_san(s)
                except ValueError:
                    continue
                if b.is_game_over():
                    continue
                rows.append({"key": g["id"], "ply": t, "fen": b.fen(), "ev": g["ev"][t - 1],
                             "elo": g["we"] if b.turn == chess.WHITE else g["be"]})
    rng = random.Random(20261130)
    pick = rows if len(rows) <= n else rng.sample(rows, n)
    pick.sort(key=lambda r: r["key"])
    with open(out, "w") as fo:
        for r in pick:
            fo.write(json.dumps(r, separators=(",", ":")) + "\n")
    print(f"fresh B: {games:,} games, {len(rows):,} with a position; {len(pick):,} drawn (seed 20261130) -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

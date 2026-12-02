"""MAIA-1B: the positions the speed runs draw (review/scratch/maia1/speed_set.set.txt: JSON lines, named .set.txt because
review/scratch's *.jsonl are not committed), from MAIA-0 F's 1,000.

    .work/maia0/venv/bin/python tools/maia1/speed_set.py <c_games.jsonl> <positions.pt> <out.jsonl>

One line per position, in positions.pt's order (MAIA-0 F's hash order), the first 500: the Lichess game id and ply (the
measurement house rule), the moves before it (UCI) and the two players' ratings. Then, for the batches, the first eight
of those games with at least 64 moves, whole ("batch": true). Private (review/), read by tools/maia1/speed.py here and on
the CI of the private repository.
"""
from __future__ import annotations

import json
import sys

import chess
import torch


def main() -> None:
    games_path, ppath, out = sys.argv[1:4]
    P = torch.load(ppath, weights_only=False)
    keys = P["keys"][:500]
    want = {g for g, _ in keys}
    games = {}
    for line in open(games_path):
        g = json.loads(line)
        if g["id"] in want and g["half"] == 1:
            b = chess.Board()
            mv = []
            for s in g["san"]:
                m = b.parse_san(s)
                mv.append(m.uci())
                b.push(m)
            games[g["id"]] = (mv, g["we"], g["be"])
    with open(out, "w") as f:
        for gid, ply in keys:
            mv, we, be = games[gid]
            f.write(json.dumps({"game": f"lichess {gid}", "ply": ply, "moves": mv[:ply], "white_elo": we,
                                "black_elo": be}) + "\n")
        n = 0
        for gid, _ in keys:
            mv, we, be = games[gid]
            if len(mv) >= 64 and n < 8:
                f.write(json.dumps({"game": f"lichess {gid}", "batch": True, "moves": mv, "white_elo": we,
                                    "black_elo": be}) + "\n")
                n += 1
                games[gid] = ([], we, be)          # each game once


if __name__ == "__main__":
    main()

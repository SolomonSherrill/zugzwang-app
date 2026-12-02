"""MAIA-1B D: zugzwang/maia/ from a game's moves, against Maia-3 and PyTorch, on MAIA-0 F's 1,000 positions.

    .work/maia0/venv/bin/python tools/maia1/check_encode.py <c_games.jsonl> <positions.pt> <npz_dir> [sizes...]

Runs in Maia's own environment. Each of the 1,000 positions (keys in positions.pt: Lichess game id and ply; the set is
review/scratch/maia1/c_positions.set.txt) is rebuilt from its game's moves (c_games.jsonl, MAIA-0 C's games). Checked:
- the encoding: zugzwang.maia.encode's input for the position (planes of it and up to seven before it, padded with the
  start) equals Maia-3's (`maia3.dataset`, the tensors in positions.pt), every value;
- the legal moves: the same set of Maia move indices as Maia-3's (`get_all_possible_moves`, mirrored for black);
- the whole path: zugzwang.maia.runtime.Runtime.predict_sync on the game's moves and the two players' ratings (the side
  to move's as Maia's own), against PyTorch's probabilities from Maia-3's own tensors: the largest difference in any legal
  move's probability and top-move agreement.
One JSON line per size (and one for the encoding).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import chess
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.maia0.maia_infer import Maia  # noqa: E402
from zugzwang.maia import encode  # noqa: E402
from zugzwang.maia.runtime import Runtime  # noqa: E402


def main() -> None:
    games_path, ppath, npz_dir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    sizes = sys.argv[4:] or ["23m", "79m"]
    P = torch.load(ppath, weights_only=False)
    want = {g for g, _ in P["keys"]}
    games = {}
    for line in open(games_path):
        g = json.loads(line)
        if g["id"] in want and g["half"] == 1:
            games[g["id"]] = g
    uci = {}
    for gid, g in games.items():
        b = chess.Board()
        mv = []
        for s in g["san"]:
            m = b.parse_san(s)
            mv.append(m.uci())
            b.push(m)
        uci[gid] = mv
    x_ref = P["x"].numpy()
    enc_eq = 0
    leg_eq = 0
    worst_x = 0.0
    for k, (gid, i) in enumerate(P["keys"]):
        boards = encode.game_positions(None, uci[gid][:i])
        hist = [encode.planes(b) for b in boards[-encode.HISTORY:]]
        x = encode.stack(hist)
        d = float(np.abs(x - x_ref[k, :, :96]).max())
        worst_x = max(worst_x, d)
        enc_eq += d == 0.0
        _, idx = encode.legal(boards[-1])
        leg_eq += sorted(idx.tolist()) == sorted(P["legal"][k])
    print(json.dumps({"check": "encoding", "positions": len(P["keys"]), "input_identical": int(enc_eq),
                      "max_abs_input_diff": worst_x, "legal_sets_identical": int(leg_eq)}), flush=True)
    se, oe = P["se"].long(), P["oe"].long()
    for size in sizes:
        m = Maia(size, "cpu")
        with torch.no_grad():
            ref = torch.cat([m.model(P["x"][s:s + 64], se[s:s + 64], oe[s:s + 64])[0]
                             for s in range(0, len(se), 64)]).numpy()
        rt = Runtime(path_for=lambda _spec, size=size: npz_dir / f"maia3-{size}.npz")
        worst = 0.0
        agree = 0
        for k, (gid, i) in enumerate(P["keys"]):
            g = games[gid]
            row = rt.predict_sync(model=size, moves=uci[gid][:i], white_elo=g["we"], black_elo=g["be"])[0]
            got = dict((u, p) for u, p in row["moves"])
            b = encode.game_positions(None, uci[gid][:i])[-1]
            mv, idx = encode.legal(b)
            z = ref[k, idx].astype(np.float64)
            z = np.exp(z - z.max())
            z /= z.sum()
            worst = max(worst, max(abs(got[mm.uci()] - z[j]) for j, mm in enumerate(mv)))
            agree += row["moves"][0][0] == mv[int(z.argmax())].uci()
        rt.shutdown()
        print(json.dumps({"check": "runtime from moves", "size": size, "positions": len(P["keys"]),
                          "max_abs_prob_diff": worst, "top1_agree_count": int(agree)}), flush=True)


if __name__ == "__main__":
    main()

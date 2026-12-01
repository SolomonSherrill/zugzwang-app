"""MAIA-0 B: does the batch wrapper (tools/maia0/maia_infer.py) give exactly what Maia-3's own UCI engine gives?

    .work/maia0/venv/bin/python tools/maia0/check_infer.py

For each size: the UCI engine's `score_moves` (maia3/uci.py, with --use-uci-history) and the wrapper on the same four
positions of a Ruy Lopez (plies 0, 3, 9, 14), SelfElo 1400, OppoElo 1700: the largest difference in any move's
probability among the engine's top 20. Then the wrapper on the CPU against the GPU (MPS) over the game's 15 positions.
"""
from __future__ import annotations

import sys
from pathlib import Path

import chess
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from maia3.uci import Maia3UCIEngine  # noqa: E402

from tools.maia0.maia_infer import Maia, game_tokens  # noqa: E402

MOVES = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6".split()


def main() -> int:
    ok = True
    for size in ("5m", "23m", "79m"):
        m = Maia(size, "cpu")
        eng = Maia3UCIEngine(m.cfg)
        eng.model = m.model
        eng.cmd_setoption("setoption name SelfElo value 1400")
        eng.cmd_setoption("setoption name OppoElo value 1700")
        eng.multipv = 20
        worst = 0.0
        for n in (0, 3, 9, 14):
            eng.cmd_position("position startpos moves " + " ".join(MOVES[:n]))
            _, top = eng.score_moves()
            mv = [chess.Move.from_uci(u) for u in MOVES[:n]]
            b = chess.Board()
            for x in mv:
                b.push(x)
            d = m.batch([(m.tokens(game_tokens(chess.Board(), mv)), b, 1400, 1700)])[0]
            worst = max(worst, max(abs(d[it["move"].uci()] - it["policy"]) for it in top))
        line = f"{size}: max |UCI engine - wrapper| = {worst:.2e}"
        if torch.backends.mps.is_available():
            g = Maia(size, "mps")
            mv = [chess.Move.from_uci(u) for u in MOVES]
            toks = game_tokens(chess.Board(), mv)
            items, bb = [], chess.Board()
            for i in range(len(mv) + 1):
                items.append((m.tokens(toks[:i + 1]), bb.copy(), 1500, 1500))
                if i < len(mv):
                    bb.push(mv[i])
            dc, dg = m.batch(items), g.batch(items)
            diff = max(abs(dc[k][u] - dg[k][u]) for k in range(len(items)) for u in dc[k])
            top_agree = sum(max(dc[k], key=dc[k].get) == max(dg[k], key=dg[k].get) for k in range(len(items)))
            line += f"; max |CPU - MPS| = {diff:.2e}, top move agrees {top_agree}/{len(items)}"
        print(line)
        ok = ok and worst < 1e-5
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

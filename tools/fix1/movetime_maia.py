"""FIX-1 C3: per position of MAIA-0's held-out Lichess
month (.work/maia0/data/c_games.jsonl, read only), the mover's think time from the clocks, the clock before, the time
control, the move number, Maia-3 23M's top move probability at the players' ratings and its ponder head's output. Runs in
Maia's environment (.work/maia0/venv). Output: JSON lines, one per position.

    MAIA0_WORK=.work/maia0 .work/maia0/venv/bin/python tools/fix1/movetime_maia.py OUT [EVERY]
"""
import json
import os
import sys
import time

import chess
import torch

sys.path.insert(0, os.environ.get("MAIA0_TOOLS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "maia0")))
sys.path.insert(0, os.path.join(os.environ.get("MAIA0_WORK", ".work/maia0"), "src", "maia3"))
from maia_infer import Maia, game_tokens          # noqa: E402

WORK = os.environ.get("MAIA0_WORK", ".work/maia0")
out_path = sys.argv[1]
EVERY = int(sys.argv[2]) if len(sys.argv) > 2 else 1     # every Nth game
torch.set_num_threads(int(os.environ.get("THREADS", "4")))
maia = Maia("23m")
t0 = time.time()
n = 0
with open(os.path.join(WORK, "data", "c_games.jsonl")) as f, open(out_path, "w") as out:
    for gi, line in enumerate(f):
        if gi % EVERY:
            continue
        g = json.loads(line)
        clk = g.get("clk") or []
        if len(clk) != len(g["san"]) or not g.get("tc") or "+" not in g["tc"]:
            continue
        base, inc = (float(x) for x in g["tc"].split("+"))
        b = chess.Board()
        moves = []
        for s in g["san"]:
            m = b.parse_san(s)
            moves.append(m)
            b.push(m)
        toks = game_tokens(chess.Board(), moves)
        items, meta = [], []
        b = chess.Board()
        for i, m in enumerate(moves):
            if i >= 2:
                before = clk[i - 2]
                think = before - clk[i] + inc
                white = b.turn == chess.WHITE
                se, oe = (g["we"], g["be"]) if white else (g["be"], g["we"])
                items.append((maia.tokens(toks[: i + 1]), b.copy(stack=False), se, oe))
                meta.append({"g": g["id"], "half": g.get("half"), "ply": i, "speed": g["speed"], "base": base,
                             "inc": inc, "before": before, "think": think, "elo": se, "opp": oe,
                             "move": m.uci(), "nlegal": b.legal_moves.count()})
            b.push(m)
        for k in range(0, len(items), 256):
            chunk = items[k:k + 256]
            x = torch.stack([it[0] for it in chunk])
            se_t = torch.tensor([int(it[2]) for it in chunk])
            oe_t = torch.tensor([int(it[3]) for it in chunk])
            with torch.no_grad():
                logits, _v, ponder = maia.model(x, se_t, oe_t)
            for j, (_t, board, _s, _o) in enumerate(chunk):
                ms, idx = maia.legal(board)
                p = torch.softmax(logits[j, idx].float(), dim=-1)
                top = float(p.max())
                md = meta[k + j]
                played = next((float(p[q]) for q, mm in enumerate(ms) if mm.uci() == md["move"]), None)
                md.update(top=top, p_played=played, ponder=float(ponder[j]))
                out.write(json.dumps(md) + "\n")
                n += 1
        if gi % 200 == 0:
            print(gi, n, round(time.time() - t0, 1), flush=True)
print("positions", n, "seconds", round(time.time() - t0, 1))

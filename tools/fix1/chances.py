"""FIX-1 C2: how often the coach has a chance to aim at through a mistake Maia rates plausible, and what aiming costs.

On COACH-3 B's positions from the owner's games (the cache .work/coach3: positions.json, maia_23m.json; keyed by platform
game id + ply, the set in review/scratch/coach3/b_positions.set.txt), a deterministic sample (every Nth). For each position and
label: Stockfish 18 (one thread, depth 10, spar.DEPTH) searches its best 8 and every move Maia gives at least CUTOFF; a
**chance move** is one of Maia's (probability >= CUTOFF at the label) that is a mistake (loss > BUDGET, outside the sound
set) and whose line leaves the user a proven forcing win (gate P: coach.proven over the engine's line after it, his side),
tagged with the coach's themes (coach.line_themes). Proven means a mate or a held gain of at least PV_MATERIAL_THETA: an even
trade is never a chance (the trade guard). Writes one JSON line per position: the moves searched with loss, Maia's
probability and the chance themes.

    ZUGZWANG_DB unset (no database). .venv/bin/python tools/fix1/chances.py OUT [EVERY] [SHARD/NSHARDS]
"""
import json
import os
import sys
import time
from pathlib import Path

import chess
import chess.engine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from zugzwang.core import coach as CO                        # noqa: E402
from zugzwang.core import spar as S                          # noqa: E402
from zugzwang.core.engine_locator import find_stockfish      # noqa: E402
from zugzwang.core.pv_reading import read_line               # noqa: E402

CACHE = Path(os.environ.get("COACH3_CACHE", ROOT / ".work" / "coach3"))
LABELS = ("1700", "1900")
out_path = sys.argv[1]
EVERY = int(sys.argv[2]) if len(sys.argv) > 2 else 4
SHARD, NSH = (int(x) for x in (sys.argv[3] if len(sys.argv) > 3 else "0/1").split("/"))

pos = json.loads((CACHE / "positions.json").read_text())["positions"]
maia = json.loads((CACHE / "maia_23m.json").read_text())["res"]
pos = sorted(pos, key=lambda o: (o["key"], o["ply"]))[::EVERY]
pos = pos[SHARD::NSH]
eng = chess.engine.SimpleEngine.popen_uci(str(find_stockfish()))
eng.configure({"Threads": 1, "Hash": 16})
t0 = time.time()
with open(out_path, "w") as out:
    for n, o in enumerate(pos):
        k = f"{o['key']}:{o['ply']}"
        if k not in maia:
            continue
        board = chess.Board(o["fen"])
        probs_by = {lab: dict(maia[k].get(lab, [])) for lab in LABELS}
        union = {}
        for lab in LABELS:
            for m, p in probs_by[lab].items():
                union[m] = max(union.get(m, 0.0), p)
        cands = S.examine(eng, board, union, check=lambda c: False)     # moves and losses only (no checks yet)
        rec = {"key": o["key"], "ply": o["ply"], "coach": o["coach"], "moves": []}
        for c in cands:
            ch = []
            if c.loss > S.BUDGET and union.get(c.move, 0.0) >= S.CUTOFF and c.line:
                after = board.copy()
                after.push(chess.Move.from_uci(c.move))
                lr = read_line(after.fen(), c.line, after.turn, 0)
                if CO.proven(lr):
                    ch = CO.line_themes(after.fen(), CO.trimmed(lr), board.fen(), c.move)
            rec["moves"].append({"m": c.move, "loss": round(c.loss, 5), "p": {lab: round(probs_by[lab].get(c.move, 0.0), 5) for lab in LABELS},
                                 "chance": ch})
        out.write(json.dumps(rec) + "\n")
        if n % 100 == 0:
            print(n, len(pos), round(time.time() - t0, 1), flush=True)
eng.quit()
print("done", len(pos), round(time.time() - t0, 1))

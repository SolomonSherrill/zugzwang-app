"""QUIET-1 Q6: further conditions weighed on rounds A, 1h and 2h together, for the Lichess round. No engine."""
import sys
sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])
import chess
from tools.quiet1 import marks as M, verdict as V, families as F
rows = []
for rnd in ("A", "1h", "2h"):
    key, ans = M.answers(rnd)
    for i, r in key.items():
        if V.verdict(r) == r["fam"]:
            vs = list(ans[i].values())
            rows.append((rnd, r, M.majority(vs, 0), M.majority(vs, 1)))
def show(n, s):
    print(f"{n:52s} n {len(s):3d} true {sum(x[2] for x in s):3d} reason {sum(x[3] for x in s):3d} = {sum(x[3] for x in s)/max(1,len(s)):.2f} | " + " ".join(f"{k} {sum(x[3] for x in s if x[0]==k)}/{sum(x[0]==k for x in s)}" for k in ("A", "1h", "2h")))
share = lambda r: (r["f"]["stop"]["without"] or 0) / r["y"]
def same_place(r):   # the opponent's piece goes to the same square in both lines (its first two moves)
    return bool({r["a"][1][2:4]} & {u[2:4] for u in r["b"][1:4:2]}) and r["a"][1][:2] in {u[:2] for u in r["b"][1:4:2]}
def anyhit(r): d = r["f"]["driven"]; return bool(d) and not d["after_b"]
def wrecks(r):       # P's reply is a capture retaken by a pawn
    b = chess.Board(r["fen"]); b.push_uci(r["b"][0]); m = chess.Move.from_uci(r["b"][1])
    if not b.is_capture(m) or len(r["b"]) < 3: return False
    b.push(m); n = chess.Move.from_uci(r["b"][2]); return b.is_capture(n) and b.piece_type_at(n.from_square) == 1
def later(r): return r["a"][0] in r["b"][2:5:2]
def pknight(r): return chess.Board(r["fen"]).piece_type_at(chess.Move.from_uci(r["b"][0]).from_square)
for fam in V.RULES["speaks"]:
    s = [x for x in rows if x[1]["fam"] == fam]
    show(fam, s)
    for n, g in (("same place in both lines", same_place), ("P lets a piece be hit", anyhit), ("P's reply a capture retaken by a pawn", wrecks), ("B comes later in P's line", later), ("share < .2", lambda r: share(r) < .2),
                 ("share < 0.1", lambda r: share(r) < .1), ("y < .07", lambda r: r["y"] < .07), ("y >= .1", lambda r: r["y"] >= .1), ("P a pawn move", lambda r: pknight(r) == 1), ("P a minor piece", lambda r: pknight(r) in (2, 3)), ("P castles or K/Q/R", lambda r: pknight(r) > 3),
                 ("has a second clause", lambda r: bool(V.also(r, fam) or (fam != "driven" and V.let(r)))), ("opening", lambda r: r["phase"] == "opening")):
        a = [x for x in s if g(x[1])]; b = [x for x in s if not g(x[1])]
        show("   " + n, a); show("      not", b)

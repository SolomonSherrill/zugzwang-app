"""QUIET-1 Q6: tempo and break weighed on every round so far (A, 1h, 2h, 2l) under the Lichess rules, for round 3. No engine."""
import sys
sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])
import chess
from tools.quiet1 import marks as M, verdict as V
rows = []
for rnd in ("A", "1h", "2h", "2l"):
    key, ans = M.answers(rnd)
    for i, r in key.items():
        if V.verdict(r) == r["fam"]:
            vs = list(ans[i].values())
            rows.append((rnd, r, M.majority(vs, 0), M.majority(vs, 1)))
def show(n, s):
    print(f"{n:44s} n {len(s):3d} true {sum(x[2] for x in s):3d} reason {sum(x[3] for x in s):3d} = {sum(x[3] for x in s)/max(1,len(s)):.2f} | " + " ".join(f"{k} {sum(x[3] for x in s if x[0]==k)}/{sum(x[0]==k for x in s)}" for k in ("A", "1h", "2h", "2l")))
def bd(r): return chess.Board(r["fen"])
def pt(r, side="a"): return bd(r).piece_type_at(chess.Move.from_uci(r[side][0]).from_square)
def T(r): return r["f"]["tempo"]["b"]
def direct(r): return bool(set(T(r)["targets"]) & V.targets(bd(r), r["a"][0]))
def qq(r): return pt(r) == 5 and T(r).get("target") == "queen"
def nhit(r):
    b = bd(r); a = V.after(b, r["a"][0]); return sum(a.piece_type_at(s) not in (1, 6) for s in V.targets(b, r["a"][0]))
def home(r):   # the driven piece goes back to its first rank
    u = r["a"][1]; return u[3] == ("1" if bd(r).turn == chess.BLACK else "8")
def later(r): return r["a"][0] in r["b"][2:5:2]
def let(r): return bool(r["f"]["driven"]) and V.let(r) != ""
C = [("direct attack", direct), ("queen hits queen", qq), ("B a pawn", lambda r: pt(r) == 1), ("B a minor", lambda r: pt(r) in (2, 3)), ("B a queen", lambda r: pt(r) == 5), ("B a rook", lambda r: pt(r) == 4),
     ("hits two pieces or more", lambda r: nhit(r) > 1), ("target queen", lambda r: T(r).get("target") == "queen"), ("target knight", lambda r: T(r).get("target") == "knight"), ("target bishop", lambda r: T(r).get("target") == "bishop"),
     ("driven piece to its first rank", home), ("B later in P's line", later), ("P lets a piece be hit", let), ("P a pawn", lambda r: pt(r, "b") == 1), ("P develops or castles", lambda r: bool(r["f"]["develop"]["p"])),
     ("also clause", lambda r: bool(V.also(r, "tempo"))), ("opening", lambda r: r["phase"] == "opening"), ("y >= .1", lambda r: r["y"] >= .1), ("y < .07", lambda r: r["y"] < .07)]
for fam in ("tempo", "break"):
    s = [x for x in rows if x[1]["fam"] == fam]
    show(fam, s)
    for n, g in C:
        if fam == "break" and n in ("direct attack", "queen hits queen", "hits two pieces or more", "driven piece to its first rank") or fam == "break" and n.startswith("target"): continue
        show("   " + n, [x for x in s if g(x[1])]); show("      not", [x for x in s if not g(x[1])])

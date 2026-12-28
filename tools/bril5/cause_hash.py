"""BRIL-5 B, second question: how much of the game's own searching delays the mate. The app's searches of the last k plies before
9. Qd8+ (k = 0: a fresh engine), then the position at MultiPV 3: the first depth from which the mate is line 1's score and stays.
Hash 16 MB (the app's) and 256 MB.   python cause_hash.py"""
from __future__ import annotations

import io

from common import OUT, chess, engine

import chess.pgn

from cause_pgn import PGN, PLY

moves = list(chess.pgn.read_game(io.StringIO(PGN)).mainline_moves())
out = []
eng = engine()
for hash_mb in (16, 256):
    eng.configure({"Hash": hash_mb})
    for k in (0, 1, 2, 3, 4, 6, 8, 12, PLY):
        game, b, d14, first = object(), chess.Board(), None, None
        for i, m in enumerate(moves[:PLY]):
            if i >= PLY - k:
                eng.analyse(b, chess.engine.Limit(depth=14), multipv=3, game=game)
            b.push(m)
            if i >= PLY - k:
                eng.analyse(b, chess.engine.Limit(depth=10), multipv=1, game=game)
        with eng.analysis(b, chess.engine.Limit(depth=22), multipv=3, game=game) as an:
            for info in an:
                if info.get("multipv") == 1 and "score" in info and not info.get("lowerbound") and not info.get("upperbound"):
                    s = info["score"].pov(chess.WHITE)
                    first = (first or info["depth"]) if s.is_mate() and s.mate() > 0 else None
                    if info["depth"] == 14:
                        d14 = str(s)
        out.append(f"hash {hash_mb:>3} MB, the last {k:>2} plies searched first: the mate from depth {first}; at depth 14: {d14}")
        print(out[-1], flush=True)
eng.quit()
(OUT / "cause_hash.out").write_text("\n".join(out) + "\n")

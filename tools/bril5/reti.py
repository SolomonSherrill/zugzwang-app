"""BRIL-5: Reti's 9. Qd8+ under CONFIRMED_BETTER: the depth-14 rows the app stores (cause.out), the depth-22 searches the rule asks for
(cached), the label off and on. One engine, only for a position not in the cache.   python tools/bril5/reti.py -> reti.out"""
import json

from cause_pgn import FEN, PLY
from common import DEEP, OUT, Deep, engine, search
from data import show

from zugzwang.core import classification as K
from zugzwang.core import labelling as L
from zugzwang.core.database import MoveAnalysis

LINES = [(89, None, "d1e1 c8f5 g2g4 f5e6 e1e4 e5d6"), (-95, None, "g1f3 e5d5 d3e2 d5a2 e2e4 c8e6"), (-266, None, "d3e2 e5e7 d1e1 e4d2 e2d2 c8e6")]


def row(ply, fen, uci, lines):
    ls = [{"cp": c, "mate": m, "uci": pv.split(), "san": []} for c, m, pv in lines]
    sec = ls[1] if len(ls) > 1 else None
    return MoveAnalysis(ply=ply, fen_before=fen, played_uci=uci, best_uci=ls[0]["uci"][0], pv_uci=" ".join(ls[0]["uci"]),
                        score_before_cp=ls[0]["cp"], score_before_mate=ls[0]["mate"], score_after_cp=None, score_after_mate=None,
                        second_best_uci=sec["uci"][0] if sec else None, second_best_cp=sec["cp"] if sec else None,
                        second_best_mate=sec["mate"] if sec else None, classification="", is_book=False, lines=ls)


def rows():
    return [row(PLY, FEN, "d3d8", LINES), row(PLY + 1, L._fen_after(FEN, "d3d8"), "e8d8", [(None, -2, "e8d8 d2g5 d8c7 g5d8")])]


def labels(D):
    """(off, on, depth 22 after the move, after the engine's best)"""
    off = L.label_game(rows(), None)[0].classification
    K.CONFIRMED_BETTER = True
    try:
        on = L.label_game(rows(), None, deep=D)[0].classification
    finally:
        K.CONFIRMED_BETTER = False
    got = [D(L._fen_after(FEN, u)) for u in ("d3d8", "d1e1")]
    return off, on, *(L._neg(*g) if g else None for g in got)


if __name__ == "__main__":
    D, eng = Deep(), None
    while True:
        D.asked = []
        off, on, played, best = labels(D)
        if not D.asked:
            break
        eng = eng or engine()
        with DEEP.open("a") as f:
            for fen in dict.fromkeys(D.asked):
                D.cache[fen] = search(eng, fen)
                f.write(json.dumps(D.cache[fen]) + "\n")
    if eng:
        eng.quit()
    s = f"9. Qd8+: off {off}, on {on}; depth 22 after it {show(*played)}, after the engine's best 9. Re1 {show(*best)}; confirmed {L.confirmed_better(played, best)}"
    (OUT / "reti.out").write_text(s + "\n")
    print(s)

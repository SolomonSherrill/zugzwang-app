"""BRIL-5 B (BRILLIANT.md "BRIL-5", Q3): why depth 14 missed Reti's 9. Qd8+ (Vienna 1910).

The engine's raw score lines by depth 1-22 on the position, MultiPV 1 and 3, with the app's settings: from a fresh engine, and as the
app reaches it (the game from move 1, one game identity, each ply's depth-14 MultiPV-3 search and depth-10 after-move search, the analysis
loop's order). Then the stored row the loop itself makes.   python tools/bril5/cause.py"""
from __future__ import annotations

import io

from common import C, OUT, _extract_score, chess, engine

import chess.pgn

from cause_pgn import FEN, PGN, PLY

from zugzwang.core.analysis import analyze_game_plies

lines: list[str] = []


def p(s=""):
    print(s, flush=True)
    lines.append(s)


def fmt(info, turn):
    s = info["score"].pov(turn)
    return f"#{s.mate()}" if s.is_mate() else f"{s.score() / 100:+.2f}"


def by_depth(eng, board, multipv, depth, game):
    rows = {}
    with eng.analysis(board, chess.engine.Limit(depth=depth), multipv=multipv, game=game) as an:
        for info in an:
            if "score" in info and "pv" in info and "depth" in info and not info.get("lowerbound") and not info.get("upperbound"):
                rows.setdefault(info["depth"], {})[info.get("multipv", 1)] = (
                    board.san(info["pv"][0]), fmt(info, board.turn), info.get("seldepth"), info.get("nodes"))
    return rows


def table(title, rows):
    p(f"## {title}")
    for d in sorted(rows):
        r = rows[d]
        p(f"  d{d:>2}  " + "  |  ".join(f"{r[k][0]} {r[k][1]}" for k in sorted(r)) +
          f"   (seldepth {r[min(r)][2]}, nodes {r[max(r)][3]})")
    p()


board = chess.pgn.read_game(io.StringIO(PGN)).board()
moves = list(chess.pgn.read_game(io.StringIO(PGN)).mainline_moves())
for m in moves[:PLY]:
    board.push(m)
assert board.fen() == FEN, board.fen()
eng = engine()
p(f"engine {eng.id.get('name')}; Threads {C.ANALYSIS_THREADS}, Hash {C.ANALYSIS_HASH_MB} MB; the review's depth 14; MultiPV {C.ANALYSIS_MULTIPV}")
p(f"position {FEN} (the game's ply {PLY})")
p()
for mpv in (1, 3):
    table(f"a fresh game, MultiPV {mpv}", by_depth(eng, board, mpv, 22, object()))
for mpv in (1, 3):
    game = object()
    b = chess.Board()
    for i, m in enumerate(moves[:PLY]):
        eng.analyse(b, chess.engine.Limit(depth=14), multipv=3, game=game)
        b.push(m)
        eng.analyse(b, chess.engine.Limit(depth=10), multipv=1, game=game)
    table(f"after the game's own searches, as the app reaches it (its hash kept), MultiPV {mpv}", by_depth(eng, b, mpv, 22, game))
after = board.copy()
after.push(chess.Move.from_uci("d3d8"))
table("after 9. Qd8+ (Black to move; Black's side), a fresh game, MultiPV 1", by_depth(eng, after, 1, 22, object()))
p("## 9. Qd8+ searched alone (searchmoves), a fresh game: White's side")
for d in range(1, 23):
    info = eng.analyse(board, chess.engine.Limit(depth=d), root_moves=[chess.Move.from_uci("d3d8")], game=object())
    p(f"  d{d:>2}  {fmt(info, chess.WHITE)}   (nodes {info.get('nodes')})")
p()
p("## our path: the raw answer of the loop's own search call beside what _extract_score reads and the loop stores")
game = object()
b = chess.Board()
for m in moves[:PLY]:
    eng.analyse(b, chess.engine.Limit(depth=14), multipv=3, game=game)
    b.push(m)
    eng.analyse(b, chess.engine.Limit(depth=10), multipv=1, game=game)
infos = eng.analyse(b, chess.engine.Limit(depth=14), multipv=3, game=game)
for k, info in enumerate(infos, 1):
    p(f"  raw line {k}: depth {info['depth']} {info['score']!r} pv {' '.join(x.uci() for x in info['pv'])}   _extract_score -> {_extract_score(info, b.turn)}")
for ev in analyze_game_plies(eng, PGN, 14):
    if ev[0] == "ply" and ev[1] == PLY:
        ma = ev[3]
        p(f"  stored row: before cp {ma.score_before_cp} mate {ma.score_before_mate}; best {ma.best_uci}; after cp {ma.score_after_cp} mate {ma.score_after_mate}; label {ma.classification}")
        for ln in ma.lines:
            p(f"    line cp {ln['cp']} mate {ln['mate']} {' '.join(ln['san'])}")
eng.quit()
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "cause.out").write_text("\n".join(lines) + "\n")

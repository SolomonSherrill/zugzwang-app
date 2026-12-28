"""BRIL-5 B2 (BRILLIANT.md "BRIL-5", Q4): every gate of `labelling.brilliant_path` on one stored ply, in its order and with its value, all of
them (not only the first that stops it), the depth-22 check of the move and of the best alternative, and BRIL-5's M and X.

    python tools/bril5/gates.py <out file> <platform game id> <ply> [<platform game id> <ply> ...]"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

from common import C, DEEP, OUT, Deep, chess, engine, search
from data import his, line_san, san, show

from zugzwang.core import classification as K
from zugzwang.core import labelling as L
from zugzwang.core.classification import WPL_EXCELLENT, win_prob

out: list[str] = []


def p(s=""):
    print(s, flush=True)
    out.append(s)


def gate(name, ok, value):
    p(f"  {'pass' if ok else 'STOP'}  {name}: {value}")


OUT.mkdir(parents=True, exist_ok=True)
D = Deep()
eng = None


def deep(fen):
    global eng
    got = D(fen)
    if got is not None:
        return got
    eng = eng or engine()
    r = search(eng, fen)
    D.cache[fen] = r
    with DEEP.open("a") as f:
        f.write(json.dumps(r) + "\n")
    return r["cp"], r["mate"]


for ext, ply in zip(sys.argv[2::2], map(int, sys.argv[3::2])):
    run = next(his(ext=ext))
    i = next(k for k, m in enumerate(run.plies) if m.ply == ply)
    ma = run.plies[i]
    board, move = chess.Board(ma.fen_before), chess.Move.from_uci(ma.played_uci)
    rating = run.rating(i)
    a = L.after_score(run.plies, i, run.final)
    wp = win_prob(ma.score_before_cp, ma.score_before_mate)
    relabelled = L.label_game(run.plies, run.final, ratings=run.ratings)[i].classification
    p(f"## {san(ma.fen_before, ma.played_uci)}  (chess.com {ext} ply {ply}; run {run.run_id}, classifier version {run.version})")
    p(f"  {ma.fen_before}")
    p(f"  stored label: {ma.classification}; from the stored row by version {K.CLASSIFIER_VERSION}'s code: {relabelled}; rating {rating}")
    p(f"  stored: before {show(ma.score_before_cp, ma.score_before_mate)}, after {show(a[0], a[1])} ({a[2]}), cost {wp - win_prob(a[0], a[1]):+.4f} win probability")
    for ln in ma.lines:
        p(f"    line {show(ln['cp'], ln['mate'])}  {' '.join(ln['san'][:12])}")
    line = L.nearly_best_line(ma)
    own, others = L._own_and_others(ma)
    gap = None if own is None else win_prob(ma.lines[0].get("cp"), ma.lines[0].get("mate")) - win_prob(own.get("cp"), own.get("mate"))
    gate("B1 nearly best (the stored best, or within 0.02)", line is not None,
         "the stored best" if ma.played_uci == ma.best_uci else f"best is {san(ma.fen_before, ma.best_uci)}; the move's line {gap:+.4f} behind" if gap is not None else "on no stored line")
    mm = L.mate_is_the_move(ma)
    gate("the mate gate (no forced mate already, unless the move is the only mate)", mm or not (ma.score_before_mate or 0) > 0,
         f"before {show(ma.score_before_cp, ma.score_before_mate)}; the move is the only mate: {mm}")
    cs = L.ceiling_score(ma)
    cw = L.bound_win_prob(*cs, rating)
    gate("the ceiling 0.90 on the best other line", mm or cw <= C.BRILLIANT_MAX_WP_BEFORE, f"{show(*cs)} = {cw:.4f}" + (" (not applied)" if mm else ""))
    fw = L.bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating)
    gate("X1b the floor 0.30", fw >= C.BRILLIANT_MIN_WP_BEFORE, f"{fw:.4f}")
    gate("X1c cost at most 0.02", wp - win_prob(a[0], a[1]) <= WPL_EXCELLENT, f"{wp - win_prob(a[0], a[1]):+.4f}")
    gate("B2 more than one legal move", board.legal_moves.count() >= C.BRILLIANT_MIN_LEGAL, board.legal_moves.count())
    gate("D2 not capturing the forker", not L.captures_the_forker(board, move), L.captures_the_forker(board, move))
    net = L.net_on_landing(board, move)
    b3 = net < 0 and L.offers_a_piece(board, move)
    gate("B3 a piece given up on the landing square", b3, f"net {net:+.1f}, a piece: {L.offers_a_piece(board, move)}")
    gate("X1a not immune behind a pin", not L.immune_behind_a_pin(board, move), L.immune_behind_a_pin(board, move))
    use = line or [ma.played_uci, *L.refutation(run.plies, i, run.final)]
    if b3:
        pos = board.copy(stack=False)
        pos.push(move)
        takes = [m for m in pos.legal_moves if m.to_square == move.to_square]
        held = L._holds_after_reply(pos, max(takes, key=lambda m: L.see(pos, m)), 1.0) if takes else None
        gate("B4 taking it fails in two plies", held is None, f"the capture keeps {held}")
        f4b = L.taking_it_fails_in_line(replace(ma, best_uci=ma.played_uci, pv_uci=" ".join(use)))
        gate("B4b taking it fails by force in the move's own line", f4b, line_san(ma.fen_before, use, 8))
        bal, b = [], board.copy()
        start = L._piece_balance(b, board.turn)
        for u in use[:C.BRILLIANT_LINE_DOWN_PLIES]:
            b.push(chess.Move.from_uci(u))
            bal.append(L._piece_balance(b, board.turn) - start)
        gate("BR-F (1) a piece down five plies along the line", L.down_along_line(ma.fen_before, use), f"piece balance after each ply {bal}")
        gate("BR-F (3) no failure shape (X1-X3)", L.failure_shape(board, move) is None, L.failure_shape(board, move))
        gate("BR-F not already lost", L.already_lost(board, move) is None, L.already_lost(board, move))
        gate("BR-H the line declines the piece", L.declines(use, move), f"the reply {san(L._fen_after(ma.fen_before, ma.played_uci), use[1]) if len(use) > 1 else None}")
        p(f"  BRIL-5 X: own line mates: {own is not None and L._mates_for_mover(own)}; goes after the king within five plies: {L.goes_after_king(ma.fen_before, use)}, within three: {L.goes_after_king(ma.fen_before, use, 3)}; down after three plies: {L.down_along_line(ma.fen_before, use, 3)}")
    else:
        p(f"  BRIL-5 M: threatens mate in one: {L.threatens_mate(board, move)}; left hanging: "
          f"{[san(L._fen_after(ma.fen_before, ma.played_uci), m.uci()) for m in L.left_hanging(board, move)]}; "
          f"taking it fails: {[L.taking_fails(ma, m, deep) for m in L.left_hanging(board, move)]}")
    v = L._deep_after(ma, ma.played_uci, deep)
    gate("the depth-22 check of the move (within 0.02 of the stored before-score)", L.eval_holds(ma, v), f"{show(*v)}, {win_prob(*v) - wp:+.4f}")
    alt = ma.best_uci if ma.best_uci != ma.played_uci else ma.second_best_uci
    av = L._deep_after(ma, alt, deep)
    p(f"  depth 22, the best alternative {san(ma.fen_before, alt)}: {show(*av)}; the move is {win_prob(*v) - win_prob(*av):+.4f} win probability against it")
    for m_on, x_on in ((False, False), (True, False), (False, True)):
        C.BRILLIANT_MATE_THREAT, C.BRILLIANT_EXCHANGE_ATTACK = m_on, x_on
        path = L.brilliant_path(ma, a[:2], rating=rating, verify=lambda _m: v,
                                declined=lambda m, caps: {u: list(deep(L._fen_after(m.fen_before, m.played_uci, u))) for u in caps}, deep=deep)
        p(f"  brilliant_path with M {'on' if m_on else 'off'}, X {'on' if x_on else 'off'}: {path}")
    C.BRILLIANT_MATE_THREAT = C.BRILLIANT_EXCHANGE_ATTACK = False
    p()
if eng is not None:
    eng.quit()
Path(sys.argv[1]).write_text("\n".join(out) + "\n")

"""BRIL-4 B (BRILLIANT.md "BRIL-4", P2): one ply's brilliant gates in `labelling.brilliant_path`'s order, each with its verdict, and the
stored scores and lines. From the stored rows only (no engine).

    ZUGZWANG_DB=<copy> ZUGZWANG_DATA_DIR=<tmp> python tools/bril4/diagnose.py <platform game id> <ply> > review/scratch/bril4/diagnose.out
"""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.bril4 import common as CM  # noqa: E402

import chess  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import labelling as L  # noqa: E402
from zugzwang.core.classification import CLASSIFIER_VERSION, WPL_EXCELLENT, win_prob  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402


def pawns(cp, mate, white):
    if mate is not None:
        return f"mate in {abs(mate)} for {'White' if (mate > 0) == white else 'Black'}"
    if cp is None:
        return "unscored"
    return f"{(cp if white else -cp) / 100:+.2f}"


def cp_at(wp: float, k: float) -> float:
    return math.log(wp / (1 - wp)) / k


def main(ext: str, ply: int) -> None:
    db = Database(Path(os.environ["ZUGZWANG_DB"]), read_only=True)
    gid, source, pgn = db._conn.execute("SELECT id, source, pgn FROM games WHERE external_id = ?", (ext,)).fetchone()
    rid, depth = db._conn.execute("SELECT id, depth FROM analysis_runs WHERE game_id = ? AND completed_at IS NOT NULL"
                                  " ORDER BY id DESC LIMIT 1", (gid,)).fetchone()
    final = db._conn.execute("SELECT final_lines_json FROM analysis_runs WHERE id = ?", (rid,)).fetchone()[0]
    final = json.loads(final) if final else None
    plies = db.load_move_analyses(rid)
    ratings = L.game_ratings(source, pgn)
    ma = plies[ply]
    b = chess.Board(ma.fen_before)
    white = b.turn == chess.WHITE
    move = chess.Move.from_uci(ma.played_uci)
    rating = None if ratings is None else ratings[0 if white else 1]
    num = f"{b.fullmove_number}." if white else f"{b.fullmove_number}..."
    labelled = L.label_game(plies, final, ratings=ratings)[ply]
    a_cp, a_mate, a_src = L.after_score(plies, ply, final)
    out = [f"# BRIL-4 B: the diagnosis, {ext} ply {ply} ({num}{b.san(move)}); run {rid} at depth {depth} on the copy; classifier"
           f" version {CLASSIFIER_VERSION} (main's code); scores White's view, in pawns",
           f"fen before: {ma.fen_before}",
           f"label (version {CLASSIFIER_VERSION}, from the stored rows): {labelled.classification}; stored: {ma.classification}",
           f"mover: {'White' if white else 'Black'}, rating {rating} (PGN; BR-A/C's curve)",
           f"score before (line 1): {pawns(ma.score_before_cp, ma.score_before_mate, white)}"
           f" [cp {ma.score_before_cp}, mate {ma.score_before_mate}]",
           f"after-score (depth 14, {a_src}): {pawns(a_cp, a_mate, white) if a_cp is not None or a_mate is not None else 'unscored'}"
           f" [mover's side: cp {a_cp}, mate {a_mate}]",
           f"best move stored: {ma.best_uci}; played: {ma.played_uci}", "", "## the stored lines (multipv, in order)"]
    for k, ln in enumerate(ma.lines or (), 1):
        out.append(f"  line {k}: {pawns(ln.get('cp'), ln.get('mate'), white)} [cp {ln.get('cp')}, mate {ln.get('mate')}]  "
                   f"{CM.san_line(ma.fen_before, ln.get('uci') or [], 99)} ({len(ln.get('uci') or [])} plies, whole)")
    out.append(f"  BR-F verification stored: depth {getattr(ma, 'verify_depth', None)}, cp {getattr(ma, 'verify_cp', None)},"
               f" mate {getattr(ma, 'verify_mate', None)}")
    out.append(f"  BR-H captures stored: {getattr(ma, 'declined_json', None)}")
    out += ["", "## the gates, in brilliant_path's order"]

    def g(name, ok, why):
        out.append(f"  {'PASS' if ok else 'FAIL'}  {name}: {why}")
        return ok

    first_fail = None

    def gate(name, ok, why):
        nonlocal first_fail
        g(name, ok, why)
        if not ok and first_fail is None:
            first_fail = name

    line = L.nearly_best_line(ma)
    gate("B1 nearly best", line is not None, "the stored best" if ma.played_uci == ma.best_uci else f"line {line}")
    gate("B1 the mover has no forced mate already", not (ma.score_before_mate is not None and ma.score_before_mate > 0),
         f"score_before_mate {ma.score_before_mate}")
    wpb = L.bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating)
    k = next((kk for lo, hi, kk in C.BRILLIANT_RATING_CURVE if rating is not None and lo <= rating <= hi), None)
    at90 = f"; 0.90 on this curve = {cp_at(C.BRILLIANT_MAX_WP_BEFORE, k) / 100:+.2f} for the mover" if k else ""
    gate("B1 ceiling (BRILLIANT_MAX_WP_BEFORE, BR-A/C)", wpb <= C.BRILLIANT_MAX_WP_BEFORE,
         f"bound_win_prob(before) = {wpb:.4f} vs {C.BRILLIANT_MAX_WP_BEFORE}{at90}")
    others = [ln for ln in (ma.lines or ()) if ln.get("uci") and ln["uci"][0] != ma.played_uci]
    if others:
        o = others[0]
        wo = L.bound_win_prob(o.get("cp"), o.get("mate"), rating)
        out.append(f"        (without the move: the best other stored line {CM.san_line(ma.fen_before, o['uci'][:1])}"
                   f" {pawns(o.get('cp'), o.get('mate'), white)}: bound_win_prob = {wo:.4f}"
                   f" {'<=' if wo <= C.BRILLIANT_MAX_WP_BEFORE else '>'} {C.BRILLIANT_MAX_WP_BEFORE})")
    gate("X1b floor (BRILLIANT_MIN_WP_BEFORE)", wpb >= C.BRILLIANT_MIN_WP_BEFORE, f"{wpb:.4f} vs {C.BRILLIANT_MIN_WP_BEFORE}")
    wp_before = win_prob(ma.score_before_cp, ma.score_before_mate)
    scored = L._scored(a_cp, a_mate) and L._scored(ma.score_before_cp, ma.score_before_mate)
    cost = wp_before - win_prob(a_cp, a_mate) if scored else None
    gate("X1c cost", not (scored and cost > WPL_EXCELLENT), f"WPL {cost if cost is None else round(cost, 4)} vs {WPL_EXCELLENT}")
    gate("B2/BR-D legal moves", b.legal_moves.count() >= C.BRILLIANT_MIN_LEGAL, f"{b.legal_moves.count()} legal")
    gate("D2 captures the forker", not L.captures_the_forker(b, move), "")
    nol = L.net_on_landing(b, move)
    gate("B3 net on landing < 0", nol < 0, f"net_on_landing {nol}")
    gate("B3 offers a piece", L.offers_a_piece(b, move), "")
    gate("X1a immune behind a pin", not L.immune_behind_a_pin(b, move), "")
    pos = b.copy(stack=False)
    pos.push(move)
    takes = [m for m in pos.legal_moves if m.to_square == move.to_square]
    b4 = (not takes) or L._holds_after_reply(pos, max(takes, key=lambda m: L.see(pos, m)), 1.0) is None
    b4b = bool(line) and L.taking_it_fails_in_line(replace(ma, pv_uci=" ".join(line)))
    g("B4 two-ply minimax (taking fails)", b4, f"captures {[pos.san(m) for m in takes]}")
    g("B4b the move's own line shows taking fails", b4b, "")
    v = L.stored_verify(ma)
    if not (b4 or b4b):
        bf = L.eval_sound_candidate(ma, line, (a_cp, a_mate)) if line else False
        g("BR-F candidate", bf, "")
        g("BR-F eval holds (stored verification)", bf and L.eval_holds(ma, v), f"stored {v}")
        bh = L.declined_candidate(ma, line, (a_cp, a_mate)) if line else False
        g("BR-H candidate", bh, "")
    else:
        out.append("  ----  BR-F: not reached (B4 or B4b proves the sacrifice: the landing path; brilliant_path asks BR-F only when"
                   " both fail)")
        out.append("  ----  BR-H: not reached (likewise)")
    out += ["", f"first gate failed: {first_fail or 'none (brilliant)'}"]
    out.append(f"path (brilliant_path, stored searches): {L.brilliant_path(ma, (a_cp, a_mate), rating=rating, verify=L.stored_verify, declined=lambda m, _c: L.stored_declined(m))}")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))

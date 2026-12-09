"""BRIL-4 B (BRILLIANT.md "BRIL-4", P2's stop): the block on the named case is not the ceiling alone, so no rule is built. This sizes the
two fixes the report proposes, and the approved rule as written, from the stored rows only (no engine, no switch, nothing in the app):

  R  the rule as approved (C): the ceiling on the best stored line other than the played move; the mate gate as today; with no other
     stored line, today's rule.

  A  the approved rule plus the mate gate judged without the move: "the mover had a forced mate already" read on the stored lines
     other than the played move (any of them a mate for the mover), and the ceiling (0.90, bound_win_prob) on the best of them; with
     no other stored line, today's two gates.
  B  a mating sacrifice: when the played move's own stored line is a forced mate for the mover and no other stored line is (at least
     one other line stored), the mate gate and the ceiling are not applied; with none, today's two gates.

Every other gate is today's (brilliant_path's order). BR-F and BR-H read the stored searches only: a candidate with none stored is
counted as "needs a search", never searched.

    ZUGZWANG_DB=<copy> ZUGZWANG_DATA_DIR=<tmp> python tools/bril4/proposal_count.py <out prefix>
"""
from __future__ import annotations

import os
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.bril4 import common as CM  # noqa: E402

import chess  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import labelling as L  # noqa: E402
from zugzwang.core.classification import WPL_EXCELLENT, win_prob  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402
from zugzwang.core.divider import divide, phase_at  # noqa: E402


def _mates(ln) -> bool:
    return ln.get("mate") is not None and ln["mate"] > 0


def top_gates(ma, rating, variant):
    """(today blocks, variant blocks) for the mate gate and the ceiling only."""
    today = (ma.score_before_mate is not None and ma.score_before_mate > 0) or \
        L.bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating) > C.BRILLIANT_MAX_WP_BEFORE
    others = [ln for ln in (ma.lines or ()) if ln.get("uci") and ln["uci"][0] != ma.played_uci]
    if not others:
        return today, today
    if variant == "R":
        o = others[0]
        blocks = (ma.score_before_mate is not None and ma.score_before_mate > 0) or \
            L.bound_win_prob(o.get("cp"), o.get("mate"), rating) > C.BRILLIANT_MAX_WP_BEFORE
        return today, blocks
    if variant == "A":
        o = others[0]
        blocks = any(_mates(ln) for ln in others) or \
            L.bound_win_prob(o.get("cp"), o.get("mate"), rating) > C.BRILLIANT_MAX_WP_BEFORE
        return today, blocks
    own = next((ln for ln in (ma.lines or ()) if ln.get("uci") and ln["uci"][0] == ma.played_uci), None)
    if own is not None and _mates(own) and not any(_mates(ln) for ln in others):
        return today, False
    return today, today


def rest(ma, line, after, rating):
    """brilliant_path's gates after the ceiling, today's, from the stored searches: the path or the first gate failed."""
    if L.bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating) < C.BRILLIANT_MIN_WP_BEFORE:
        return "fails X1b (floor)"
    a_cp, a_mate = after
    if L._scored(a_cp, a_mate) and L._scored(ma.score_before_cp, ma.score_before_mate) and \
            win_prob(ma.score_before_cp, ma.score_before_mate) - win_prob(a_cp, a_mate) > WPL_EXCELLENT:
        return "fails X1c (cost)"
    board = chess.Board(ma.fen_before)
    if board.legal_moves.count() < C.BRILLIANT_MIN_LEGAL:
        return "fails B2/BR-D (legal moves)"
    move = chess.Move.from_uci(ma.played_uci)
    if L.captures_the_forker(board, move):
        return "fails D2 (captures the forker)"
    if not L.net_on_landing(board, move) < 0:
        return "fails B3 (no material offered on landing)"
    if not L.offers_a_piece(board, move):
        return "fails B3 (a pawn, not a piece)"
    if L.immune_behind_a_pin(board, move):
        return "fails X1a (immune behind a pin)"
    pos = board.copy(stack=False)
    pos.push(move)
    takes = [m for m in pos.legal_moves if m.to_square == move.to_square]
    if not takes or L._holds_after_reply(pos, max(takes, key=lambda m: L.see(pos, m)), 1.0) is None or \
            L.taking_it_fails_in_line(replace(ma, pv_uci=" ".join(line))):
        return "landing"
    if C.BRILLIANT_EVAL_SOUND and L.eval_sound_candidate(ma, line, (a_cp, a_mate)):
        v = L.stored_verify(ma)
        if v is None:
            return "needs a search (BR-F)"
        if L.eval_holds(ma, v):
            return "eval"
        return "fails BR-F (eval does not hold)"
    if C.BRILLIANT_DECLINED and L.declined_candidate(ma, line, (a_cp, a_mate)):
        caps = [m.uci() for m in L.offered_captures(board, move)]
        res = L.stored_declined(ma)
        v = L.stored_verify(ma)
        if res is None or v is None:
            return "needs a search (BR-H)"
        if L.taking_loses((a_cp, a_mate), res, caps) and L.eval_holds(ma, v):
            return "declined"
        return "fails BR-H (taking does not lose)"
    return "fails B4/B4b/BR-F/BR-H (taking is not shown to fail)"


def main(prefix: str) -> None:
    t0 = time.monotonic()
    load0 = CM.load()
    db = Database(Path(os.environ["ZUGZWANG_DB"]), read_only=True)
    runs = db._conn.execute("SELECT r.id, g.external_id, g.id, g.source, g.pgn, r.final_lines_json, r.depth FROM analysis_runs r"
                            " JOIN games g ON g.id = r.game_id WHERE r.completed_at IS NOT NULL ORDER BY r.id").fetchall()
    import json
    n_plies = 0
    tally = {"R": Counter(), "A": Counter(), "B": Counter()}
    rows = {"R": [], "A": [], "B": []}
    for rid, ext, gid, source, pgn, final, depth in runs:
        key = str(ext) if ext else f"local-{gid}"
        plies = db.load_move_analyses(rid)
        n_plies += len(plies)
        ratings = L.game_ratings(source, pgn)
        final = json.loads(final) if final else None
        div = None
        for i, ma in enumerate(plies):
            if not ma.played_uci or not ma.fen_before:
                continue
            line = L.nearly_best_line(ma)
            if line is None:
                continue
            white = chess.Board(ma.fen_before).turn == chess.WHITE
            rating = None if ratings is None else ratings[0 if white else 1]
            for variant in ("R", "A", "B"):
                today, blocks = top_gates(ma, rating, variant)
                if not today or blocks:
                    continue
                a_cp, a_mate, _ = L.after_score(plies, i, final)
                outcome = rest(ma, line, (a_cp, a_mate), rating)
                tally[variant][outcome] += 1
                if div is None:      # as review_extras divides a run: the placements of the positions before each ply
                    div = divide([p.fen_before.split(" ", 1)[0] for p in plies])
                phase = phase_at(i, *div)
                b = chess.Board(ma.fen_before)
                num = f"{b.fullmove_number}." if white else f"{b.fullmove_number}..."
                rows[variant].append((key, ma.ply, num + b.san(chess.Move.from_uci(ma.played_uci)), phase, depth, outcome))
    secs = time.monotonic() - t0
    out = [f"# BRIL-4 B: the proposed fixes sized from the stored rows (no engine), {time.strftime('%Y-%m-%dT%H:%M:%S')};"
           f" {secs:.1f} s, one process, load {load0} before, {CM.load()} after",
           f"runs {len(runs)}; plies {n_plies}",
           "candidates = plies nearly best (B1) that today's mate gate or ceiling blocks and the variant lets through", ""]
    for variant in ("R", "A", "B"):
        added = [r for r in rows[variant] if r[5] in ("landing", "eval", "declined")]
        out.append(f"## variant {variant}: {len(rows[variant])} candidates; brilliant from stored data {len(added)};"
                   f" needs a search {sum(v for k, v in tally[variant].items() if k.startswith('needs'))}")
        for k, v in sorted(tally[variant].items(), key=lambda kv: -kv[1]):
            out.append(f"  {v:5d}  {k}")
        out.append(f"  by phase (brilliant): {dict(Counter(r[3] for r in added))}")
        out.append(f"  games with one or more: {len(set(r[0] for r in added))}")
        out.append("  (key ply move | phase | run depth | outcome)")
        out += [f"  {r[0]} {r[1]} {r[2]} | {r[3]} | {r[4]} | {r[5]}" for r in rows[variant] if not r[5].startswith("fails")]
        out.append("")
    sets = {v: {(r[0], r[1]) for r in rows[v] if r[5] in ("landing", "eval", "declined")} for v in ("R", "A", "B")}
    out.append(f"## overlaps (brilliant from stored data): R and A {len(sets['R'] & sets['A'])}; R and B {len(sets['R'] & sets['B'])};"
               f" A and B {len(sets['A'] & sets['B'])}; R or B {len(sets['R'] | sets['B'])}; A or B {len(sets['A'] | sets['B'])}")
    Path(prefix + ".out").write_text("\n".join(out) + "\n")
    for variant in ("R", "A", "B"):
        Path(f"{prefix}.{variant}.set.txt").write_text("".join(f"{r[0]} {r[1]}\n" for r in rows[variant]
                                                              if r[5] in ("landing", "eval", "declined")))
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])

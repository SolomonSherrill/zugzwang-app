"""BRIL-5 C, D, M and X: the scan (BRILLIANT.md "BRIL-5", Q5-Q10). No engine. Every ply of the newest complete run of each game (his
library: the shared copy) or of the Lichess sample's 200 games: how its after-score compares with its before-score, whether it is a candidate
of D, M or X, and which condition stops M and X. Version 15's label is read from the stored rows by today's code.

    python tools/bril5/scan.py his|lichess      -> review/scratch/bril5/scan_<set>.jsonl (one JSON object; not committed)"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from collections import Counter
from dataclasses import replace

from common import C, OUT, chess
from data import Run, his, lichess, san

from zugzwang.core import labelling as L
from zugzwang.core.classification import WPL_EXCELLENT, win_prob
from zugzwang.core.divider import divide, phase_at

GAPS = [(0.02, "0-0.02"), (0.05, "0.02-0.05"), (0.10, "0.05-0.10"), (0.20, "0.10-0.20"), (9, "over 0.20")]


def gap_class(ma, a) -> str | None:
    """Q5's class of a move whose after-score beats its before-score; None when it does not (or is unscored)."""
    b = (ma.score_before_cp, ma.score_before_mate)
    if not L._scored(*a) or not L._scored(*b) or a[1] == 0:
        return None
    mates, mated = (m is not None and m > 0 for m in (a[1], b[1]))
    if mates and mated:
        return "a shorter mate" if a[1] < b[1] - 1 else None
    if mates:
        return "a mate found"
    gain = win_prob(*a) - win_prob(*b)
    if gain > 0:
        return next(name for hi, name in GAPS if gain < hi or hi == 9)
    return "hidden by the clamp" if L.score_key(*a) > L.score_key(*b) else None


def before_b3(ma, a, rating, line) -> str | None:
    """The first of brilliant_path's gates before B3 that stops the ply, or None."""
    if line is None:
        return "B1"
    if not L.mate_is_the_move(ma):
        if ma.score_before_mate is not None and ma.score_before_mate > 0:
            return "mate gate"
        if L.bound_win_prob(*L.ceiling_score(ma), rating) > C.BRILLIANT_MAX_WP_BEFORE:
            return "ceiling"
    if L.bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating) < C.BRILLIANT_MIN_WP_BEFORE:
        return "X1b"
    if L._scored(*a) and L._scored(ma.score_before_cp, ma.score_before_mate) and \
            win_prob(ma.score_before_cp, ma.score_before_mate) - win_prob(*a) > WPL_EXCELLENT:
        return "X1c"
    board = chess.Board(ma.fen_before)
    if board.legal_moves.count() < C.BRILLIANT_MIN_LEGAL:
        return "B2"
    return "D2" if L.captures_the_forker(board, chess.Move.from_uci(ma.played_uci)) else None


def one(run: Run) -> dict:
    today = L.label_game(run.plies, run.final, ratings=run.ratings)
    div = divide([p.fen_before.split(" ", 1)[0] for p in run.plies])
    out = {"key": run.key, "plies": len(run.plies), "version": run.version, "tally": Counter(), "best_tally": Counter(), "m_funnel": Counter(),
           "x_funnel": Counter(), "rows": [], "labels": Counter(m.classification for m in today),
           "stale": sum(m.classification != t.classification for m, t in zip(run.plies, today))}
    for i, ma in enumerate(run.plies):
        if not ma.played_uci or not ma.fen_before:
            continue
        a = L.after_score(run.plies, i, run.final)[:2]
        white = " w " in ma.fen_before
        who = "sample" if run.colour is None else "his" if run.colour == ("white" if white else "black") else "opponent"
        label = today[i].classification
        cls = gap_class(ma, a)
        best = ma.played_uci == ma.best_uci or L.ties_best(ma)
        flags = {}
        if cls:
            (out["best_tally"] if best else out["tally"])[f"{who}|{cls}|{label}"] += 1
            if not best:
                flags["gap"] = cls
        d = L.beats_best(ma, a)
        if d:
            flags["d"] = d
        line = L.nearly_best_line(ma)
        rating = run.rating(i)
        if before_b3(ma, a, rating, line) is None:
            board, move = chess.Board(ma.fen_before), chess.Move.from_uci(ma.played_uci)
            fires = L.net_on_landing(board, move) < 0 and L.offers_a_piece(board, move) and not L.immune_behind_a_pin(board, move)
            if not fires:
                hanging = L.left_hanging(board, move)
                if hanging:
                    after = board.copy(stack=False)
                    after.push(move)
                    threat = L.threatens_mate(board, move)
                    out["m_funnel"][f"{who}|{'a mate in one threatened' if threat else 'gives check' if after.is_check() else 'no mate in one threatened'}"] += 1
                    flags["m"] = "threat" if threat else "check" if after.is_check() else "none"
            else:
                pos = board.copy(stack=False)
                pos.push(move)
                takes = [m for m in pos.legal_moves if m.to_square == move.to_square]
                if not takes or L._holds_after_reply(pos, max(takes, key=lambda m: L.see(pos, m)), 1.0) is None or \
                        L.taking_it_fails_in_line(replace(ma, pv_uci=" ".join(line))):
                    pass                                         # brilliant today by "landing"
                elif L.failure_shape(board, move) == "exchange":
                    down5, down3 = L.down_along_line(ma.fen_before, line), L.down_along_line(ma.fen_before, line, 3)
                    why = L.exchange_attack(ma, line)
                    lost = L.already_lost(board, move)
                    king3 = L.goes_after_king(ma.fen_before, line, 3)
                    stop = "not down after five plies" if not down5 else "already lost" if lost else \
                        "the line does not go after the king" if why is None else f"candidate ({why})"
                    out["x_funnel"][f"{who}|{stop}"] += 1
                    if down5 and not lost and why:
                        flags["x"] = why
                    elif down3 and not lost and king3:
                        flags["x3"] = "king within three plies"      # measured beside X, not built
        if flags:
            out["rows"].append({"key": run.key, "ply": ma.ply, "i": i, "run": run.run_id, "who": who, "label": label, "stored": ma.classification,
                                "san": san(ma.fen_before, ma.played_uci), "fen": ma.fen_before, "uci": ma.played_uci, "best": ma.best_uci,
                                "before": [ma.score_before_cp, ma.score_before_mate], "after": list(a),
                                "phase": phase_at(i, *div), "rating": rating,
                                "piece": chess.piece_name(chess.Board(ma.fen_before).piece_type_at(chess.Move.from_uci(ma.played_uci).from_square)),
                                "first": bool(run.plies[i].verify_depth), **flags})
    return out


def main(name: str) -> None:
    t = time.monotonic()
    total = {k: Counter() for k in ("tally", "best_tally", "m_funnel", "x_funnel", "labels")}
    rows, games, plies, stale, versions = [], 0, 0, 0, Counter()
    with mp.Pool(3) as pool:
        for r in pool.imap(one, his() if name == "his" else lichess(), chunksize=8):
            games += 1
            plies += r["plies"]
            stale += r["stale"]
            versions[str(r["version"])] += 1
            rows += r["rows"]
            for k in total:
                total[k].update(r[k])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"scan_{name}.jsonl").write_text(json.dumps(
        {"set": name, "when": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.monotonic() - t, 1), "games": games, "plies": plies,
         "stored_labels_that_version_15_changes": stale, "runs_by_version": dict(versions),
         **{k: dict(sorted(v.items())) for k, v in total.items()}, "rows": rows}, indent=0))
    print(name, games, "games", plies, "plies", len(rows), "rows", round(time.monotonic() - t, 1), "s")
    for k in ("m_funnel", "x_funnel"):
        print(k, dict(total[k]))
    print("D", Counter((r["who"], r["d"]) for r in rows if "d" in r))
    print("gap", Counter(r.get("gap") for r in rows))


if __name__ == "__main__":
    main(sys.argv[1])

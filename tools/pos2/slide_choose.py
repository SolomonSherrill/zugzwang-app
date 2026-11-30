"""POS-2 D: the slide line's T and L, chosen on half A of the owner's games and judged on half B (POSITIONAL.md "POS-2", D).
No engine.

    python tools/pos2/slide_choose.py <copy.db> [--out <dir>] [--T 0.25 --L 4]

Every Chess.com game's newest complete standard run on the copy, its stored rows (the app's Database), its report
estimates (core/game_report.white_estimates over _plies, the final board read exactly where the run is complete) and the
user's colour; half = sha1("pos2-slide:" + id)[0] & 1 (0 = A). For each T in {0.20, 0.25, 0.30} and L in {3, 4, 5, 6}:
games with a line, and the share of lines that are a drift (the user's largest single move loss in the stretch, depth-14
before -> after, at most half the fall). The criterion (fixed in A): the pairs with a drift share >= 0.80 on half A; among
them the most half-A games with a line (ties: the larger T, then the larger L); none -> the largest share.
With --T and --L (the chosen pair), half B's figures: games with a line by the user's result and rating band, the drift
share, and every line written out (key, plies, figures) to <dir>/slide_B.tsv (half B) and <dir>/slide_all.tsv (both halves,
for the re-derivation on every game).
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

GRID_T = (0.20, 0.25, 0.30)
GRID_L = (3, 4, 5, 6)


def half(key: str) -> int:
    return hashlib.sha1(("pos2-slide:" + key).encode()).digest()[0] & 1


def band(r: int | None) -> str:
    if r is None:
        return "unknown"
    lo = (r // 200) * 200
    return f"<{400}" if r < 400 else f"{lo}-{lo + 199}"


def games(path: str):
    """(key, rows, user colour, result, the user's rating from the PGN's WhiteElo / BlackElo) per game."""
    if Path(path).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    os.environ["ZUGZWANG_DB"] = str(Path(path).resolve())
    from zugzwang.core.database import Database, standard_run_sql
    db = Database(Path(path))
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    q = f"""SELECT g.external_id, g.player_color, g.result, g.pgn, r.id
        FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')}) ORDER BY g.external_id"""
    for ext, colour, result, pgn, run in con.execute(q).fetchall():
        rows = db.load_move_analyses(run)
        hdr = dict(re.findall(r'^\[(\w+) "([^"]*)"\]', pgn or "", re.M))
        elo = hdr.get("WhiteElo" if colour == "white" else "BlackElo", "")
        yield str(ext), rows, colour, result, (int(elo) if elo.isdigit() else None)


def outcome(result: str | None, colour: str | None) -> str:
    if result == "1/2-1/2":
        return "draw"
    if result in ("1-0", "0-1") and colour in ("white", "black"):
        return "win" if (result == "1-0") == (colour == "white") else "loss"
    return "unknown"


def main() -> int:
    from zugzwang.core import game_report as G
    args = sys.argv[1:]
    out_dir = None
    chosen = None
    if "--out" in args:
        i = args.index("--out")
        out_dir = Path(args[i + 1])
        del args[i:i + 2]
    if "--T" in args:
        i = args.index("--T")
        j = args.index("--L")
        chosen = (float(args[i + 1]), int(args[j + 1]))
        for k in sorted((i, j), reverse=True):
            del args[k:k + 2]
    path = args[0]
    stats = {(h, t, l): [0, 0] for h in (0, 1) for t in GRID_T for l in GRID_L}   # lines, drifts
    n_games = Counter()
    lines_b = []
    lines_all = []
    by_out = Counter()
    by_band = Counter()
    games_by_out = Counter()
    games_by_band = Counter()
    for key, rows, colour, result, rating in games(path):
        if colour not in ("white", "black") or not rows:
            continue
        h = half(key)
        n_games[h] += 1
        plies = G._plies(rows)
        n = len(plies)
        complete = all(p.ply == i for i, p in enumerate(plies))
        final = None
        if complete:
            final = chess.Board(plies[-1].fen)
            final.push(chess.Move.from_uci(plies[-1].played))
        labels = [r.classification for r in rows]
        grid = [(t, l) for t in GRID_T for l in GRID_L] if chosen is None else [chosen]
        if chosen is not None and h == 1:
            games_by_out[outcome(result, colour)] += 1
            games_by_band[band(rating)] += 1
        for t, l in grid:
            sl = G.slide_line(plies, final, labels, colour, t, l)
            if sl is None:
                continue
            fall = sl["fromWp"] - sl["toWp"]
            drift = sl["largestLoss"] is not None and sl["largestLoss"] <= fall / 2 + 1e-9
            if (h, t, l) in stats:
                stats[(h, t, l)][0] += 1
                stats[(h, t, l)][1] += drift
            if chosen is not None:
                lines_all.append((key, sl, drift, h))
            if chosen is not None and h == 1:
                by_out[outcome(result, colour)] += 1
                by_band[band(rating)] += 1
                lines_b.append((key, sl, drift, rows, n))
    print(f"games with a user colour and a run: half A {n_games[0]:,}, half B {n_games[1]:,}")
    if chosen is None:
        print("half A: T, L -> games with a line, drift share (largest single user loss <= half the fall)")
        ok = []
        for t in GRID_T:
            for l in GRID_L:
                lines, drifts = stats[(0, t, l)]
                share = drifts / lines if lines else 0.0
                print(f"  T {t:.2f} L {l}: {lines:,} games ({lines / n_games[0]:.3f} of half A), drift {drifts:,}/{lines:,}"
                      f" = {share:.3f}")
                ok.append((share >= 0.80, lines, t, l, share))
        meets = [x for x in ok if x[0]]
        pick = max(meets, key=lambda x: (x[1], x[2], x[3])) if meets else max(ok, key=lambda x: x[4])
        print(f"chosen on half A: T {pick[2]:.2f}, L {pick[3]} ({'meets' if pick[0] else 'no pair meets'} the 0.80 drift "
              f"share; {pick[1]:,} games, share {pick[4]:.3f})")
        return 0
    t, l = chosen
    lines, drifts = len(lines_b), sum(1 for x in lines_b if x[2])
    print(f"half B at T {t:.2f}, L {l}: {lines:,} of {n_games[1]:,} games have a line ({lines / max(1, n_games[1]):.3f}); "
          f"drift share {drifts:,}/{lines:,} = {drifts / max(1, lines):.3f}")
    print("  by the user's result (games with a line / games):", ", ".join(
        f"{k} {by_out[k]:,}/{games_by_out[k]:,}" for k in sorted(games_by_out)))
    print("  by the user's rating band (games with a line / games):", ", ".join(
        f"{k} {by_band[k]:,}/{games_by_band[k]:,}" for k in sorted(games_by_band)))
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / "slide_B.tsv", "w") as f:
            f.write("key\tside\tfromPly\ttoPly\tmoves\tfromWp\ttoWp\tlargestLoss\tdrift\ttext\n")
            for key, sl, drift, rows, n in lines_b:
                f.write(f"{key}\t{sl['side']}\t{sl['fromPly']}\t{sl['toPly']}\t{sl['moves']}\t{sl['fromWp']}\t"
                        f"{sl['toWp']}\t{sl['largestLoss']}\t{int(drift)}\t{sl['text']}\n")
        print(f"  {lines:,} lines -> {out_dir / 'slide_B.tsv'}")
        with open(out_dir / "slide_all.tsv", "w") as f:
            f.write("key\tside\tfromPly\ttoPly\tmoves\tfromWp\ttoWp\tlargestLoss\tdrift\ttext\thalf\n")
            for key, sl, drift, h in lines_all:
                f.write(f"{key}\t{sl['side']}\t{sl['fromPly']}\t{sl['toPly']}\t{sl['moves']}\t{sl['fromWp']}\t"
                        f"{sl['toWp']}\t{sl['largestLoss']}\t{int(drift)}\t{sl['text']}\t{h}\n")
        print(f"  both halves: {len(lines_all):,} lines -> {out_dir / 'slide_all.tsv'} (for slide_rederive.py)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

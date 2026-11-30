"""POS-2 D: every slide line's figures (both halves) re-derived from the stored scores, independently of core/game_report.py
(POSITIONAL.md "POS-2", D: "the line's figures re-derived from the stored scores on every game, 0 mismatches"). No engine.

    python tools/pos2/slide_rederive.py <copy.db> <slide_all.tsv> [--T 0.20 --L 3]

Every game of the copy with a user colour and a run, both halves (checker D: "on every game"); the file is slide_choose.py's
slide_all.tsv.

Reads move_analyses' raw columns (score_before_*, after_search_*, score_after_*, classification) and the game's PGN result
straight from SQL, rebuilds each position's estimates itself (before ply i: that ply's before-score; after ply i: its
after-search, or its after-score where the after-search is empty, as the report reads them; a finished final board read
exactly), searches every stretch of the user's moves itself, and compares the largest with the line slide_choose.py wrote:
the plies, the move count, both figures (to 4 decimals), the move numbers and the sentence. Also finds the games where it
finds a line and the file has none, or the reverse. Prints the mismatches (0 expected).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core.classification import win_prob  # noqa: E402  (the app's formula: the one thing shared)
from zugzwang.core.database import standard_run_sql  # noqa: E402

ERR = {"mistake", "miss", "blunder"}


def wp(cp, mate):
    return None if cp is None and mate is None else win_prob(cp, mate)


def terminal(b: chess.Board):
    if b.is_checkmate():
        return 0.0                      # the side to move is mated
    if b.is_stalemate() or b.is_insufficient_material():
        return 0.5
    return None


def stretch(est, movers, labels, side, t, L):
    mine = [[x if side == "white" else 1 - x for x in e] for e in est]
    best = None
    own = [i for i, m in enumerate(movers) if m == side]
    for a in range(len(own)):
        for b in range(a + L - 1, len(own)):
            seg = own[a:b + 1]
            if any(labels[i] in ERR for i in seg):
                break
            lo, hi = seg[0], seg[-1] + 1
            if any(not mine[j] for j in range(lo, hi + 1)):
                break
            fall = min(mine[lo]) - max(mine[hi])
            k = len(seg)
            if best is None or fall > best[0] + 1e-9 or (abs(fall - best[0]) <= 1e-9 and k < best[3]):
                best = (fall, seg[0], seg[-1], k, min(mine[lo]), max(mine[hi]))
    return best if best and best[0] >= t - 1e-9 else None


def main() -> int:
    args = sys.argv[1:]
    t, L = 0.20, 3
    if "--T" in args:
        i = args.index("--T")
        t = float(args[i + 1])
        del args[i:i + 2]
    if "--L" in args:
        i = args.index("--L")
        L = int(args[i + 1])
        del args[i:i + 2]
    db, tsv = args
    if Path(db).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    rows = [x.rstrip("\n").split("\t") for x in open(tsv)][1:]
    file_lines = {r[0]: r for r in rows}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    import hashlib
    runs = con.execute(f"""SELECT g.external_id, g.player_color, r.id FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')})""").fetchall()
    mism = []
    checked = found = 0
    per_half = {0: [0, 0], 1: [0, 0]}
    for ext, colour, run in runs:
        key = str(ext)
        if colour not in ("white", "black"):
            continue
        half = hashlib.sha1(("pos2-slide:" + key).encode()).digest()[0] & 1
        mas = con.execute("""SELECT ply, fen_before, played_uci, score_before_cp, score_before_mate, after_search_cp,
            after_search_mate, score_after_cp, score_after_mate, classification FROM move_analyses WHERE run_id = ?
            ORDER BY ply""", (run,)).fetchall()
        if not mas:
            continue
        checked += 1
        per_half[half][0] += 1
        n = len(mas)
        est = [[] for _ in range(n + 1)]
        movers = []
        for i, (ply, fen, uci, sbc, sbm, asc, asm, sac, sam, lab) in enumerate(mas):
            white = " w " in fen
            movers.append("white" if white else "black")
            pb = wp(sbc, sbm)
            pa = wp(asc, asm) if (asc is not None or asm is not None) else wp(sac, sam)
            if pb is not None:
                est[i].append(pb if white else 1 - pb)
            if pa is not None:
                est[i + 1].append(pa if white else 1 - pa)
        if all(m[0] == i for i, m in enumerate(mas)):
            fb = chess.Board(mas[-1][1])
            fb.push_uci(mas[-1][2])
            tv = terminal(fb)
            if tv is not None:
                est[-1] = [tv if fb.turn == chess.WHITE else 1 - tv]
        labels = [m[9] for m in mas]
        s = stretch(est, movers, labels, colour, t, L)
        fl = file_lines.get(key)
        if s is None and fl is None:
            continue
        if s is None or fl is None:
            mism.append(f"{key}: re-derived {'none' if s is None else s[1:4]}, file {'none' if fl is None else fl[2:5]}")
            continue
        found += 1
        per_half[half][1] += 1
        _fall, i0, ik, k, fw, tw = s
        a = chess.Board(mas[i0][1]).fullmove_number
        b = chess.Board(mas[ik][1]).fullmove_number
        text = (f"Over moves {a}–{b} you went from {round(100 * fw)} % to {round(100 * tw)} % without a mistake, miss or "
                "blunder.")
        mine = (str(mas[i0][0]), str(mas[ik][0]), str(k), f"{fw:.4f}", f"{tw:.4f}", text)
        theirs = (fl[2], fl[3], fl[4], f"{float(fl[5]):.4f}", f"{float(fl[6]):.4f}", fl[9])
        if mine != theirs:
            mism.append(f"{key}: re-derived {mine}, file {theirs}")
    print(f"every game: {checked:,} games checked (half A {per_half[0][0]:,}, half B {per_half[1][0]:,}), {found:,} lines "
          f"re-derived and compared (half A {per_half[0][1]:,}, half B {per_half[1][1]:,}; {len(rows):,} in the file); "
          f"{len(mism)} mismatches")
    for m in mism:
        print("  " + m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""MAIA-0 E: the puzzle set and its baselines' inputs (MAIA.md "Puzzles").

    python tools/maia0/p_build.py <lichess_db_puzzle.csv.zst> <out.jsonl> [--per-half 3000] [--workers 4]

Puzzles with rating deviation <= 80 and at least 100 plays; halves by sha1("maia0:" + puzzle id); per half, equal numbers
in each 200-point rating band 600-2800 (11 bands), in hash order. The position: the FEN after the puzzle's first (the
opponent's) move; the move: the solution's first move. Baselines' inputs: themes (Lichess tags), the lowest depth from
which Stockfish 18's best move is the solution through depth 14 (15 when not even at 14), forcing (check or capture),
quiet (neither), material given up along the solution (pawns, the solver's lowest balance below the start), the solution's
length (the solver's moves), the number of legal moves, and the eval gap at depth 14 (MultiPV 2, win% points).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import multiprocessing as mp
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import PIECE_VALUE, half, hash_order, win_pct  # noqa: E402
from tools.maia0.sfpath import engine_path  # noqa: E402

BANDS = [(lo, lo + 200) for lo in range(600, 2800, 200)]


def material(b: chess.Board, colour: bool) -> int:
    s = 0
    for pt, v in PIECE_VALUE.items():
        s += v * (len(b.pieces(pt, colour)) - len(b.pieces(pt, not colour)))
    return s


_ENG = None


def _init():
    global _ENG
    _ENG = chess.engine.SimpleEngine.popen_uci(engine_path())
    _ENG.configure({"Threads": 1, "Hash": 64})


def _features(p: dict) -> dict:
    b0 = chess.Board(p["fen"])
    moves = [chess.Move.from_uci(u) for u in p["moves"].split()]
    b = b0.copy()
    b.push(moves[0])
    sol = moves[1]
    solver = b.turn
    best_at = {}
    with _ENG.analysis(b, chess.engine.Limit(depth=14), multipv=2) as an:
        last = {}
        for info in an:
            if "depth" in info and info.get("pv") and info.get("multipv", 1) == 1:
                best_at[info["depth"]] = info["pv"][0].uci()
            if info.get("pv") and "score" in info and "depth" in info:
                last[(info["depth"], info.get("multipv", 1))] = info["score"].pov(solver)
    find = 15
    for d in range(14, 0, -1):
        if best_at.get(d) == sol.uci():
            find = d
        elif d in best_at:
            break
    s1, s2 = last.get((14, 1)), last.get((14, 2))
    gap = None
    if s1 is not None and s2 is not None:
        gap = win_pct(s1.score(), s1.mate()) - win_pct(s2.score(), s2.mate())
    start = material(b, solver)
    lowest = start
    bb = b.copy()
    for m in moves[1:]:
        bb.push(m)
        lowest = min(lowest, material(bb, solver))
    return {**p, "fen_after": b.fen(), "solution": sol.uci(), "find_depth": find, "gap14": None if gap is None else round(gap, 2),
            "forcing": b.gives_check(sol) or b.is_capture(sol), "quiet": not (b.gives_check(sol) or b.is_capture(sol)),
            "given_up": max(0, start - lowest), "length": (len(moves) - 1 + 1) // 2, "nlegal": b.legal_moves.count(),
            "best14": best_at.get(14)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("out")
    ap.add_argument("--per-half", type=int, default=3000)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    per_band = a.per_half // len(BANDS)
    t0 = time.time()
    proc = subprocess.Popen(["zstd", "-dc", a.csv], stdout=subprocess.PIPE)
    rd = csv.reader(io.TextIOWrapper(proc.stdout, encoding="utf-8"))
    head = next(rd)
    col = {c: i for i, c in enumerate(head)}
    pool_by = defaultdict(list)
    n = 0
    for row in rd:
        n += 1
        if int(row[col["RatingDeviation"]]) > 80 or int(row[col["NbPlays"]]) < 100:
            continue
        r = int(row[col["Rating"]])
        bi = next((i for i, (lo, hi) in enumerate(BANDS) if lo <= r < hi), None)
        if bi is None:
            continue
        pid = row[col["PuzzleId"]]
        pool_by[(half(pid), bi)].append((hash_order(pid), {"id": pid, "fen": row[col["FEN"]], "moves": row[col["Moves"]],
                                                            "rating": r, "rd": int(row[col["RatingDeviation"]]),
                                                            "plays": int(row[col["NbPlays"]]),
                                                            "themes": row[col["Themes"]].split(),
                                                            "half": half(pid)}))
    proc.wait()
    chosen = []
    counts = {}
    for key, lst in pool_by.items():
        lst.sort(key=lambda t: t[0])
        chosen.extend(p for _, p in lst[:per_band])
        counts[key] = (len(lst), min(per_band, len(lst)))
    with mp.Pool(a.workers, initializer=_init) as pool, open(a.out, "w") as fo:
        for rec in pool.imap_unordered(_features, chosen, chunksize=8):
            fo.write(json.dumps(rec, separators=(",", ":")) + "\n")
    print(f"{a.csv}: {n:,} puzzles read; per half and band (eligible, taken):")
    for h in (0, 1):
        print(f"  half {'AB'[h]}: " + ", ".join(f"{BANDS[b][0]}-{BANDS[b][1] - 1} {counts.get((h, b), (0, 0))[0]:,}/{counts.get((h, b), (0, 0))[1]}" for b in range(len(BANDS))))
    print(f"{len(chosen):,} puzzles with engine features (depth 14, MultiPV 2), {a.workers} workers, {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""MAIA-0 E: the depth-14 check of each candidate (MAIA.md "E. Decisions and puzzles").

    python tools/maia0/e_confirm.py <candidates.jsonl> <out.jsonl> [--per-half 4000] [--workers 4]

Candidates in their hash order; Stockfish 18 at depth 14, MultiPV 2, 1 thread, 64 MB hash. Kept when the position has at
least two legal moves, the best move's win% (the mover's, the app's formula) is at least 80 and the second best's at
least 30 points below it. Found = the player played the best move. Stops a half once --per-half are kept. Also writes
the baselines' inputs: the eval gap, the best move's rank in the forcing order (common.forcing_rank), whether it is
forcing, the number of legal moves. Prints how many were searched and kept per half, and the found rate.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import forcing_rank, is_forcing, win_pct  # noqa: E402
from tools.maia0.sfpath import engine_path  # noqa: E402

BEST_MIN, GAP_MIN, DEPTH = 80.0, 30.0, 14
_ENG = None


def _init():
    global _ENG
    _ENG = chess.engine.SimpleEngine.popen_uci(engine_path())
    _ENG.configure({"Threads": 1, "Hash": 64})


def _check(line: str):
    c = json.loads(line)
    b = chess.Board()
    for u in c["uci"]:
        b.push(chess.Move.from_uci(u))
    n_legal = b.legal_moves.count()
    if n_legal < 2:
        return c, None
    infos = _ENG.analyse(b, chess.engine.Limit(depth=DEPTH), multipv=2)
    if len(infos) < 2 or not infos[0].get("pv") or not infos[1].get("pv"):
        return c, None
    s1 = infos[0]["score"].pov(b.turn)
    s2 = infos[1]["score"].pov(b.turn)
    w1, w2 = win_pct(s1.score(), s1.mate()), win_pct(s2.score(), s2.mate())
    best = infos[0]["pv"][0]
    rec = {"best": best.uci(), "second": infos[1]["pv"][0].uci(), "wp_best": round(w1, 2), "wp_second": round(w2, 2),
           "gap": round(w1 - w2, 2), "frank": forcing_rank(b, best), "forcing": is_forcing(b, best),
           "check": b.gives_check(best), "capture": b.is_capture(best), "nlegal": n_legal,
           "kept": w1 >= BEST_MIN and w1 - w2 >= GAP_MIN}
    rec["found"] = c["played"] == rec["best"]
    return c, rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cands")
    ap.add_argument("out")
    ap.add_argument("--per-half", type=int, default=4000)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    lines = open(a.cands).read().splitlines()
    t0 = time.time()
    kept = {0: 0, 1: 0}
    searched = {0: 0, 1: 0}
    found = {0: 0, 1: 0}
    with mp.Pool(a.workers, initializer=_init) as pool, open(a.out, "w") as fo:
        for c, rec in pool.imap(_check, lines, chunksize=8):
            h = c["half"]
            if kept[h] >= a.per_half:
                if all(kept[x] >= a.per_half for x in (0, 1)):
                    pool.terminate()
                    break
                continue
            searched[h] += 1
            if rec and rec["kept"]:
                kept[h] += 1
                found[h] += rec["found"]
                fo.write(json.dumps({**{k: v for k, v in c.items() if k != "o"}, **rec}, separators=(",", ":")) + "\n")
    for h in (0, 1):
        print(f"half {'AB'[h]}: searched {searched[h]:,} candidates, kept {kept[h]:,} decisions, found {found[h]:,} "
              f"({found[h] / max(kept[h], 1):.1%})")
    print(f"depth {DEPTH} MultiPV 2, {a.workers} workers, {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""MAIA-0 C: Maia-3 on every counted ply of the selected games (MAIA.md "C. Human-likeness").

    .work/maia0/venv/bin/python tools/maia0/maia_run.py <games.jsonl> <size> <out.jsonl> [--device mps] [--elo lichess|in|raw]

For each game, each ply of a side that serves a cell (the game's "cells"), Maia's probability distribution over the legal
moves at SelfElo = the mover's rating and OppoElo = the opponent's (`--elo`: "lichess" reads we/be, "in" the owner file's
converted inputs we_in/be_in, "raw" its unconverted Chess.com numbers), with the game's previous positions as history.
Writes, per counted ply: the key (game id, ply), the side, the played move's probability and rank, Maia's top three with
their probabilities, and the number of legal moves; and per (game, side) the calibration counts over every legal move in
the bins MAIA.md fixes (count, summed probability, played). Prints positions, time and positions per second.
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import sys
import time
from pathlib import Path

import chess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.maia_infer import Maia, game_tokens  # noqa: E402

CAL_EDGES = [0.0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0000001]


def moves_of(g: dict) -> list[chess.Move]:
    b = chess.Board()
    out = []
    if "uci" in g:
        for u in g["uci"]:
            m = chess.Move.from_uci(u)
            out.append(m)
            b.push(m)
    else:
        for s in g["san"]:
            m = b.parse_san(s)
            out.append(m)
            b.push(m)
    return out


def elos(g: dict, mode: str) -> tuple[int, int]:
    if mode == "lichess":
        return g["we"], g["be"]
    if mode == "in":
        return g["we_in"], g["be_in"]
    return g["we_raw"], g["be_raw"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("games")
    ap.add_argument("size")
    ap.add_argument("out")
    ap.add_argument("--device", default="mps")
    ap.add_argument("--elo", default="lichess")
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    m = Maia(a.size, a.device, threads=a.threads)
    t0 = time.time()
    n = 0
    pending: list = []          # (item, meta)

    def flush(fo):
        nonlocal n
        if not pending:
            return
        res = m.batch([it for it, _ in pending])
        for d, (_, meta) in zip(res, pending):
            g_id, ply, side, played, cal = meta
            ranked = sorted(d.items(), key=lambda kv: -kv[1])
            p = d.get(played, 0.0)
            rank = 1 + sum(1 for _, q in ranked if q > p)
            fo.write(json.dumps({"k": g_id, "ply": ply, "side": side, "p": round(p, 6), "rank": rank,
                                 "top": [[u, round(q, 5)] for u, q in ranked[:3]], "nl": len(d),
                                 "nll": round(-math.log(max(p, 1e-12)), 5)}, separators=(",", ":")) + "\n")
            for u, q in d.items():
                k = bisect.bisect_right(CAL_EDGES, q) - 1
                c = cal[k]
                c[0] += 1
                c[1] += q
                c[2] += u == played
            n += 1
        pending.clear()

    with open(a.games) as f, open(a.out, "w") as fo:
        for line in f:
            g = json.loads(line)
            cells = g.get("cells") or {}
            sides = [s for s in ("w", "b") if cells.get(s)]
            if not sides:
                continue
            we, be = elos(g, a.elo)
            mv = moves_of(g)
            toks = game_tokens(chess.Board(), mv)
            cals = {s: [[0, 0.0, 0] for _ in range(len(CAL_EDGES) - 1)] for s in sides}
            b = chess.Board()
            for i, move in enumerate(mv):
                side = "w" if b.turn == chess.WHITE else "b"
                if side in sides:
                    se, oe = (we, be) if side == "w" else (be, we)
                    pending.append(((m.tokens(toks[:i + 1]), b.copy(stack=False), se, oe),
                                    (g["id"], i, side, move.uci(), cals[side])))
                    if len(pending) >= a.batch:
                        flush(fo)
                b.push(move)
            flush(fo)
            for s in sides:
                fo.write(json.dumps({"k": g["id"], "side": s, "cal": [[c[0], round(c[1], 4), c[2]] for c in cals[s]]},
                                    separators=(",", ":")) + "\n")
    dt = time.time() - t0
    print(f"{a.games} {a.size} ({a.device}, elo {a.elo}): {n:,} positions in {dt:.0f} s ({n / max(dt, 1e-9):.0f}/s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

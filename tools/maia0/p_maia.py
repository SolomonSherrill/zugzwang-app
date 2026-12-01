"""MAIA-0 E: Maia-3 on the puzzles (MAIA.md "Puzzles", "Maia").

    .work/maia0/venv/bin/python tools/maia0/p_maia.py <puzzles.jsonl> <out.jsonl> [--device mps]

For each puzzle and size: the probability of the solution's first move at 1000, 1500 and 2000 (SelfElo = OppoElo), with the
position before the opponent's first move as history; and the "solving rating", the lowest setting 600, 700, ..., 2600
whose top move is the solution (2700 when none is).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import chess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.maia_infer import Maia, game_tokens  # noqa: E402

FIXED = [1000, 1500, 2000]
SWEEP = list(range(600, 2601, 100))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("puzzles")
    ap.add_argument("out")
    ap.add_argument("--device", default="mps")
    a = ap.parse_args()
    P = [json.loads(ln) for ln in open(a.puzzles)]
    prep = []
    for p in P:
        b0 = chess.Board(p["fen"])
        m0 = chess.Move.from_uci(p["moves"].split()[0])
        toks = game_tokens(b0, [m0])
        b = b0.copy()
        b.push(m0)
        prep.append((toks, b))
    out = {p["id"]: {"id": p["id"], "half": p["half"]} for p in P}
    for size in ("5m", "23m", "79m"):
        m = Maia(size, a.device)
        elos = FIXED + SWEEP
        for s in range(0, len(P), 32):
            chunk = range(s, min(s + 32, len(P)))
            items = [(m.tokens(prep[i][0]), prep[i][1], e, e) for i in chunk for e in elos]
            res = m.batch(items)
            for j, i in enumerate(chunk):
                ds = res[j * len(elos):(j + 1) * len(elos)]
                sol = P[i]["solution"]
                rec = out[P[i]["id"]]
                for e, d in zip(FIXED, ds[:len(FIXED)]):
                    rec[f"p_{size}_{e}"] = round(d.get(sol, 0.0), 6)
                solve = 2700
                for e, d in zip(SWEEP, ds[len(FIXED):]):
                    if max(d, key=d.get) == sol:
                        solve = e
                        break
                rec[f"solve_{size}"] = solve
    with open(a.out, "w") as fo:
        for p in P:
            fo.write(json.dumps(out[p["id"]], separators=(",", ":")) + "\n")
    print(f"{a.puzzles}: {len(P):,} puzzles scored by 5M, 23M, 79M at {FIXED} and swept {SWEEP[0]}-{SWEEP[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

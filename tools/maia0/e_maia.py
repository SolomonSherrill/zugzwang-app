"""MAIA-0 E: Maia-3's probability of the winning move at each decision (MAIA.md "Predictors").

    .work/maia0/venv/bin/python tools/maia0/e_maia.py <decisions.jsonl> <out.jsonl> [--device mps]

For each decision (both halves): each size's probability of the best move and its rank among the legal moves, at
SelfElo = the mover's rating and OppoElo = the opponent's, with the game's history; and the 23M's at a fixed 1500 for both
(does the rating input add anything). Writes key, half and those numbers.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import chess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.maia_infer import Maia, game_tokens  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("decisions")
    ap.add_argument("out")
    ap.add_argument("--device", default="mps")
    a = ap.parse_args()
    decs = [json.loads(ln) for ln in open(a.decisions)]
    prep = []
    for d in decs:
        mv = [chess.Move.from_uci(u) for u in d["uci"]]
        b = chess.Board()
        for x in mv:
            b.push(x)
        prep.append((game_tokens(chess.Board(), mv), b))
    res = {i: {"k": d["k"], "ply": d["ply"], "half": d["half"]} for i, d in enumerate(decs)}
    for size, fixed in (("5m", None), ("23m", None), ("79m", None), ("23m", 1500)):
        m = Maia(size, a.device)
        tag = size if fixed is None else f"{size}@{fixed}"
        for s in range(0, len(decs), 256):
            idx = range(s, min(s + 256, len(decs)))
            items = [(m.tokens(prep[i][0]), prep[i][1], fixed or decs[i]["r"], fixed or decs[i]["ro"]) for i in idx]
            for i, dist in zip(idx, m.batch(items)):
                p = dist.get(decs[i]["best"], 0.0)
                res[i]["p_" + tag] = round(p, 6)
                res[i]["rank_" + tag] = 1 + sum(1 for q in dist.values() if q > p)
    with open(a.out, "w") as fo:
        for i in range(len(decs)):
            fo.write(json.dumps(res[i], separators=(",", ":")) + "\n")
    print(f"{a.decisions}: {len(decs):,} decisions scored by 5M, 23M, 79M and 23M at 1500")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

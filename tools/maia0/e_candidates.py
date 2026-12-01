"""MAIA-0 E: candidate decisions from the games' own [%eval] (MAIA.md "E. Decisions and puzzles"). No engine.

    python tools/maia0/e_candidates.py <li.jsonl> <out.jsonl>

Games of the eval sample (both halves). A position P before ply i (i >= 2) is a candidate when the mover's win% at P (the
[%eval] after the opponent's last move, ply i-1) is at least 80 and the mover's win% one ply earlier (after ply i-2) was at
most 65: the chance arose from the opponent's move. Writes each candidate keyed by game id + ply, with the half, speed,
both ratings, the mover's clock (seconds, from its previous move's [%clk]), the moves before it (UCI) and the move played,
in hash order of (id, ply). Prints counts per half.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import chess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import mover_win_pct_from_white, parse_eval  # noqa: E402

P_MIN, BEFORE_MAX = 80.0, 65.0


def main() -> int:
    src, out = sys.argv[1], sys.argv[2]
    cands = []
    for line in open(src):
        g = json.loads(line)
        if not g.get("ev_s"):
            continue
        b = chess.Board()
        moves = []
        for s in g["san"]:
            m = b.parse_san(s)
            moves.append(m)
            b.push(m)
        ev = [parse_eval(e) for e in g["ev"]]
        for i in range(2, len(moves)):
            white_to_move = i % 2 == 0
            cp1, m1 = ev[i - 1]
            cp2, m2 = ev[i - 2]
            if (cp1 is None and m1 is None) or (cp2 is None and m2 is None):
                continue
            wp_p = mover_win_pct_from_white(cp1, m1, white_to_move)
            wp_before = mover_win_pct_from_white(cp2, m2, white_to_move)
            if wp_p >= P_MIN and wp_before <= BEFORE_MAX:
                clk = g["clk"][i - 2] if g.get("clk") and i - 2 < len(g["clk"]) else None
                mover_w = white_to_move
                cands.append({"k": g["id"], "ply": i, "half": g["half"], "speed": g["speed"],
                              "r": g["we"] if mover_w else g["be"], "ro": g["be"] if mover_w else g["we"],
                              "clk": clk, "tc": g["tc"], "wp_p": round(wp_p, 2), "wp_before": round(wp_before, 2),
                              "uci": [m.uci() for m in moves[:i]], "played": moves[i].uci(),
                              "o": hashlib.sha1(f"maia0-e:{g['id']}:{i}".encode()).hexdigest()})
    cands.sort(key=lambda c: c["o"])
    with open(out, "w") as fo:
        for c in cands:
            fo.write(json.dumps(c, separators=(",", ":")) + "\n")
    n = Counter(c["half"] for c in cands)
    print(f"{src}: {len(cands):,} candidates (half A {n[0]:,}, half B {n[1]:,}) from "
          f"{len({c['k'] for c in cands}):,} games")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

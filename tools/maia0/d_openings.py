"""MAIA-0 D: the 20 opening positions the ladder's games start from (MAIA.md "D. Strength ladder").

    python tools/maia0/d_openings.py <li.jsonl> <out.json>

Half-A Lichess blitz games of the "all" sample, both players rated 1200-1800, in hash order: the first 6 plies, kept when
the position after them is new and Stockfish 18 at depth 12 gives |eval| <= 50 cp, until 20 are kept. Writes the 20 (game
id, the six moves in UCI, the FEN, the eval) and prints them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import hash_order  # noqa: E402
from tools.maia0.sfpath import engine_path  # noqa: E402


def main() -> int:
    src, out = sys.argv[1], sys.argv[2]
    games = [g for g in map(json.loads, open(src)) if g["all"] and g["half"] == 0 and g["speed"] == "blitz"
             and 1200 <= g["we"] <= 1800 and 1200 <= g["be"] <= 1800 and len(g["san"]) >= 6]
    games.sort(key=lambda g: hash_order(g["id"]))
    eng = chess.engine.SimpleEngine.popen_uci(engine_path())
    eng.configure({"Threads": 1, "Hash": 64})
    seen, kept = set(), []
    for g in games:
        b = chess.Board()
        uci = []
        for s in g["san"][:6]:
            m = b.parse_san(s)
            uci.append(m.uci())
            b.push(m)
        key = b.board_fen() + (" w" if b.turn else " b")
        if key in seen:
            continue
        seen.add(key)
        sc = eng.analyse(b, chess.engine.Limit(depth=12))["score"].white()
        cp = sc.score(mate_score=100000)
        if abs(cp) <= 50:
            kept.append({"id": g["id"], "uci": uci, "fen": b.fen(), "cp": cp})
            print(len(kept), g["id"], " ".join(uci), cp)
            if len(kept) == 20:
                break
    eng.quit()
    json.dump(kept, open(out, "w"), indent=1)
    return 0 if len(kept) == 20 else 1


if __name__ == "__main__":
    raise SystemExit(main())

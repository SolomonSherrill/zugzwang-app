"""CHAIN-1 C3: every free piece not taken among the silent moves, and why it stays silent (EXPLANATIONS.md "CHAIN-1", H14). No engine: it reads a judged run.

    python tools/chain1/free.py HISRUN,HISRUN LICHESSRUN,LICHESSRUN      # review/scratch/chain1/free_pieces.out

A free piece: the best move takes a knight, bishop, rook or queen and wins two points or more by the exchange on its square, and the move played was another.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.chain1 import common as K  # noqa: E402


def why(r: dict) -> str | None:
    """None where the best move takes no free piece; "said"; else the first of the rules, in the order they are read, that keeps it silent."""
    from zugzwang.core.chain import board as BD
    from zugzwang.core.chain import item as IT
    from zugzwang.core.chain import prove as PR
    from zugzwang.core.cost import events1 as EV1
    b = chess.Board(r["fen"])
    if not r["pv"] or r["pv"][0] == r["uci"]:
        return None
    line = EV1.make_line(r["fen"], r["pv"], b.turn)
    if not line.moves or not BD.wins_outright(line):
        return None
    if "sentence" in r["out"]:
        return "said" if r["out"]["role"] == "missed" and r["out"]["span"] == "near" else "another sentence is said"
    tried = [t for t in r["out"]["tried"] if t[0] == "missed" and t[1] == "near"]
    if tried:
        return "the proof: it comes back after one of the best answers" if "comes back" in tried[0][-1] else "the proof: " + tried[0][-1]
    if r["sb"][1] is not None and r["sb"][1] > 0:
        return "the best move mates: the piece is not the reason"
    sq, m0 = line.moves[0].to_square, line.moves[0]
    piece, base = b.piece_type_at(sq), EV1.balance(b, b.turn)
    if r["uci"][2:4] == chess.square_name(sq):
        return "his own move takes the same piece, with another piece"
    if IT._answered(line):
        return "the other side takes about as much elsewhere at once"
    if not IT._held(line, base):
        return "it is won back within three moves"
    first, whole = PR.settled(b, [m0.uci()], b.turn) - base, EV1.balance(EV1.settled(line), b.turn) - base
    least = 2 if IT._for_a_minor(line, piece) else BD.need(piece)
    if min(first, whole) < least:
        return "less than half the piece is won: it was a trade, or most of it comes back"
    if IT._he_takes_it(r, piece, sq, m0.uci()):
        return "his own move wins as much, or he takes it a move later"
    return "the piece is less than half of what the move cost, and more goes on the lines"


def main() -> int:
    out = [f"CHAIN-1 C3, {time.strftime('%F %T')}: free pieces not taken on mistakes and blunders with no card and no text of the cost"]
    for name, runs in zip(("his games, both halves", "Lichess, both halves"), sys.argv[1:3]):
        c, pts, ex = Counter(), Counter(), defaultdict(list)
        for run in runs.split(","):
            for p in sorted(K.DATA.glob(f"said.{run}.[0-9].jsonl")):
                for r in map(json.loads, open(p)):
                    w = why(r)
                    if w is not None:
                        c[w] += 1
                        pts[w] += r["loss"] or 0
                        ex[w].append(r)
        n = sum(c.values())
        out.append(f"\n== {name}: {n} free pieces not taken; {c['said']} said with the switch on, {n - c['said'] - c['another sentence is said']} silent")
        for w, k in c.most_common():
            out.append(f"{k:5d}  {pts[w]:6.1f} points  {w}")
            for r in sorted(ex[w], key=lambda r: K.order("free", r["key"], r["ply"]))[:2]:
                out.append(f"         {r['fen']}  played {K.san_line(r['fen'], [r['uci'], *r['after']], 4)}  best {K.san_line(r['fen'], r['pv'], 4)}")
    text = "\n".join(out)
    (K.SCRATCH / "free_pieces.out").write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

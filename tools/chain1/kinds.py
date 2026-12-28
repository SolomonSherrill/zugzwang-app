"""CHAIN-1 B: the kinds of tactic in the silent near and far ones of half A, coded from the boards by the run's reader. No engine.

    python tools/chain1/kinds.py [his|li] [A|B] [NAME]      # review/scratch/chain1/b_kinds.WHICH.HALF.out; NAME: the judged run, for what is said
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.chain1 import common as K  # noqa: E402
from tools.chain1.table import silent  # noqa: E402

NAMES = {"takes": "loose piece taken", "fork": "fork", "pin": "pinned piece hit", "trap": "trapped piece", "guard": "guard removed", "discovered": "discovered attack",
         "lure": "decoy", "skewer": "skewer", "mate threat": "double threat"}


def code(r: dict) -> str:
    """The first tactic of the column's own side whose piece falls on the stored line, by the plain order of the reader; else what the line is instead."""
    import chess

    from zugzwang.core.chain import board as BD
    from zugzwang.core.chain import item as IT
    from zugzwang.core.cost import events1 as EV1
    want = r["column"].split()[0]
    b0 = chess.Board(r["fen"])
    b1 = b0.copy(stack=False)
    b1.push_uci(r["uci"])
    line = EV1.make_line(b1.fen(), r["after"], b1.turn) if want == "lost" else EV1.make_line(r["fen"], r["pv"], b0.turn)
    if (r["sa"][1] is not None and r["sa"][1] <= 0) if want == "lost" else (r["sb"][1] is not None and r["sb"][1] > 0):
        return "other: the line mates"
    if not line.moves:
        return "other: no line"
    if want == "missed" and IT.recapture(r, line.moves[0].to_square) is not None:
        return "loose piece taken: a recapture" + (", with the wrong piece" if r["uci"][2:4] == r["pv"][0][2:4] else "")
    for i in (0, 2):
        for t in BD.find(line, i):
            if BD.falls_at(line, t) is not None:
                return NAMES[t["kind"]] + ("" if i == 0 else ", on the second move")
    if any(m.promotion for m in line.moves[:7:2]):
        return "promotion"
    if not BD.forcing(line, 0):
        return "other: the first move is quiet, no threat"
    if line.boards[0].is_capture(line.moves[0]):
        return "other: a trade first, the gain comes later"
    if any(EV1._mate_in_one(b) is not None for b in line.boards[2:6:2]) or BD._mate_next(line.boards[1]) is not None:
        return "a mate threat (back rank or other)"
    return "other"


def main() -> int:
    a = sys.argv[1:]
    which, half = (a + ["his", "A"][len(a):])[:2]
    said = {}
    if len(a) > 2:
        said = {(x["key"], x["ply"]): "sentence" in x["out"] for i in (0, 1) for x in map(json.loads, open(K.DATA / f"said.{a[2]}.{i}.jsonl"))}
    R = [r for r in silent(which, half) if r["column"] != K.COLUMNS[4]]
    out = [f"CHAIN-1 B, {time.strftime('%F %T')}: {which}, half {half}: {len(R)} silent mistakes and blunders where two points or more go within four moves, by kind"
           + (f"; said: by the run {a[2]}" if said else "")]
    for col in K.COLUMNS[:4]:
        c, p, s = Counter(), Counter(), Counter()
        for r in R:
            if r["column"] == col:
                k = code(r)
                c[k] += 1
                p[k] += r["loss"] or 0
                s[k] += said.get((r["key"], r["ply"]), False)
        out.append(f"\n== {col}: {sum(c.values())}, {sum(p.values()):.1f} points")
        out += [f"  {n:4d}  {p[k]:5.1f}  {k}" + (f"  (said {s[k]})" if said else "") for k, n in c.most_common()]
    text = "\n".join(out)
    (K.SCRATCH / f"b_kinds.{which}.{half}.out").write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

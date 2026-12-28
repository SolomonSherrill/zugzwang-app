"""SHIP-3 F: how often a move that simply gives a piece away has a sentence (What's new's first line). No engine: CHAIN-1's stored studies of his games and QUIET-1's Lichess games.

    python tools/ship3/given.py RUN ...        # judged runs of tools/chain1/run.py (CHAIN-1's last: a19 b19 la19 lb19); review/scratch/ship3/given.out

"Simply gives a piece away": a mistake or blunder after which the engine's best reply takes a knight, bishop, rook or queen, and when the exchange on that square is over, and still at
the end of the stored line, the mover is down three points or more against before the move (the piece the move itself took counted)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.chain1 import common as K  # noqa: E402

SCRATCH = K.ROOT / "review" / "scratch" / "ship3"


def given(r: dict) -> bool:
    from zugzwang.core.cost import events1 as EV1
    from zugzwang.core.chain import prove as PR
    b0 = chess.Board(r["fen"])
    me = b0.turn
    if not r["after"]:
        return False
    b1 = b0.copy(stack=False)
    b1.push_uci(r["uci"])
    x = chess.Move.from_uci(r["after"][0])
    if x not in b1.legal_moves or not b1.is_capture(x) or b1.is_en_passant(x) or b1.piece_type_at(x.to_square) == chess.PAWN:
        return False
    before = EV1.balance(b0, not me)
    return min(PR.settled(b1, r["after"][:1], not me), PR.settled(b1, r["after"], not me)) - before >= 3


def main(runs: list[str]) -> int:
    said = {}
    for run in runs:
        for p in sorted(K.DATA.glob(f"said.{run}.[0-9].jsonl")):
            for r in map(json.loads, open(p)):
                if "sentence" in r["out"]:
                    said[str(r["key"]), r["ply"]] = r["out"]["sentence"]
    silent = {(str(r["key"]), r["ply"]): r for w in ("his", "li") for i in (0, 1) for r in K.rows(f"silent.{w}.{i}")}
    from tools.chain1 import study as ST
    from tools.why0 import common as W
    want: dict = {}
    for r in K.rows("b13"):
        if r["corpus"] == "his" and r["whose"] == "his" and r["label"] in ("blunder", "mistake"):
            want.setdefault(str(r["key"]), {})[r["ply"]] = r["card"]
    his = []
    for run in W.owner_runs(K.C.COPY):
        if str(run[2]) in want:
            g = W.owner_game(run, K.C.COPY)
            by = {m.ply: m for m in g.plies}
            his += [{**ST.row(by, p, g.final_lines), "key": str(run[2]), "card": c} for p, c in want[str(run[2])].items()]
    out = [f"SHIP-3 F, {time.strftime('%F %T')}: mistakes and blunders that simply give a piece away, and those with no sentence"]
    left = []
    for what, R in (("his games", his), ("Lichess", K.rows("cards.li"))):
        got = [r for r in R if given(r)]
        k = lambda r: (str(r["key"]), r["ply"])                                                 # noqa: E731
        now = [r for r in got if k(r) in silent and not r.get("card")]
        on = [r for r in now if k(r) not in said]
        out.append(f"{what}: {len(R)} mistakes and blunders, {len(got)} simply give a piece away; no sentence today {len(now)}, with the tactics sentences on {len(on)} "
                   f"({1 - len(on) / len(got):.1%} have one)")
        left += [(what, r) for r in on]
    for what, r in left[:40]:
        b = chess.Board(r["fen"])
        out.append(f"  {what}\t{r['key']}\t{r['ply']}\t{K.san_line(r['fen'], [r['uci'], *r['after']], 7)}\t{b.fen()}")
    (SCRATCH / "given.out").write_text("\n".join(out) + "\n")
    print("\n".join(out[:12]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

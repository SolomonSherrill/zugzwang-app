"""EFFECTS-1 B (F8) and C: the card each ply shows, and the move before it (EVAL.md "EFFECTS-1"). No engine.

    python tools/effects1/cards.py        # writes .work/effects1/cards.jsonl and prints the counts

For every game the moves come from (his games on EVAL-0's copy, the run EVAL-0 and WHY-0 read: `owner_runs`; the Lichess sample's
analysed games), for every ply: the card `build_card` makes as `rpc_explain_move` calls it (the card module's switches as main has them),
its source and sentence, or none; and the move before the ply (for C's "plain recapture").
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(
    __import__("os").path.abspath(__file__)))))

from tools.effects1 import common as E  # noqa: E402

import chess  # noqa: E402


def _cards(g) -> list[dict]:
    from zugzwang.core.brilliant_backfill import only_move_sentence
    from zugzwang.core.card import build_card
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.explain_text import UNKNOWN_SIDE
    rows = g.rows
    out = []
    prev = None
    for m in g.plies:
        b = chess.Board(m.fen_before)
        colour = "white" if b.turn else "black"
        side = (g.player or UNKNOWN_SIDE) if g.source == "owner" else UNKNOWN_SIDE
        card, err = None, None
        try:
            full = explain_ply_full(rows, m.ply, side, final_lines=g.final_lines)
            card = build_card(rows, m.ply, side, full, depth=g.depth, final_lines=g.final_lines,
                              extra=only_move_sentence(m), record=g.record_for(colour))
        except Exception as e:  # counted, never hidden
            err = f"{type(e).__name__}: {e}"[:200]
        prev_cap = None
        if prev is not None and prev.played_uci:
            pb = chess.Board(prev.fen_before)
            pm = chess.Move.from_uci(prev.played_uci)
            if pb.is_capture(pm):
                prev_cap = chess.square_name(pm.to_square)
        out.append({"key": g.key, "ply": m.ply, "card": (card or {}).get("sentence") if card else None,
                    "source": (card or {}).get("source") if card else None, "err": err,
                    "prev_uci": prev.played_uci if prev is not None else None, "prev_capture_on": prev_cap})
        prev = m
    return out


def _owner(row):
    from tools.why0 import common as W
    return _cards(W.owner_game(row, E.COPY))


def _lichess(line):
    from zugzwang.core.db.model import MoveAnalysis
    from zugzwang.core import coach as CO, timeline as TL
    from tools.why0 import common as W
    d = json.loads(line)
    if d.get("error"):
        return []
    plies = [MoveAnalysis(**m) for m in d["plies"]]
    recs = {}
    for colour in ("white", "black"):
        c = d["coach"][colour]
        recs[colour] = TL.compute_run(plies, d["final_lines"], run=0, depth=d["depth"],
                                      moments=CO.moments_from_json(c["moments"]),
                                      null_results=json.loads(c["null"]) if c["null"] else None)
    return _cards(W.Game(d["id"], "lichess", W.half(d["id"]), plies, d["final_lines"], d["depth"], recs))


def main() -> int:
    from tools.why0 import common as W
    E.refuse_live(E.COPY)
    E.DATA.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    runs = W.owner_runs(E.COPY)
    lines = [l for l in open(E.LICHESS)]
    n = errs = with_card = 0
    by_source = {}
    with open(E.DATA / "cards.jsonl", "w") as f, ProcessPoolExecutor(E.WORKERS, initializer=os.nice, initargs=(5,)) as ex:
        for tag, fn, its in (("his games", _owner, runs), ("Lichess", _lichess, lines)):
            k = c = 0
            for res in ex.map(fn, its, chunksize=8):
                for r in res:
                    f.write(json.dumps(r) + "\n")
                    n += 1
                    k += 1
                    errs += r["err"] is not None
                    c += r["card"] is not None
            by_source[tag] = (len(its), k, c)
            with_card += c
    for tag, (g, k, c) in by_source.items():
        print(f"{tag}: games {g}, plies {k}, a card at {c} ({c / max(k, 1):.3f})")
    print(f"plies {n}; a card {with_card}; errors {errs}; {time.time() - t0:.0f}s with {E.WORKERS} workers, load {E.load_avg()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

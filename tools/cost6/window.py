"""COST-6 Z2, as changed (decided for the owner): the fresh mistakes analysed at depth 14 with the plies around them only, not the whole game.

    python tools/cost6/window.py N [--new]     # the next N looked-at mistakes with a draft (--new: of COST-6 D's kinds): .work/xp/COST-6/oct.windows.jsonl

220 whole games gave 38 sentences, too few for the rounds. The app's own analyser (`analysis.analyze_game_plies`: depth 14, one thread, the book, the labels) runs on
the game from one or two plies before the mistake to three after it; the phase is the look's (Lichess's divider on the whole game). What a whole-game run adds is
the engine's hash from the plies before: a label can differ at its threshold.
"""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost6 import analyse as AL  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6.look import order  # noqa: E402

OUT = C.DATA / "oct.windows.jsonl"


def pgn_window(g: dict, i: int) -> tuple[str, int]:
    """The game from an even ply (White to move, as the analyser counts) before *i* to three plies after it, and that ply."""
    import chess.pgn

    from tools.why0 import analyse_lichess as AN
    game = chess.pgn.read_game(__import__("io").StringIO(AN.pgn_of(g)))
    moves = list(game.mainline_moves())
    s = max(0, (i - 1) - (i - 1) % 2)
    b = chess.Board()
    for m in moves[:s]:
        b.push(m)
    w = chess.pgn.Game()
    for k, v in game.headers.items():
        w.headers[k] = v
    w.setup(b.copy(stack=False))
    node = w
    for m in moves[s:i + 4]:
        node = node.add_variation(m)
    return str(w), s


def one(job: tuple[dict, int]) -> dict:
    from tools.cost5.population import game_moves
    from tools.why0 import analyse_lichess as AN
    from tools.why0 import common as W
    from zugzwang import config
    from zugzwang.core import labelling, review_extras
    from zugzwang.core.analysis import analyze_game_plies
    g, i = job
    t0 = time.monotonic()
    pgn, s = pgn_window(g, i)
    plies, final = [], []
    for ev in analyze_game_plies(AN.ENGINE, pgn, config.ANALYSIS_STANDARD_DEPTH, openings=AN.BOOK, ratings=labelling.game_ratings("lichess", AN.pgn_of(g))):
        if ev[0] == "ply":
            if ev[3].ply < len(plies):
                plies[ev[3].ply] = ev[3]
            else:
                plies.append(ev[3])
        elif ev[0] == "done":
            final = ev[2]
        elif ev[0] in ("error", "engine_died"):
            return {"id": g["id"], "ply": i, "error": str(ev[1:])}
    keep = review_extras.phase_of_plies
    review_extras.phase_of_plies = lambda fens: ["middlegame"] * len(fens)
    try:
        colour = "white" if i % 2 == 0 else "black"
        got = [x for x in game_moves(W.Game(g["id"], "lichess", W.half(g["id"]), plies, final, config.ANALYSIS_STANDARD_DEPTH, {}), colour, "oct") if x["ply"] == i - s]
    finally:
        review_extras.phase_of_plies = keep
    for x in got:
        x["ply"] = i
    return {"id": g["id"], "ply": i, "moves": got, "label": plies[i - s].classification if len(plies) > i - s else None, "s": round(time.monotonic() - t0, 2),
            "plies": [dataclasses.asdict(m)["classification"] for m in plies]}


def main() -> int:
    n, new = int(sys.argv[1]), "--new" in sys.argv
    from zugzwang.core.cost import allowed as A
    done = {(x["id"], x["ply"]) for x in C.rows(OUT)} if OUT.exists() else set()
    whole = {json.loads(ln)["id"] for ln in open(C.ANALYSED)}
    jobs = []
    for x in sorted(C.rows(C.LOOK), key=lambda x: order(x["id"])):
        if x["id"] in whole:
            continue
        for it in x["items"]:
            d = AL.drafts({"items": [it]})
            if (x["id"], it["ply"]) not in done and d and (not new or d[0] in A.NEW_KINDS):
                jobs.append((x["id"], it["ply"], d[0]))
    want = jobs[:n]
    by = {g["id"]: g for g in C.rows(C.FRESH) if g["id"] in {j[0] for j in want}}
    print(f"window: {len(done)} done, {len(jobs)} drafts left ({dict(Counter(j[2] for j in jobs))}), {len(want)} now, {C.now()}, load {C.load_avg()}", flush=True)
    t0, sec, lab = time.time(), 0.0, Counter()
    ex = ProcessPoolExecutor(C.WORKERS, initializer=AL._init)
    with open(OUT, "a") as f:
        for r in ex.map(one, [(by[a], p) for a, p, _d in want], chunksize=2):
            f.write(json.dumps(r) + "\n")
            f.flush()
            sec += r.get("s", 0)
            lab[r.get("error") and "error" or r["label"]] += 1
    print(f"  labels {dict(lab)}; engine processes' seconds {sec:.0f}; {time.time() - t0:.0f} s, {C.now()}", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""COST-6 F: more fresh opening and endgame mistakes for the cells his half B left short (Mo, Me): October games not analysed whole, one mistake a game by
Lichess's own evaluations (0.10 or more of win probability), analysed at depth 14 with the plies around it (tools/cost6/window.py's way), added to cells.items.jsonl.

    python tools/cost6/cellwindow.py Mo N        # the next N games by sha1("cost6-cellpick:" + id); Me: the endgame
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import analyse as AL  # noqa: E402
from tools.cost6 import cells as F  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6.look import DROP, _ev  # noqa: E402
from tools.cost6.window import pgn_window  # noqa: E402

DONE = C.DATA / "cellwindow.done.jsonl"
PHASE = {"Mo": "opening", "Me": "endgame"}


def pick(g: dict, phase: str) -> int | None:
    """The game's first mistake in *phase* (the phase by the divider on the whole game)."""
    import chess

    from zugzwang.core.classification import win_prob
    from zugzwang.core.review_extras import phase_of_plies
    bad = []
    for i in range(1, len(g["san"])):
        a, z = _ev(g["ev"][i - 1]), _ev(g["ev"][i]) if i < len(g["ev"]) else None
        if a is None or z is None:
            continue
        w = 1 if i % 2 == 0 else -1
        p = [win_prob(*(None if v is None else v * w for v in e)) for e in (a, z)]
        if p[0] - p[1] >= DROP:
            bad.append(i)
    if not bad:
        return None
    b, fens = chess.Board(), []
    for s in g["san"]:
        fens.append(b.fen())
        b.push_san(s)
    ph = phase_of_plies(fens)
    return next((i for i in bad if ph[i] == phase), None)


def one(job: tuple[dict, str]) -> dict:
    from tools.why0 import analyse_lichess as AN
    from tools.why0 import common as W
    from zugzwang import config
    from zugzwang.core import labelling, review_extras
    from zugzwang.core.analysis import analyze_game_plies
    g, cell = job
    i = pick(g, PHASE[cell])
    if i is None:
        return {"id": g["id"], "cell": cell, "ply": None}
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
            return {"id": g["id"], "cell": cell, "ply": i, "error": str(ev[1:])}
    keep = review_extras.phase_of_plies
    review_extras.phase_of_plies = lambda fens: [PHASE[cell]] * len(fens)
    try:
        got = [x for x in F.of_game(W.Game(g["id"], "lichess", 1, plies, final, config.ANALYSIS_STANDARD_DEPTH, {}), "white" if i % 2 == 0 else "black", "oct") if x["ply"] == i - s]
    finally:
        review_extras.phase_of_plies = keep
    for x in got:
        x["ply"] = i
    return {"id": g["id"], "cell": cell, "ply": i, "items": got, "s": round(time.monotonic() - t0, 2)}


def main() -> int:
    cell, n = sys.argv[1], int(sys.argv[2])
    used = {json.loads(ln)["id"] for ln in open(C.ANALYSED)} | {x["id"] for x in C.rows(C.DATA / "oct.windows.jsonl")}
    used |= {x["id"] for x in C.rows(DONE)} if DONE.exists() else set()
    gs = sorted((g for g in C.rows(C.FRESH) if g["id"] not in used), key=lambda g: C.sha("cost6-cellpick:" + g["id"]))
    t0, sec, k = time.time(), 0.0, Counter()
    ex = ProcessPoolExecutor(C.WORKERS, initializer=AL._init)
    with open(DONE, "a") as d, open(F.ITEMS, "a") as f:
        i = 0
        while k["windows"] < n and i < len(gs):
            for r in ex.map(one, [(g, cell) for g in gs[i:i + 64]], chunksize=4):
                d.write(json.dumps({a: r.get(a) for a in ("id", "cell", "ply", "error")}) + "\n")
                k["games"] += 1
                k["windows"] += r["ply"] is not None
                k["errors"] += "error" in r
                sec += r.get("s", 0)
                for x in r.get("items") or []:
                    if cell in x["cells"]:
                        k[f"{cell} items"] += 1
                        f.write(json.dumps(x) + "\n")
            f.flush()
            d.flush()
            i += 64
    print(f"cellwindow {cell}: {dict(k)}; engine processes' seconds {sec:.0f}; {time.time() - t0:.0f} s, {C.now()}, load {C.load_avg()}", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

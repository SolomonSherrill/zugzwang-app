"""COST-5 X3: M5 and I5, his middlegame mistakes and blunders (M5) and inaccuracies and misses (I5), from the stored rows. No engine.

    python tools/cost5/population.py          # .work/xp/COST-5/population.jsonl, one line per move, his games then the Lichess sample

A move is written with today's card, P3's reading of it (no_card / under / explained), its stored lines and scores, and its expected
points lost (POINTS-0's measure). `in` is true for the sets as X3 fixes them (no card or an under-explained one, a stored line after it).
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402

M_LABELS = frozenset({"mistake", "blunder"})
I_LABELS = frozenset({"inaccuracy", "miss"})


def game_moves(g, colour: str, source: str) -> list[dict]:
    import chess

    from tools.cost1 import population as PO
    from zugzwang.core.classification import win_prob
    from zugzwang.core.cost import item as IT
    from zugzwang.core.review_extras import phase_of_plies
    want = chess.WHITE if colour == "white" else chess.BLACK
    rows = None
    by = {m.ply: m for m in g.plies}
    plies = sorted(by)
    phases = dict(zip(plies, phase_of_plies([by[p].fen_before for p in plies])))
    g.player = colour
    out = []
    for m in g.plies:
        if m.classification not in M_LABELS | I_LABELS or m.is_book or not m.played_uci or phases[m.ply] != "middlegame":
            continue
        if chess.Board(m.fen_before).turn != want:
            continue
        if rows is None:
            rows = g.rows
        today, src = PO.today(g, rows, m)
        drop = IT.drop_pawns(m)
        kind = "no_card" if not today else ("under" if IT.under_explained(today, drop) else "explained")
        after = PO.reply_line(g, rows, m.ply)
        nxt = by.get(m.ply + 1)
        out.append({
            "key": g.key, "ply": m.ply, "colour": colour, "source": source, "half": C.half(g.key),
            "set": "M5" if m.classification in M_LABELS else "I5", "label": m.classification, "card": kind, "today": today,
            "today_source": src, "drop": drop, "fen": m.fen_before, "uci": m.played_uci, "best": m.best_uci,
            "pv": (m.pv_uci or "").split(), "after": list(after),
            "score_before": [m.score_before_cp, m.score_before_mate], "score_after": [m.score_after_cp, m.score_after_mate],
            "points": round(max(0.0, win_prob(m.score_before_cp, m.score_before_mate)
                                - win_prob(m.score_after_cp, m.score_after_mate)), 5),
            "reply": nxt.played_uci if nxt is not None else None, "reply_label": nxt.classification if nxt is not None else None,
            "reply_best": nxt.best_uci if nxt is not None else (after[0] if after else None),
            "in": kind != "explained" and bool(after), "order": C.item_order(g.key, m.ply)})
    return out


def owner(row) -> list[dict]:
    from tools.why0 import common as W
    try:
        g = W.owner_game(row, C.COPY)
        if g.player not in ("white", "black"):
            return [{"key": g.key, "no_side": True}]
        return game_moves(g, g.player, "his")
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return [{"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-800:], "key": str(row[2])}]


def main() -> int:
    from tools.why0 import common as W
    C.refuse_live(C.COPY)
    runs = W.owner_runs(C.COPY)
    t0 = time.time()
    print(f"population: {len(runs)} of his games, {C.WORKERS} workers, {C.now()}, load {C.load_avg()}", flush=True)
    n: Counter = Counter()
    with open(C.POP, "w") as f, ProcessPoolExecutor(C.WORKERS) as ex:
        def put(items):
            for it in items:
                f.write(json.dumps(it) + "\n")
                n["error" if "error" in it else ("no side" if it.get("no_side") else
                  f"{it['source']} {it['set']} {'in' if it['in'] else 'out: ' + it['card']}")] += 1
        for items in ex.map(owner, runs, chunksize=8):
            put(items)
        g_n = 0
        for g in W.lichess_games(C.LICHESS):
            g_n += 1
            for colour in ("white", "black"):
                g.records = {"white": g.records.get("white"), "black": g.records.get("black")}
                put(game_moves(g, colour, "lichess"))
    print(f"lichess games {g_n}")
    for k, v in sorted(n.items()):
        print(f"  {k}: {v}")
    print(f"done in {time.time() - t0:.0f} s, {C.now()}, load {C.load_avg()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

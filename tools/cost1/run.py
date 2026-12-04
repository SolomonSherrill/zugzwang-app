"""COST-1: today's card, the lines and their events for his moves (EXPLANATIONS.md "COST-1", P1-P6, P9).

    python tools/cost1/run.py --out .work/cost1/items.jsonl                    # every game in the copy (D)
    python tools/cost1/run.py --half A --games 60 --out .work/cost1/sampleA.jsonl   # a seeded sample of half A's games

Stockfish 18 in at most 5 worker processes (P12), each with its own engine (nice 5), its process ID appended to
.work/cost1/pids.txt; the end searches cached per position within a worker. One JSON line per item: the game id and ply, the phase,
the half, the label, the kinds, today's card, the drop, the lines with their events, the end read and what was dropped, and the
time it took.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost1 import common as C  # noqa: E402

_SEARCH = None
_CACHE: dict = {}
_ENGINE = None


def _init() -> None:
    global _SEARCH, _ENGINE
    os.nice(5)
    from tools.cost1 import events as EV
    search, eng = EV.engine_end_search(str(C.STOCKFISH))
    _ENGINE = eng
    with open(C.PIDS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} run.py worker {os.getpid()} stockfish {eng.transport.get_pid()}\n")

    def cached(board):
        k = board.fen()
        if k not in _CACHE:
            _CACHE[k] = search(board)
        return _CACHE[k]
    _SEARCH = cached


def _line_json(rd) -> dict:
    ln = rd.line
    return {"root": ln.root_fen, "ucis": [m.uci() for m in ln.moves], "sans": ln.sans(), "x": "white" if ln.x else "black",
            "events": [{"kind": e.kind, "index": e.index, **e.data} for e in rd.events],
            "end": {"sc": None if rd.end.sc is None else (rd.end.sc if abs(rd.end.sc) != float("inf") else
                                                         (1e9 if rd.end.sc > 0 else -1e9)),
                    "how": rd.end.how, "depth": rd.end.depth},
            "dropped": rd.dropped}


def game_items(row) -> list[dict]:
    """One game's items; an error is returned as a row of its own (counted, never hidden), so the pool always ends."""
    try:
        return _game_items(row)
    except Exception as e:  # noqa: BLE001
        return [{"error": f"{type(e).__name__}: {e}"[:300], "key": str(row[2])}]


def _game_items(row) -> list[dict]:
    from tools.why0 import common as W
    from tools.cost1 import events as EV
    from tools.cost1 import population as PO
    g = W.owner_game(row, C.COPY)
    rows = g.rows
    by_ply = {m.ply: m for m in g.plies}
    out = []
    for it in PO.his_plies(g):
        t0 = time.time()
        m = by_ply[it["ply"]]
        try:
            sentence, source = PO.today(g, rows, m)
        except Exception as e:  # counted, never hidden
            sentence, source = None, f"error: {type(e).__name__}"
        drop = PO.drop_pawns(m)
        it.update({"today": sentence, "today_source": source, "drop": drop, "fen": m.fen_before, "uci": m.played_uci,
                   "best_uci": m.best_uci, "depth": g.depth,
                   "score_before": [m.score_before_cp, m.score_before_mate],
                   "score_after": [m.score_after_cp, m.score_after_mate]})
        if "M" in it["kinds"]:
            it["m_kind"] = "no_card" if not sentence else ("under" if PO.under_explained(sentence, drop) else "explained")
        lines = PO.lines_for(g, rows, m)
        roles = set()
        if "M" in it["kinds"] and it["m_kind"] != "explained":
            roles |= {"punish", "missed"}
        if "C" in it["kinds"]:
            roles.add("missed")
        if "G" in it["kinds"]:
            roles.add("own")
        it["lines"] = {}
        for role in sorted(roles):
            ln = lines.get(role)
            if ln is None:
                continue
            rd = EV.read_line(ln, _SEARCH)
            lj = _line_json(rd)
            for e, ej in zip(rd.events, lj["events"]):
                ej["named"] = EV.named(e, sentence)
            it["lines"][role] = lj
        it["seconds"] = round(time.time() - t0, 4)
        out.append(it)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--half", choices=("A", "B"))
    ap.add_argument("--games", type=int)
    a = ap.parse_args()
    from tools.why0 import common as W
    C.refuse_live(C.COPY)
    C.DATA.mkdir(parents=True, exist_ok=True)
    runs = W.owner_runs(C.COPY)
    if a.half:
        want = 0 if a.half == "A" else 1
        runs = [r for r in runs if C.half(f"friends:{r[2]}" if r[3] == "friends" else str(r[2])) == want]
        runs.sort(key=lambda r: C.sha(f"cost1-game:{r[2]}"))
    if a.games:
        runs = runs[: a.games]
    load0 = C.load_avg()
    t0 = time.time()
    n = 0
    ex = ProcessPoolExecutor(C.WORKERS, initializer=_init)
    errors = 0
    try:
        with open(a.out, "w") as f:
            for res in ex.map(game_items, runs, chunksize=4):
                for it in res:
                    if "error" in it:
                        errors += 1
                        print(f"error in {it['key']}: {it['error']}", file=sys.stderr)
                        continue
                    f.write(json.dumps(it) + "\n")
                    n += 1
    finally:
        print(f"# COST-1 run.py ({time.strftime('%Y-%m-%d')}): games {len(runs)}, items {n}, games with an error {errors}, "
              f"{time.time() - t0:.0f} s with {C.WORKERS} workers; load at the start {load0}, at the end {C.load_avg()}")
    with open(C.PIDS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} run.py done: its workers ended (their engines exit with their pipes)\n")
    # python-chess's engine thread keeps a worker from exiting at the pool's shutdown (tools/why0/common.finish)
    W.finish(ex)
    return 0


if __name__ == "__main__":
    sys.exit(main())

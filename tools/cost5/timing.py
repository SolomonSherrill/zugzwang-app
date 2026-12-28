"""COST-5 E: the time per move of the move's cost with M5 in the app, with the load (EXPLANATIONS.md "COST-5"). Only while no gate runs.

    python tools/cost5/timing.py [--moves 60]

Two seeded samples (sha1("cost5-timing:" + game id + ":" + ply)) of his M5 moves in the shared copy: 60 as they come, and 60 whose sentence
needs its test (the only ones COST-5 makes the engine work for). Each is run as the app runs it, one after another: the dispatch thread's part
(`item.read_item`, `pending`, and `say` where nothing is pending; not today's card, which the app makes anyway) and, where a search is needed,
the sidecar's own CostRunner on Stockfish 18 (one thread, 16 MB, nice 5), from submit to the `move_cost` event. "test only" is the same move
with COST-3's reads left out: COST-5's own share.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import statistics
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sidecar"))

from tools.cost5 import common as C  # noqa: E402


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]


def line(lab: str, xs: list[float]) -> str:
    return f"  {lab}: median {statistics.median(xs):.3f} s, p95 {q(xs, .95):.3f} s, max {max(xs):.3f} s over {len(xs)}" if xs else f"  {lab}: none"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--moves", type=int, default=60)
    a = ap.parse_args()
    lock = C.MAIN / ".work" / "locks" / "gate"
    if lock.exists() and "COST-5 timing" not in (lock / "owner").read_text():
        raise SystemExit("a gate is running: no timing now")   # the run holds the lock itself while it times
    import chess.engine
    from features.cost import CostRunner, present

    from tools.why0 import common as W
    from zugzwang.core.cost import allowed as AL
    from zugzwang.core.cost import item as IT
    xs = [x for x in C.rows(C.POP) if x.get("in") and x["source"] == "his" and x["set"] == "M5"]
    xs.sort(key=lambda x: hashlib.sha1(f"cost5-timing:{x['key']}:{x['ply']}".encode()).hexdigest())
    need = [x for x in xs if AL.reply_stands(x) and "silent" not in AL.draft(x)]
    sets = {"as they come": xs[: a.moves], "needing the test": need[: a.moves]}
    runs = {}
    for row in W.owner_runs(C.COPY):
        runs[f"friends:{row[2]}" if row[3] == "friends" else str(row[2])] = row
    engines = []

    def start():
        eng = chess.engine.SimpleEngine.popen_uci(["nice", "-n", "5", str(C.STOCKFISH)])
        engines.append(eng)
        with open(C.PIDS, "a") as f:
            f.write(f"{C.now()} timing.py stockfish {eng.transport.get_pid()}\n")
        return eng
    got, done = {}, threading.Event()

    def emit(_name, data):
        got[data["key"]] = (time.monotonic(), data)
        done.set()
    print(f"COST-5 timing, {C.now()}: {len(xs)} M5 moves of his, {len(need)} of them need the test; load at the start {C.load_avg()}")
    warm = CostRunner(engine_starter=start, emit=emit)
    warm._engine_now()                                        # the engine's start-up is the app's first pending move's, not every move's
    try:
        for lab, sample in sets.items():
            disp, back, own, said = [], [], [], 0
            rows = []
            for x in sample:
                g = W.owner_game(runs[x["key"]], C.COPY)
                by_ply = {m.ply: m for m in g.plies}
                row = [x["key"], x["ply"]]
                for only in (False, True):
                    t0 = time.monotonic()
                    it = IT.read_item(by_ply, x["ply"], g.final_lines, g.player, x["today"])
                    if only:
                        it["lines"], it["sets"] = {}, ["M5"]
                    pend = IT.pending(it)
                    if not pend:
                        texts = present({"item": it}, IT.say(it))
                    t1 = time.monotonic()
                    dt = 0.0
                    if pend:
                        key = f"{x['key']}:{x['ply']}:{only}"
                        done.clear()
                        warm._tests.clear()                   # each run makes its own searches
                        warm.submit({"key": key, "cache": ("t", key), "item": it})
                        done.wait(120)
                        t2, texts = got[key]
                        dt = t2 - t1
                    if only:
                        own.append(dt) if pend else None
                    else:
                        disp.append(t1 - t0)
                        back.append(dt) if pend else None
                        said += bool(texts.get("sentence"))
                    row.append(f"{t1 - t0:.4f}+{dt:.3f}")
                rows.append(row)
            print(f"{lab}: {len(sample)} moves, {said} said")
            print(line("the dispatch thread's part", disp))
            print(line("the background, submit to event (COST-3's reads and the test)", back))
            print(line("the background, the test only", own))
            for r in rows:
                print(f"    {r[0]} ply {r[1]} {r[2]} test only {r[3]}")
    finally:
        warm.shutdown()
        time.sleep(0.5)
        for e in engines:
            try:
                e.quit()
            except Exception:  # noqa: BLE001
                pass
    print(f"load at the end {C.load_avg()}, {C.now()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""COST-4 E: the time per move of the move's cost for COST-4's sets in the app, measured with the load (EXPLANATIONS.md "COST-4 E").

    python tools/cost4/timing.py [--moves 60]

tools/cost3/timing.py's way, for COST-4's sets: a seeded sample (sha1("cost4-timing:" + game id + ply)) of his moves the app now asks a
cost for, G (a good move with a second stored line) or C (a missed chance where M does not speak), from COST-4's items
(.work/cost4/items4.jsonl: the stored lines, as the app reads them, by the roles the app builds; their reads cleared). Each is run as the app runs it, one after another as a user steps through moves: the part
on the dispatch thread (`item.pending`, `item.say` where nothing is pending) and, where a read is needed, the sidecar's own CostRunner
(sidecar/features/cost.py) on Stockfish 18 (one thread, 16 MB, nice 5; its process ID in .work/cost4/pids.txt), from submit to the
`move_cost` event. Prints every move (platform game id and ply) and the summary with the load (1, 5, 15 min) at the start and the end.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sidecar"))

from tools.cost4 import common as C  # noqa: E402

PIDS = C.PIDS


def app_sets(o: dict) -> list[str]:
    """The sets the app gives the move (`item.read_item`'s rule) where one is COST-4's; else none (COST-3's are timed by its tool)."""
    from zugzwang.core.cost import item as IT
    m = "M" in o["kinds"] and o.get("m_kind") != "explained" and o["phase"] in IT.M_PHASES
    out = (["M"] if m else []) + (["L"] if "L" in o["kinds"] else [])
    if "C" in o["kinds"] and not m:
        out.append("C")
    if "G" in o["kinds"] and o.get("second"):
        out.append("G")
    return out if {"C", "G"} & set(out) else []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--moves", type=int, default=60)
    a = ap.parse_args()
    import chess.engine
    from features.cost import CostRunner, present  # the sidecar's own runner
    from zugzwang.core.cost import item as IT
    items = []
    with open(C.ITEMS4) as f:
        for ln in f:
            o = json.loads(ln)
            s = app_sets(o)
            if s:
                items.append((C.sha(f"cost4-timing:{o['key']}:{o['ply']}"), o, s))
    items.sort(key=lambda x: x[0])
    items = items[: a.moves]
    PIDS.parent.mkdir(parents=True, exist_ok=True)
    engines = []

    def start():
        eng = chess.engine.SimpleEngine.popen_uci(["nice", "-n", "5", str(C.STOCKFISH)])
        engines.append(eng)
        with open(PIDS, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} cost4 timing.py stockfish {eng.transport.get_pid()}\n")
        return eng
    got: dict = {}
    done = threading.Event()

    def emit(name, data):
        got[data["key"]] = (time.monotonic(), data)
        done.set()
    runner = CostRunner(engine_starter=start, emit=emit)
    load0 = C.load_avg()
    rows = []
    t_all = time.time()
    try:
        for _h, o, sets in items:
            it = {k: v for k, v in o.items() if k != "lines"}
            it["sets"] = sets
            roles = ({"punish", "missed"} if {"M", "L", "C"} & set(sets) else set()) | ({"own"} if "G" in sets else set())
            it["lines"] = {r: {"root": lj["root"], "ucis": lj["ucis"], "x": lj["x"], "sc": None, "sc_how": None, "stable": None}
                           for r, lj in o["lines"].items() if r in roles}
            key = f"{o['key']}:{o['ply']}"
            t0 = time.monotonic()
            pend = IT.pending(it)
            if not pend:
                texts = present({"item": it}, IT.say(it))
                t1 = time.monotonic()
                rows.append((o["key"], o["ply"], "+".join(sets), "at once", t1 - t0, 0.0, bool(texts["sentence"] or texts["line"])))
                continue
            t1 = time.monotonic()
            done.clear()
            runner.submit({"key": key, "cache": ("timing", key), "item": it})
            done.wait(300)
            t2, data = got.get(key, (time.monotonic(), {}))
            rows.append((o["key"], o["ply"], "+".join(sets), "pending", t1 - t0, t2 - t1,
                         bool(data.get("sentence") or data.get("line"))))
    finally:
        runner.shutdown()
        time.sleep(0.5)
        for e in engines:
            try:
                e.quit()
            except Exception:
                pass
        with open(PIDS, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} cost4 timing.py done: its engines quit\n")
    load1 = C.load_avg()
    print(f"# COST-4 timing.py ({time.strftime('%Y-%m-%d')}): {len(rows)} moves of his the app asks a COST-4 cost for (seeded "
          f"sha1(\"cost4-timing:\" + game id + ply)), one after another; Stockfish 18, one engine, one thread, 16 MB, nice 5")
    print("# game ply set how dispatch_s background_s said")
    for r in rows:
        print(f"{r[0]} ply {r[1]} {r[2]} {r[3]} {r[4]:.4f} {r[5]:.3f} {'said' if r[6] else 'nothing'}")

    def q(xs, p):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else float("nan")
    disp = [r[4] for r in rows]
    bg = [r[5] for r in rows if r[3] == "pending"]
    total = [r[4] + r[5] for r in rows]
    print(f"at once (no search needed): {sum(1 for r in rows if r[3] == 'at once')} of {len(rows)}; pending: {len(bg)}")
    print(f"the dispatch thread's part (no engine): median {statistics.median(disp):.4f} s, p95 {q(disp, 0.95):.4f} s, "
          f"max {max(disp):.4f} s")
    if bg:
        print(f"the background reads, submit to event: median {statistics.median(bg):.2f} s, p95 {q(bg, 0.95):.2f} s, "
              f"max {max(bg):.2f} s over {len(bg)} moves")
    print(f"until the texts, per move: median {statistics.median(total):.2f} s, p95 {q(total, 0.95):.2f} s, max {max(total):.2f} s")
    print(f"{time.time() - t_all:.0f} s in all; the load at the start {load0}, at the end {load1}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

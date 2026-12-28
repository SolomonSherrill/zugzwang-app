"""CHAIN-1 G: the background time a move takes with the switch on, as the sidecar runs it: from submit to the `move_cost` event. SHIP-2's way (tools/ship2/timing.py).

    python tools/chain1/timing.py [--moves 60]        # review/scratch/chain1/timing.out; run it holding the gate's lock

60 of his silent mistakes and blunders (both halves) that the chain has something to prove on, by seed, each run on the desktop's engine (Stockfish 18, one thread, 16 MB, nice 5)
and on the website's own (tools/web0b/full_uci.cjs), with the cost's searches of the same move before the chain's, as in the app. The phone is WEB-0's setting: the website engine's
time on this Mac, times four; no phone was timed."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(HERE), str(HERE / "sidecar")]

from tools.chain1 import common as K  # noqa: E402
from tools.chain1 import table as T  # noqa: E402
from tools.cost5.timing import line  # noqa: E402


def main() -> int:
    n = int(sys.argv[sys.argv.index("--moves") + 1]) if "--moves" in sys.argv else 60
    import chess.engine
    from features.cost import CostRunner

    from tools.cost5 import common as C5
    from tools.why0 import common as W
    from zugzwang import config
    from zugzwang.core.chain import app as CH
    from zugzwang.core.cost import item as IT
    config.CHAIN = True
    runs = {str(r[2]): r for r in W.owner_runs(K.C.COPY)}
    R = sorted((r for r in T.silent("his") if r["key"] in runs), key=lambda r: K.order("chain1-timing", r["key"], r["ply"]))
    engines, L = [], [f"CHAIN-1 timing, {C5.now()}, load at the start {C5.load_avg()}"]

    def starter(cmd):
        def go():
            e = chess.engine.SimpleEngine.popen_uci(cmd, timeout=60)
            engines.append(e)
            with open(K.DATA / "pids.txt", "a") as f:
                f.write(f"{time.strftime('%F %T')} timing.py {cmd[-1]} {e.transport.get_pid()}\n")
            return e
        return go
    got, done = {}, threading.Event()

    def emit(_, data):
        got[data["key"]] = (time.monotonic(), data)
        done.set()
    desk = CostRunner(engine_starter=starter(["nice", "-n", "5", str(K.C.STOCKFISH)]), emit=emit)
    site = CostRunner(engine_starter=starter(["node", os.environ.get("SHIP2_WEB_UCI", str(HERE / "tools" / "web0b" / "full_uci.cjs")), "single"]), emit=emit)
    ways = [("desktop", desk), ("the website's engine on this Mac", site)]
    secs, disp, rows, asked, said = {w: [] for w, _ in ways}, [], [], 0, 0
    try:
        for _, r in ways:
            r._engine_now()
        for q in R:
            if len(rows) >= n:
                break
            g = W.owner_game(runs[q["key"]], K.C.COPY)
            by = {m.ply: m for m in g.plies}
            asked += 1
            t0 = time.monotonic()
            chain = CH.read(by, q["ply"], g.final_lines, g.player, None)
            disp.append(time.monotonic() - t0)
            if chain is None:
                continue
            item = IT.read_item(by, q["ply"], g.final_lines, g.player, None, None)
            row = [q["key"], q["ply"]]
            for name, runner in ways:
                k = f"{q['key']}:{q['ply']}:{name}"
                done.clear()
                for kept in (runner._tests, runner._end, runner._many):
                    kept.clear()
                t1 = time.monotonic()
                runner.submit({"key": k, "cache": ("t", k), "item": item, "chain": chain})
                done.wait(300)
                if "error" in got[k][1]:
                    raise SystemExit(f"{k}: {got[k][1]['error']}")
                secs[name].append(got[k][0] - t1)
                row.append(f"{secs[name][-1]:.3f}")
            said += bool(got[k][1].get("sentence"))
            rows.append(row)
        L.append(f"{asked} of his silent mistakes and blunders asked for, by seed; {len(rows)} had something to prove, {said} of them said")
        L.append(line("the dispatch thread's part (reading the item)", disp))
        for name in secs:
            L.append(line(f"{name}, submit to event", secs[name]))
        L.append(line("the phone setting (the website's engine, times four)", [4 * x for x in secs[ways[1][0]]]))
        L.append("game, ply: " + "; ".join(w for w, _ in ways))
        L += ["  " + " ".join(map(str, r)) for r in rows]
    finally:
        desk.shutdown()
        site.shutdown()
        time.sleep(0.5)
        for e in engines:
            try:
                e.quit()
            except Exception:  # noqa: BLE001
                pass
    L.append(f"load at the end {C5.load_avg()}, {C5.now()}")
    (K.SCRATCH / "timing.out").write_text("\n".join(L) + "\n")
    print("\n".join(L[:7]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

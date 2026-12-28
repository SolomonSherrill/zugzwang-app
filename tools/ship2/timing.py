"""SHIP-2 C: the background time per move of the move's cost with all its sets on (M, L, M5), as the sidecar runs it: from submit to the `move_cost` event.

    python tools/ship2/timing.py [--moves 60]        # review/scratch/ship2/timing.out

60 of his bad moves that need a search, by sha1("ship2-timing:" + game id + ":" + ply), each run three ways: every set on the desktop (Stockfish 18, one thread,
16 MB, nice 5), M5 alone on the desktop (what a packaged build ran before), every set on the website's own engine (tools/web0b/full_uci.cjs, the files the browser
loads). The phone is WEB-0's setting: four times slower than this Mac (tools/bril6/web_deep.py), so its figures are the website engine's times four, not a phone's.
Also the dispatch thread's part, which no search is in. Only while no gate runs."""
from __future__ import annotations

import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [HERE, os.path.join(HERE, "sidecar")]

from tools.cost5.timing import line  # noqa: E402
from tools.ship2 import common as S2  # noqa: E402


def main() -> int:
    n = int(sys.argv[sys.argv.index("--moves") + 1]) if "--moves" in sys.argv else 60
    if (S2.C.MAIN / ".work" / "locks" / "gate").exists():
        raise SystemExit("a gate is running: no timing now")
    import chess.engine
    from features.cost import CostRunner, present

    from tools.cost5 import common as C5
    from tools.why0 import common as W
    from zugzwang.core.cost import item as IT
    web = os.environ.get("SHIP2_WEB_UCI", os.path.join(HERE, "tools", "web0b", "full_uci.cjs"))
    runs = {str(r[2]): r for r in W.owner_runs(S2.C.COPY)}
    cards = {(r["key"], r["ply"]): r for r in S2.rows("b13") if r["corpus"] == "his"}
    order = sorted((k for k, r in cards.items() if r["label"] in IT.BAD and k[0] in runs), key=lambda k: S2.order("ship2-timing", k[0], k[1]))
    engines, L = [], [f"SHIP-2 timing, {C5.now()}, load at the start {C5.load_avg()}"]

    def starter(cmd):
        def go():
            e = chess.engine.SimpleEngine.popen_uci(cmd, timeout=60)
            engines.append(e)
            with open(S2.DATA / "pids.txt", "a") as f:
                f.write(f"{time.strftime('%F %T')} timing.py {cmd[-1]} {e.transport.get_pid()}\n")
            return e
        return go
    got, done = {}, threading.Event()

    def emit(_name, data):
        got[data["key"]] = (time.monotonic(), data)
        done.set()
    desk = CostRunner(engine_starter=starter(["nice", "-n", "5", str(S2.C.STOCKFISH)]), emit=emit)
    site = CostRunner(engine_starter=starter(["node", web, "single"]), emit=emit)
    ways = [("desktop, every set", desk, {"M", "L", "M5"}), ("desktop, M5 alone (a packaged build before)", desk, {"M5"}), ("the website's engine on this Mac", site, {"M", "L", "M5"})]
    secs = {w[0]: [] for w in ways}
    disp, rows, seen, at_once = [], [], 0, 0
    try:
        for r in ways:
            r[1]._engine_now()
        for key, ply in order:
            if len(rows) >= n:
                break
            g = W.owner_game(runs[key], S2.C.COPY)
            by_ply = {m.ply: m for m in g.plies}
            c = cards[(key, ply)]
            row = [key, ply]
            for name, runner, sets in ways:
                IT.SETS = frozenset(sets)
                t0 = time.monotonic()
                it = IT.read_item(by_ply, ply, g.final_lines, g.player, c["card"], c["source"])
                pend = it is not None and IT.pending(it)
                if it is not None and not pend:
                    present({"item": it}, IT.say(it))
                t1 = time.monotonic()
                if name == ways[0][0]:
                    seen += 1
                    disp.append(t1 - t0)
                    if not pend:
                        at_once += 1
                        break
                if not pend:
                    row.append("-")
                    continue
                k = f"{key}:{ply}:{name}"
                done.clear()
                runner._tests.clear()
                runner._end.clear()
                runner.submit({"key": k, "cache": ("t", k), "item": it})
                done.wait(300)
                if "error" in got[k][1]:
                    raise SystemExit(f"{k}: {got[k][1]['error']}")
                secs[name].append(got[k][0] - t1)
                row.append(f"{secs[name][-1]:.3f}")
            else:
                rows.append(row)
        L.append(f"{seen} of his bad moves asked for, by seed; {at_once} answered at once with no search; {len(rows)} needed one")
        L.append(line("the dispatch thread's part, every set", disp))
        for name in secs:
            L.append(line(f"{name}, submit to event", secs[name]))
        L.append(line("the phone setting (the website's engine, times four)", [4 * x for x in secs[ways[2][0]]]))
        L.append("game, ply: " + "; ".join(w[0] for w in ways))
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
    (S2.SCRATCH / "timing.out").write_text("\n".join(L) + "\n")
    print("\n".join(L[:9]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

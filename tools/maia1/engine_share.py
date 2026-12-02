"""MAIA-1B D: does Maia slow the engine? Stockfish's nodes per second alone and while Maia works, at Maia's thread counts.

    .venv/bin/python tools/maia1/engine_share.py --models <dir> [--threads 1 2 4] [--engines 1 4] [--reps 3]

For each number of engines (1: live play; 4: the bulk budget on this Mac, config.ENGINE_BUDGET_CORES) that many
`stockfish bench 16 1 13` (16 MB hash, one thread each, depth 13, the bench positions) run side by side; the result is
the median over --reps of their total nodes per second. Then the same while a sidecar (tools/maia1/speed.py's Client,
a temporary home, Maia on) predicts batches of 64 positions of 23M without a pause, at each thread count. One JSON line
per row; the load average with each.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.maia1.speed import SET, Client, temp_env  # noqa: E402
from zugzwang.core.engine_locator import find_stockfish  # noqa: E402


def bench(sf: str, engines: int) -> int:
    procs = [subprocess.Popen([sf, "bench", "16", "1", "13"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True) for _ in range(engines)]
    total = 0
    for p in procs:
        out = p.communicate()[0]
        total += int(re.search(r"Nodes/second\s*:\s*(\d+)", out).group(1))
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True)
    ap.add_argument("--threads", nargs="+", type=int, default=[1, 2, 4])
    ap.add_argument("--engines", nargs="+", type=int, default=[1, 4])
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--stockfish", help="the engine (default: the app's, engine_locator.find_stockfish)")
    ap.add_argument("--priority", nargs="+", default=[None],
                    help="Maia's thread's class for each Maia row (utility, background, none; default: the app's)")
    a = ap.parse_args()
    sf = a.stockfish or str(find_stockfish())
    games = [json.loads(ln) for ln in SET.read_text().splitlines() if '"batch": true' in ln]

    def row(engines: int, maia_threads: int | None) -> dict:
        nps = []
        for _ in range(a.reps):
            nps.append(bench(sf, engines))
        return {"engines": engines, "maia_threads": maia_threads, "nps_median": int(statistics.median(nps)),
                "nps": nps, "load": [round(v, 2) for v in os.getloadavg()]}

    for engines in a.engines:
        print(json.dumps(row(engines, None)), flush=True)
        for t, prio in [(t, p) for t in a.threads for p in a.priority]:
            tmp = Path(tempfile.mkdtemp(prefix="zugzwang-maia-share-"))
            env = temp_env(tmp / "home", t)
            if prio is not None:
                env["ZUGZWANG_MAIA_PRIORITY"] = "" if prio == "none" else prio
            c = Client([sys.executable, str(Path(__file__).resolve().parents[2] / "sidecar" / "main.py")], env)
            stop = threading.Event()
            done = {"n": 0}
            try:
                c.wait_ready()
                data = Path(c.request("app_info")["dataDir"]).resolve()
                assert (tmp / "home").resolve() in data.parents
                (data / "maia").mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(a.models) / "maia3-23m.npz", data / "maia" / "maia3-23m.npz")
                c.request("maia_predict", {"moves": []})

                def work() -> None:
                    i = 0
                    while not stop.is_set():
                        g = games[i % len(games)]
                        c.request("maia_predict", {"moves": g["moves"], "plies": list(range(64)),
                                                   "white_elo": g["white_elo"], "black_elo": g["black_elo"]})
                        done["n"] += 64
                        i += 1
                th = threading.Thread(target=work, daemon=True)
                th.start()
                r = row(engines, t)
                r["maia_priority"] = c.request("maia_status")["runtime"]["priority"]
                stop.set()
                th.join()
                r["maia_positions_meanwhile"] = done["n"]
                print(json.dumps(r), flush=True)
            finally:
                c.close()
                shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()

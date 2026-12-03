#!/usr/bin/env python3
"""CLEAN-1 B: the sidecar's start and its memory after start, trees side by side (FIXPLAN CLEAN-1-RUN).

    .venv/bin/python tools/clean1/startup.py --db <settled copy> --runs 7 <tree> [<tree> ...]

Each run: a fresh copy of the database (one already settled: a dump's final.db, so no refill runs), the no-engine
sidecar (tools/clean1/noengine.py) spawned, `ping` written at once; the time from the spawn to the `ready` event and
to ping's answer; then, once the start's background work is done (the explorer's games ready, no event for 3 s), the
process's resident memory (ps). The trees take turns run by run, so they share the machine's load. Prints the median
(and range) per tree with the load average at the start and the end.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sidecar_client import Sidecar, prepare_data_dir  # noqa: E402

BOOKS = Path.home() / ".zugzwang" / "books"


def one(code: Path, db: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="clean1-start-") as t:
        tmp = Path(t)
        data = tmp / "data"
        prepare_data_dir(data, BOOKS if BOOKS.exists() else None)
        shutil.copy(db, data / "zugzwang.db")
        sc = Sidecar(code, data / "zugzwang.db", data, tmp / "stderr.log")
        sc.call("ping", timeout=120)
        t_answer = time.perf_counter() - sc.t_spawn
        i, _ = sc.wait_event("ready", 120)
        t_ready = sc.events[i][0] - sc.t_spawn
        try:
            sc.wait_event("explorer_games_ready", 60)
        except TimeoutError:
            pass
        sc.quiet_for(3.0, 120)
        rss = int(subprocess.run(["ps", "-o", "rss=", "-p", str(sc.proc.pid)], capture_output=True, text=True).stdout)
        sc.stop()
        return {"ready_ms": round(t_ready * 1000, 1), "answer_ms": round(t_answer * 1000, 1), "rss_mb": round(rss / 1024, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--runs", type=int, default=7)
    ap.add_argument("--json", type=Path)
    ap.add_argument("trees", nargs="+", type=Path)
    a = ap.parse_args()
    trees = [t.resolve() for t in a.trees]
    load0 = os.getloadavg()
    res: dict[str, list] = {str(t): [] for t in trees}
    for _ in range(a.runs):
        for t in trees:
            res[str(t)].append(one(t, a.db))
    load1 = os.getloadavg()
    out = {"load_start": [round(x, 2) for x in load0], "load_end": [round(x, 2) for x in load1], "runs": a.runs, "trees": {}}
    print(f"load average at the start {out['load_start']}, at the end {out['load_end']}; {a.runs} runs a tree, taking turns")
    for t in trees:
        rs = res[str(t)]
        commit = subprocess.run(["git", "-C", str(t), "rev-parse", "--short=12", "HEAD"], capture_output=True,
                                text=True).stdout.strip()
        summ = {}
        for k in ("ready_ms", "answer_ms", "rss_mb"):
            v = [r[k] for r in rs]
            summ[k] = {"median": statistics.median(v), "min": min(v), "max": max(v)}
        out["trees"][str(t)] = {"commit": commit, "summary": summ, "runs": rs}
        print(f"{commit} ({t.name}): ready {summ['ready_ms']['median']} ms (range {summ['ready_ms']['min']}-"
              f"{summ['ready_ms']['max']}), first answer {summ['answer_ms']['median']} ms ({summ['answer_ms']['min']}-"
              f"{summ['answer_ms']['max']}), memory after start {summ['rss_mb']['median']} MB "
              f"({summ['rss_mb']['min']}-{summ['rss_mb']['max']})")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()

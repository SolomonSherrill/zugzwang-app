"""CONCEPTS-0: the first n fresh Lichess games analysed as the app analyses a game (EXPLANATIONS.md "CONCEPTS-0", D).

    python tools/concepts0/analyse_lichess.py [n=1000] [workers=2]     # .work/xp/CONCEPTS-0/lichess_analysed.jsonl

Stockfish 18 (the app's binary), Threads 1, ANALYSIS_STANDARD_DEPTH, the app's three lines and its book, read only. Games in the order of
sha1("concepts0-pick:" + id). The output is its own cache: a re-run skips the games already in it. WHY-0's tool without the coach's
null searches (nothing here reads them). At most two engine processes. Never a database.
"""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.concepts0 import common as C  # noqa: E402

sys.path.insert(0, str(C.ROOT / "tests"))

OUT = C.DATA / "lichess_analysed.jsonl"
ENGINE = BOOK = None


def games(n: int) -> list[dict]:
    gs = []
    for m in C.DUMPS:
        with open(C.DATA / f"fresh_{m}.jsonl") as f:
            gs += [json.loads(line) for line in f]
    gs.sort(key=lambda g: C.sha("concepts0-pick:" + g["id"]))
    return gs[:n]


def _init() -> None:
    global ENGINE, BOOK
    import chess.engine
    from bookfile import real_book_path

    from zugzwang.core.analysis import configure_engine_for_analysis
    from zugzwang.core.openings import OpeningsBook
    os.nice(5)
    ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    configure_engine_for_analysis(ENGINE)
    ENGINE.configure({"Threads": 1})
    BOOK = OpeningsBook(real_book_path())


def one(g: dict) -> str:
    from tools.why0.analyse_lichess import pgn_of
    from zugzwang import config
    from zugzwang.core import labelling
    from zugzwang.core.analysis import analyze_game_plies
    t0 = time.monotonic()
    pgn = pgn_of(g)
    plies, final = [], []
    for ev in analyze_game_plies(ENGINE, pgn, config.ANALYSIS_STANDARD_DEPTH, openings=BOOK, ratings=labelling.game_ratings("lichess", pgn)):
        if ev[0] == "ply":
            if ev[3].ply < len(plies):
                plies[ev[3].ply] = ev[3]
            else:
                plies.append(ev[3])
        elif ev[0] == "done":
            final = ev[2]
        elif ev[0] in ("error", "engine_died"):
            return json.dumps({"id": g["id"], "error": str(ev[1:])})
    return json.dumps({"id": g["id"], "half": g["half"], "month": g["month"], "we": g["we"], "be": g["be"], "tc": g["tc"], "res": g["res"],
                       "pgn": pgn, "depth": config.ANALYSIS_STANDARD_DEPTH, "plies": [dataclasses.asdict(m) for m in plies],
                       "final_lines": final, "seconds": round(time.monotonic() - t0, 2)})


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    workers = min(2, int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    done = set()
    if OUT.exists():
        with open(OUT) as f:
            done = {json.loads(line)["id"] for line in f if line.endswith("\n")}
    gs = games(n)
    todo = [g for g in gs if g["id"] not in done]
    print(f"{len(gs)} games picked, {len(done)} done, {len(todo)} to analyse; {workers} engines at one thread, load {C.load_avg()}", flush=True)
    t0 = time.monotonic()
    ex = ProcessPoolExecutor(workers, initializer=_init)
    err = 0
    with open(OUT, "a") as f:
        for k, line in enumerate(ex.map(one, todo, chunksize=1), 1):
            err += '"error"' in line[:60]
            f.write(line + "\n")
            f.flush()
            if k % 50 == 0:
                print(f"  {k}/{len(todo)} games, {time.monotonic() - t0:.0f} s, load {C.load_avg()}", flush=True)
    print(f"wall {time.monotonic() - t0:.0f} s; errors {err}; load {C.load_avg()}", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

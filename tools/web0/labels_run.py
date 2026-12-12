"""WEB-0 C3 (WEB.md W9, W10): one sample reviewed by one engine at one depth, as the app reviews a game.

    python tools/web0/labels_run.py <his|lichess> <full|lite> <depth> [workers=4]

Each game: `analysis.analyze_game_plies` (MultiPV 3, the labels and the brilliant and great deep checks inside it) with the
engine configured by `configure_engine_for_analysis` (one thread, 16 MB hash), the book in use read only as the tests read it
(`tests/bookfile.real_book_path`) and the PGN's ratings (`labelling.game_ratings`). Engines: "full" is the app's Stockfish 18
(`stockfish/`, the release binary), "lite" the website's Stockfish 18 lite through `tools/web0/lite_uci.cjs` (the browser's files and
driver, in Node). One JSON line per game in review/scratch/web0/labels/<sample>_<engine>_d<depth>.jsonl (not committed): the rows
(MoveAnalysis as dicts), the final lines, the seconds, and the deep checks' searches and seconds (every search at
BRILLIANT_VERIFY_DEPTH or deeper). A line already there is kept (the run resumes). Never a database."""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import chess.engine  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import labelling  # noqa: E402
from zugzwang.core.analysis import analyze_game_plies, configure_engine_for_analysis  # noqa: E402
from zugzwang.core.openings import OpeningsBook  # noqa: E402

SAMPLES = ROOT / "review" / "scratch" / "web0" / "samples"
OUT = ROOT / "review" / "scratch" / "web0" / "labels"
MAIN = Path.home() / "zugzwang"
FULL = Path(os.environ.get("WEB0_STOCKFISH", MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"))
LITE = ["node", str(ROOT / "tools" / "web0" / "lite_uci.cjs")]


class Timed:
    """The engine, with the deep checks' searches counted and timed."""

    def __init__(self, eng):
        self._e = eng
        self.deep_n = 0
        self.deep_s = 0.0

    def analyse(self, board, limit, **kw):
        deep = (limit.depth or 0) >= C.BRILLIANT_VERIFY_DEPTH
        t0 = time.monotonic()
        try:
            return self._e.analyse(board, limit, **kw)
        finally:
            if deep:
                self.deep_n += 1
                self.deep_s += time.monotonic() - t0

    def __getattr__(self, name):
        return getattr(self._e, name)


ENGINE = None
BOOK = None


def _init(kind: str) -> None:
    global ENGINE, BOOK
    from bookfile import real_book_path
    cmd = [str(FULL)] if kind == "full" else LITE
    ENGINE = chess.engine.SimpleEngine.popen_uci(cmd)
    configure_engine_for_analysis(ENGINE)
    BOOK = OpeningsBook(real_book_path())


def one(g: dict, depth: int) -> str:
    eng = Timed(ENGINE)
    t0 = time.monotonic()
    plies, final = [], []
    for ev in analyze_game_plies(eng, g["pgn"], depth, openings=BOOK, ratings=labelling.game_ratings(g["source"], g["pgn"])):
        if ev[0] == "ply":
            if ev[3].ply < len(plies):
                plies[ev[3].ply] = ev[3]
            else:
                plies.append(ev[3])
        elif ev[0] == "done":
            final = ev[2]
        elif ev[0] in ("error", "engine_died"):
            return json.dumps({"key": g["key"], "error": str(ev[1:])})
    return json.dumps({"key": g["key"], "depth": depth, "seconds": round(time.monotonic() - t0, 2),
                       "deep_searches": eng.deep_n, "deep_seconds": round(eng.deep_s, 2), "engine": ENGINE.id.get("name"),
                       "plies": [dataclasses.asdict(m) for m in plies], "final_lines": final})


def main(sample: str, kind: str, depth: str, workers: str = "4") -> None:
    games = [json.loads(line) for line in (SAMPLES / f"{sample}.jsonl").read_text().splitlines()]
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{sample}_{kind}_d{depth}.jsonl"
    done = set()
    if path.exists():
        done = {json.loads(line)["key"] for line in path.read_text().splitlines() if line.strip()}
    todo = [g for g in games if g["key"] not in done]
    t0 = time.monotonic()
    ex = ProcessPoolExecutor(int(workers), initializer=_init, initargs=(kind,))
    with open(path, "a") as f:
        futs = [ex.submit(one, g, int(depth)) for g in todo]
        for i, fu in enumerate(as_completed(futs), 1):
            f.write(fu.result() + "\n")
            f.flush()
            if i % 20 == 0:
                print(f"{sample} {kind} d{depth}: {i + len(done)}/{len(games)} ({time.monotonic() - t0:.0f} s)", flush=True)
    print(f"{sample} {kind} d{depth}: done, {len(todo)} games in {time.monotonic() - t0:.0f} s with {workers} workers", flush=True)
    # python-chess's engine threads keep a pool worker from exiting: the workers are killed (each engine then reads EOF and
    # exits), and this process leaves without joining them
    for p in list(getattr(ex, "_processes", {}).values()):
        p.kill()
    os._exit(0)


if __name__ == "__main__":
    main(*sys.argv[1:])

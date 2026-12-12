"""WEB-0b C1 (WEB.md X6): one sample reviewed by one engine layout at depth 14, as the app reviews a game.

    python tools/web0b/labels_run.py <his|lichess> <layout> [workers=8] [hash_mb=16]

Layouts: "desktop" the app's native Stockfish 18 through python-chess (the reference, WEB-0's pipeline); and the website's full
engine in Node, through the web's own adapter (zugzwang/web/engine.py LiteEngine over tools/web0b/full_uci.cjs, the browser's
.wasm files and driver): "a" one single-threaded engine; "shared2", "shared4" the plies shared between 2 or 4 single-threaded
engines (zugzwang/web/shared.py, the engines' ranges run at once in threads); "threads2", "threads4" the multi-threaded build at
2 or 4 threads; "lite" the lite build (reference). Every engine is configured by configure_engine_for_analysis (Threads 1,
Hash 16 MB) and then, for (c), Threads 2 or 4; hash_mb overrides the hash (X9).

Each game: analysis.analyze_game_plies (MultiPV 3, the labels, the brilliant and great deep checks) with the book in use read
only (tests/bookfile.real_book_path) and the PGN's ratings. One JSON line per game in review/scratch/web0b/labels/
<sample>_<layout>[_h<hash>]_d14.jsonl (not committed): the rows, the final lines, the seconds, the engines' process ids, and for
the shared layouts the searches answered from the table and those run live. A line already there is kept (the run resumes)."""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import chess.engine  # noqa: E402

from zugzwang.core import labelling  # noqa: E402
from zugzwang.core.analysis import analyze_game_plies, configure_engine_for_analysis  # noqa: E402
from zugzwang.core.openings import OpeningsBook  # noqa: E402
from zugzwang.web.engine import LiteEngine  # noqa: E402
from zugzwang.web.shared import review_shared  # noqa: E402
from zugzwang.web.uci_pipe import UciPipe  # noqa: E402

SAMPLES = ROOT / "review" / "scratch" / "web0" / "samples"
OUT = ROOT / "review" / "scratch" / "web0b" / "labels"
NATIVE = ROOT / "stockfish" / "stockfish-macos-m1-apple-silicon"
UCI = ["node", str(ROOT / "tools" / "web0b" / "full_uci.cjs")]
DEPTH = 14

STATE: dict = {}


def _engine(kind: str, hash_mb: int, threads: int = 1):
    pipe = UciPipe(UCI + [kind])
    eng = LiteEngine(pipe.run)
    configure_engine_for_analysis(eng)
    extra = {}
    if threads != 1:
        extra["Threads"] = threads
    if hash_mb != 16:
        extra["Hash"] = hash_mb
    if extra:
        eng.configure(extra)
    return pipe, eng


def _init(layout: str, hash_mb: int) -> None:
    from bookfile import real_book_path
    STATE["book"] = OpeningsBook(real_book_path())
    STATE["pids"] = []
    if layout == "desktop":
        eng = chess.engine.SimpleEngine.popen_uci(str(NATIVE))
        configure_engine_for_analysis(eng)
        if hash_mb != 16:
            eng.configure({"Hash": hash_mb})
        STATE["engines"] = [eng]
        STATE["pids"] = [eng.transport.get_pid() if hasattr(eng, "transport") else None]
        return
    kind = {"a": "single", "lite": "lite"}.get(layout)
    if kind:
        pipe, eng = _engine(kind, hash_mb)
        STATE["engines"], STATE["pipes"] = [eng], [pipe]
    elif layout.startswith("shared"):
        n = int(layout[len("shared"):])
        pairs = [_engine("single", hash_mb) for _ in range(n)]
        STATE["pipes"], STATE["engines"] = [p for p, _ in pairs], [e for _, e in pairs]
        STATE["pool"] = ThreadPoolExecutor(n)
    elif layout.startswith("threads"):
        pipe, eng = _engine("multi", hash_mb, int(layout[len("threads"):]))
        STATE["engines"], STATE["pipes"] = [eng], [pipe]
    else:
        raise SystemExit(f"unknown layout {layout}")
    STATE["pids"] = [p.pid for p in STATE["pipes"]]


def _run_chunks(cmd_lists):
    pipes = STATE["pipes"]

    def one(k):
        return [pipes[k].run(c) for c in cmd_lists[k]]
    return list(STATE["pool"].map(one, range(len(cmd_lists))))


def one(g: dict, layout: str) -> str:
    live = STATE["engines"][0]
    t0 = time.monotonic()
    plies, final = [], []
    kw = dict(openings=STATE["book"], ratings=labelling.game_ratings(g["source"], g["pgn"]))
    shared = layout.startswith("shared")
    if shared:
        gen = review_shared(live, g["pgn"], DEPTH, _run_chunks, len(STATE["pipes"]), **kw)
    else:
        gen = analyze_game_plies(live, g["pgn"], DEPTH, **kw)
    t_first = None
    for ev in gen:
        if t_first is None:
            t_first = time.monotonic() - t0
        if ev[0] == "ply":
            if ev[3].ply < len(plies):
                plies[ev[3].ply] = ev[3]
            else:
                plies.append(ev[3])
        elif ev[0] == "done":
            final = ev[2]
        elif ev[0] in ("error", "engine_died"):
            return json.dumps({"key": g["key"], "error": str(ev[1:])})
    rec = {"key": g["key"], "depth": DEPTH, "layout": layout, "seconds": round(time.monotonic() - t0, 2),
           "engine": live.id.get("name"), "pids": STATE["pids"],
           "plies": [dataclasses.asdict(m) for m in plies], "final_lines": final}
    return json.dumps(rec)


def main(sample: str, layout: str, workers: str = "8", hash_mb: str = "16") -> None:
    games = [json.loads(line) for line in (SAMPLES / f"{sample}.jsonl").read_text().splitlines()]
    OUT.mkdir(parents=True, exist_ok=True)
    suffix = "" if int(hash_mb) == 16 else f"_h{int(hash_mb)}"
    path = OUT / f"{sample}_{layout}{suffix}_d{DEPTH}.jsonl"
    done = set()
    if path.exists():
        done = {json.loads(line)["key"] for line in path.read_text().splitlines() if line.strip() and '"error"' not in line}
    todo = [g for g in games if g["key"] not in done]
    t0 = time.monotonic()
    ex = ProcessPoolExecutor(int(workers), initializer=_init, initargs=(layout, int(hash_mb)))
    errors = 0
    with open(path, "a") as f:
        futs = [ex.submit(one, g, layout) for g in todo]
        for i, fu in enumerate(as_completed(futs), 1):
            line = fu.result()
            errors += '"error"' in line
            f.write(line + "\n")
            f.flush()
            if i % 25 == 0:
                print(f"{sample} {layout}{suffix}: {i + len(done)}/{len(games)} ({time.monotonic() - t0:.0f} s)", flush=True)
    print(f"{sample} {layout}{suffix}: done, {len(todo)} games in {time.monotonic() - t0:.0f} s with {workers} workers, "
          f"{errors} errors", flush=True)
    for p in list(getattr(ex, "_processes", {}).values()):
        p.kill()
    os._exit(0)


if __name__ == "__main__":
    main(*sys.argv[1:])

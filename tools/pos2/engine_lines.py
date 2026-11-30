"""POS-2 B: new engine lines on fresh B (POSITIONAL.md "POS-2", "The judging", L4). Engine time only after ANALYSIS-2's
report is on main with its "What blocks beta".

    ZUGZWANG_STOCKFISH=<main checkout>/stockfish/... python tools/pos2/engine_lines.py <fresh_B_positions.jsonl> <out prefix>
        [--workers 3]

Stockfish 18 (resolved as the app does), the app's settings (one thread, Hash 16 MB), depth 14 (ANALYSIS_STANDARD_DEPTH, the
stored lines' depth), MultiPV 1, a new game per search; the side to move's line, every position of the file (one per game,
drawn by tools/pos2/fresh_positions.py). Writes <prefix>.jsonl (key, ply, fen, pv, depth, score as tools/pos2/l4_tight.py
reads it) and <prefix>.costs.tsv (key, ply, depth reached, nodes, seconds, score), and prints the engine time.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402
import chess.engine  # noqa: E402

from tools.pos1.l4_engine import engine_path  # noqa: E402
from zugzwang import config as C  # noqa: E402

LOCAL = threading.local()
ENGINES: list = []
LOCK = threading.Lock()


def _engine(path: str):
    e = getattr(LOCAL, "engine", None)
    if e is None:
        e = chess.engine.SimpleEngine.popen_uci(path)
        e.configure({"Threads": C.ANALYSIS_THREADS, "Hash": C.ANALYSIS_HASH_MB})
        LOCAL.engine = e
        with LOCK:
            ENGINES.append(e)
    return e


def score_text(sc, turn: bool) -> str:
    if sc is None:
        return ""
    s = sc.pov(turn)
    if s.is_mate():
        return f"mate {s.mate()}"
    return f"{s.score():+d} cp"


def search(job):
    p, path = job
    b = chess.Board(p["fen"])
    t0 = time.perf_counter()
    info = _engine(path).analyse(b, chess.engine.Limit(depth=C.ANALYSIS_STANDARD_DEPTH), game=object())
    secs = time.perf_counter() - t0
    pv = " ".join(m.uci() for m in info.get("pv", []))
    return p, info.get("depth", 0), info.get("nodes", 0), secs, score_text(info.get("score"), b.turn), pv


def main() -> int:
    args = sys.argv[1:]
    workers = 3
    if "--workers" in args:
        i = args.index("--workers")
        workers = int(args[i + 1])
        del args[i:i + 2]
    src, prefix = args
    pos = [json.loads(x) for x in open(src)]
    path = engine_path()
    print(f"{len(pos):,} searches, Stockfish at {path}, depth {C.ANALYSIS_STANDARD_DEPTH}, Threads {C.ANALYSIS_THREADS}, "
          f"Hash {C.ANALYSIS_HASH_MB} MB, a new game per search, {workers} engines", flush=True)
    t0 = time.time()
    total = 0.0
    nodes = 0
    short = 0
    with ThreadPoolExecutor(workers) as ex, open(prefix + ".jsonl", "w") as fo, open(prefix + ".costs.tsv", "w") as fc:
        fc.write("key\tply\tdepth\tnodes\tseconds\tscore\n")
        for p, depth, nd, secs, score, pv in ex.map(search, [(p, path) for p in pos]):
            total += secs
            nodes += nd
            short += depth < C.ANALYSIS_STANDARD_DEPTH
            fo.write(json.dumps({"key": p["key"], "ply": p["ply"], "fen": p["fen"], "pv": pv, "depth": depth,
                                 "score": score}, separators=(",", ":")) + "\n")
            fc.write(f"{p['key']}\t{p['ply']}\t{depth}\t{nd}\t{secs:.3f}\t{score}\n")
    for e in ENGINES:
        e.quit()
    print(f"engine time {total:.0f} s over {len(pos):,} searches (mean {total / max(1, len(pos)):.3f} s, {nodes:,} nodes); "
          f"wall {time.time() - t0:.0f} s; {short:,} below depth {C.ANALYSIS_STANDARD_DEPTH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""EXPLAIN-MAP E5: "why it works now" decided for every move whose sentence hangs on the app's searches. The one step with an engine.

    python tools/xmap/whynow.py          # .work/xmap/whynow_searched.jsonl, review/scratch/xmap/b_whynow.out

WHY-NOW-2's stored verdicts where the item is the same (position, move, their move, line); the rest judged by the app's own code
(`why_now.run.judge`) with the app's search: Stockfish 18, depth 14, 20 s, one thread, 16 MB, a new game per search. Two engine
processes; their process ids in .work/xmap/pids.txt. A move already there is kept (the run resumes).
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

WORKERS = 2
DEPTH, SECONDS, HASH_MB = 14, 20.0, 16
ENGINE = None


def _init():
    global ENGINE
    C.as_packaged()
    import chess.engine
    ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    ENGINE.configure({"Threads": 1, "Hash": HASH_MB})
    with open(C.DATA / "pids.txt", "a") as f:
        f.write(f"{time.strftime('%F %T')} worker {os.getpid()} engine {ENGINE.transport.get_pid()}\n")


def judge(job: dict) -> dict:
    import chess.engine

    from zugzwang.core.why_now import run as RUN
    seen: dict = {}
    n = 0

    def search(board, move=None):
        nonlocal n
        k = (board.fen(), move.uci() if move else None)
        if k not in seen:
            n += 1
            info = ENGINE.analyse(board, chess.engine.Limit(depth=DEPTH, time=SECONDS), game=object(), root_moves=[move] if move else None)
            s = info["score"].relative
            seen[k] = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])]}
        return seen[k]
    t0 = time.time()
    try:
        out = RUN.judge(job["item"], search)
    except Exception as e:  # noqa: BLE001
        return {**{k: job[k] for k in ("corpus", "key", "ply")}, "error": f"{type(e).__name__}: {e}"[:300]}
    return {**{k: job[k] for k in ("corpus", "key", "ply")}, "verdict": out["verdict"], "sentence": out.get("sentence"), "how": "searched",
            "searches": n, "seconds": round(time.time() - t0, 3)}


def main() -> int:
    C.as_packaged()
    from zugzwang.core.why_now.run import MADE
    t0 = time.time()
    sig = lambda x: (x["fen"], x["uci"], x["prev_fen"], x["prev_uci"], tuple(x["line"]), x["kind"])  # noqa: E731
    stored = {sig(x): x["verdict"] for x in C.rows(C.STORED_WHY) if x.get("verdict")}
    n, todo, res = Counter(), [], []
    for r in C.rows(C.SAID):
        w = r["why_now"]
        if not w:
            continue
        n[f"{r['corpus']}: items (a tactic wins on the stored line)"] += 1
        if w["decided"]:
            n[f"{r['corpus']}: decided with no search, {'said' if w['said'] else 'not said'}"] += 1
            continue
        v = stored.get(sig(w["item"]))
        if v is not None:
            n[f"{r['corpus']}: from WHY-NOW-2's stored searches"] += 1
            res.append({"corpus": r["corpus"], "key": r["key"], "ply": r["ply"], "verdict": v, "sentence": w["said"] if v in MADE else None, "how": "stored"})
        else:
            todo.append({"corpus": r["corpus"], "key": r["key"], "ply": r["ply"], "item": w["item"]})
    done = {(x["corpus"], x["key"], x["ply"]): x for x in C.rows(C.SEARCHED)} if C.SEARCHED.exists() else {}
    todo2 = [j for j in todo if (j["corpus"], j["key"], j["ply"]) not in done]
    print(f"{len(todo)} moves to search, {len(todo) - len(todo2)} already done", flush=True)
    from tools.why0.common import finish          # an open engine keeps a worker from ending: finish() stops this run's own workers
    ex = ProcessPoolExecutor(WORKERS, initializer=_init)
    with open(C.SEARCHED, "a") as f:
        for i, x in enumerate(ex.map(judge, todo2, chunksize=8) if todo2 else (), 1):
            done[(x["corpus"], x["key"], x["ply"])] = x
            f.write(json.dumps(x) + "\n")
            if i % 2000 == 0:
                print(f"  {i}, {time.time() - t0:.0f} s", flush=True)
    res += [done[(j["corpus"], j["key"], j["ply"])] for j in todo]
    with open(C.DATA / "whynow_decided.jsonl", "w") as f:
        for x in res:
            f.write(json.dumps(x) + "\n")
    secs = sum(x.get("seconds", 0) for x in res)
    for x in res:
        if "error" in x:
            n[f"{x['corpus']}: error"] += 1
        else:
            n[f"{x['corpus']}: {x['how']}, {x['verdict']}: {'said' if x['sentence'] else 'not said'}"] += 1
    lines = [f"== EXPLAIN-MAP E5: why it works now, decided ({time.strftime('%Y-%m-%d %H:%M')}); Stockfish 18, depth {DEPTH}, one thread, {HASH_MB} MB",
             *[f"  {k}: {v}" for k, v in sorted(n.items())],
             f"searched moves {len(todo)}, searches {sum(x.get('searches', 0) for x in res)}, engine time {secs:.0f} s over {WORKERS} processes, wall "
             f"{time.time() - t0:.0f} s, load {C.load_avg()}", *[f"  error {x['key']} ply {x['ply']}: {x['error']}" for x in res if "error" in x][:10]]
    print("\n".join(lines))
    (C.SCRATCH / "b_whynow.out").write_text("\n".join(lines) + "\n")
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

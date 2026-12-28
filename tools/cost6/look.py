"""COST-6 Z2: which fresh Lichess games are worth analysing whole: a depth-10 look at their middlegame mistakes.

    python tools/cost6/look.py N        # the next N games by sha1("cost6-pick:" + id): .work/xp/COST-6/look.jsonl (its own cache)

A mistake here is a middlegame move that loses 0.10 or more of win probability by Lichess's own evaluations. Each is searched at depth 10 (the position before
it, and after it); the draft of its sentence is made from those lines when the games are chosen (`analyse.py`), so a later rule needs no new look.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import common as C  # noqa: E402

DEPTH = 10
DROP = 0.10
ENGINE = None


def order(gid: str) -> str:
    return C.sha("cost6-pick:" + gid)


def _init() -> None:
    global ENGINE
    import chess.engine
    os.nice(5)
    ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    ENGINE.configure({"Threads": 1, "Hash": 16})
    with open(C.PIDS, "a") as f:
        f.write(f"{C.now()} look.py worker {os.getpid()} stockfish {ENGINE.transport.get_pid()}\n")


def _ev(e: str | None):
    if e is None:
        return None
    if e.startswith("#"):
        return None, int(e[1:])
    return round(float(e) * 100), None


def one(g: dict) -> dict:
    import chess
    import chess.engine

    from zugzwang.core.classification import win_prob
    from zugzwang.core.review_extras import phase_of_plies
    t0 = time.monotonic()
    b = chess.Board()
    fens, ucis = [], []
    for s in g["san"]:
        fens.append(b.fen())
        m = b.parse_san(s)
        ucis.append(m.uci())
        b.push(m)
    phases = phase_of_plies(fens)
    out = []

    def search(board):
        i = ENGINE.analyse(board, chess.engine.Limit(depth=DEPTH), game=object())
        s = i["score"].relative
        return [s.score(), s.mate()], [m.uci() for m in i.get("pv", [])]
    for i in range(1, len(ucis)):
        a, z = _ev(g["ev"][i - 1]), _ev(g["ev"][i])
        if phases[i] != "middlegame" or a is None or z is None:
            continue
        w = 1 if i % 2 == 0 else -1
        p = [win_prob(*(None if v is None else v * w for v in e)) for e in (a, z)]
        if p[0] - p[1] < DROP:
            continue
        b0 = chess.Board(fens[i])
        sb, pv = search(b0)
        b0.push_uci(ucis[i])
        if b0.is_game_over():
            continue
        sa, after = search(b0)
        neg = [None if v is None else -v for v in sa]
        out.append({"ply": i, "fen": fens[i], "uci": ucis[i], "best": pv[0] if pv else None, "pv": pv, "after": after, "score_before": sb,
                    "score_after": neg, "reply_best": after[0] if after else None})
    return {"id": g["id"], "items": out, "s": round(time.monotonic() - t0, 3)}


def main() -> int:
    n = int(sys.argv[1])
    done = {x["id"] for x in C.rows(C.LOOK)} if C.LOOK.exists() else set()
    gs = sorted(C.rows(C.FRESH), key=lambda g: order(g["id"]))
    todo = [g for g in gs if g["id"] not in done][:n]
    print(f"look: {len(gs)} games, {len(done)} done, {len(todo)} now; {C.WORKERS} engines, depth {DEPTH}, {C.now()}, load {C.load_avg()}", flush=True)
    t0, k, sec = time.time(), 0, 0.0
    ex = ProcessPoolExecutor(C.WORKERS, initializer=_init)
    with open(C.LOOK, "a") as f:
        for x in ex.map(one, todo, chunksize=8):
            f.write(json.dumps(x, separators=(",", ":")) + "\n")
            k += len(x["items"])
            sec += x["s"]
    print(f"  {k} mistakes looked at; engine processes' seconds {sec:.0f}; {time.time() - t0:.0f} s, {C.now()}", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

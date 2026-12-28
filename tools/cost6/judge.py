"""COST-6: the middlegame mistakes judged by `cost.allowed` as it stands, the searches through one cache (Z10).

    python tools/cost6/judge.py oct              # the fresh Lichess sample: .work/xp/COST-6/oct.items.jsonl
    python tools/cost6/judge.py his A|B          # his games (COST-5's population of the same copy): his.A.jsonl
    python tools/cost6/judge.py fixed A|B        # the fixed Lichess sample: fixed.A.items.jsonl
    … --cost5                                    # by COST-5's rules as merged: oct.cost5.items.jsonl
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import engine as E  # noqa: E402
from tools.cost6 import common as C  # noqa: E402


def load_cache() -> None:
    E.load_cache()                                   # COST-5's searches: the same engine, depth and options
    if C.CACHE.exists():
        for x in C.rows(C.CACHE):
            E._CACHE.setdefault(x["k"], x["v"])


def init() -> None:
    import chess.engine
    os.nice(5)
    load_cache()
    E._ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    E._ENGINE.configure({"Threads": 1, "Hash": C.C5.HASH_MB})
    with open(C.PIDS, "a") as f:
        f.write(f"{C.now()} judge.py worker {os.getpid()} stockfish {E._ENGINE.transport.get_pid()}\n")


COST5 = "--cost5" in sys.argv          # COST-5's rules as merged (B's sentences), COST-6's switches off


def one(it: dict) -> tuple[dict, list]:
    from zugzwang.core.cost import allowed as A
    if os.environ.get("COST6_AS_COST5"):
        A.PRICE, A.CAUSE, A.NEW_KINDS = False, False, ()
    try:
        r = A.judge(it, E.search)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        r = {"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-900:]}
    r.pop("line", None)
    return {**it, "r": r}, E.drain()


def _oct_game(line: str) -> list[dict]:
    from tools.cost5.population import game_moves
    from tools.why0 import common as W
    import pathlib
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "g.jsonl"
        p.write_text(line)
        return [x for g in W.lichess_games(p) for c in ("white", "black") for x in game_moves(g, c, "oct")]


def population(which: str, half: str | None) -> list[dict]:
    if which == "oct":
        pop = C.DATA / "oct.population.jsonl"
        have = list(C.rows(pop)) if pop.exists() else []
        done = {x["id"] for x in have if "id" in x}
        with open(C.ANALYSED) as f:
            todo = [ln for ln in f if json.loads(ln)["id"] not in done and not json.loads(ln).get("error")]
        with ProcessPoolExecutor(6) as ex, open(pop, "a") as f:
            for ln, got in zip(todo, ex.map(_oct_game, todo, chunksize=4)):
                rec = {"id": json.loads(ln)["id"], "moves": got}
                f.write(json.dumps(rec) + "\n")
                have.append(rec)
        win = C.DATA / "oct.windows.jsonl"                       # tools/cost6/window.py: the mistakes analysed with the plies around them
        have += [x for x in C.rows(win) if not x.get("error")] if win.exists() else []
        return [m for x in have for m in x["moves"] if m["in"] and m["set"] == "M5"]
    src = "his" if which == "his" else "lichess"
    return [x for x in C.rows(C.C5.POP) if x.get("in") and x["set"] == "M5" and x["source"] == src and (half is None or "AB"[x["half"]] == half)]


def main() -> int:
    which = sys.argv[1]
    half = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in "AB" else None
    items = population(which, half)
    if COST5:
        os.environ["COST6_AS_COST5"] = "1"
    out = C.DATA / f"{which}{'.' + half if half else ''}{'.cost5' if COST5 else ''}.items.jsonl"
    t0, n, sec, new = time.time(), Counter(), 0.0, 0
    ex = ProcessPoolExecutor(C.WORKERS, initializer=init)
    with open(out, "w") as f, open(C.CACHE, "a") as cf:
        for x, fresh in ex.map(one, items, chunksize=8):
            f.write(json.dumps(x) + "\n")
            for s in fresh:
                cf.write(json.dumps(s) + "\n")
                sec += s["s"]
                new += 1
            r = x["r"]
            why = "ERROR " + r["error"] if "error" in r else r.get("silent") or "SAID"
            n[why + (f" ({r['quiet']})" if r.get("quiet") else "")] += 1
    print(f"judge {which} {half or ''}: {len(items)} M5 moves in {len({x['key'] for x in items})} games; new searches {new}, engine seconds {sec:.0f}; {time.time() - t0:.0f} s, {C.now()}")
    for k, v in n.most_common():
        print(f"  {v:5} {k}")
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

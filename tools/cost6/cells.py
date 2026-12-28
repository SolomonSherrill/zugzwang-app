"""COST-6 F (Z7): COST-3's cells on fresh moves: M (the sentence after the card) in the opening and the endgame, L (the good-and-bad line) in every phase, the texts
as a dev build's Review shows them (`cost.item`, M5's sentence on too).

    python tools/cost6/cells.py items            # his half B and the October games: every unseen move of a cell, no engine; .work/xp/COST-6/cells.items.jsonl
    python tools/cost6/cells.py fill CELL... N   # in the sampling order, the reads made as the app makes them (two engines) until N texts a cell: cells.said.jsonl

A read COST-2 made of the same line is taken from its items (`.work/cost2/items2.jsonl`). Cells: Mo, Me, Lo, Lm, Le.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost6 import common as C  # noqa: E402

CELLS = {"Mo": ("M", "opening"), "Me": ("M", "endgame"), "Lo": ("L", "opening"), "Lm": ("L", "middlegame"), "Le": ("L", "endgame")}
ITEMS = C.DATA / "cells.items.jsonl"
SAID = C.DATA / ("cells.near.jsonl" if os.environ.get("COST6_NEAR") == "1" else "cells.said.jsonl")      # round 2's rules: COST6_NEAR=1
READS = C.DATA / "cells.reads.jsonl"
OLD = C.MAIN / ".work" / "cost2" / "items2.jsonl"
_R: dict = {}


def order(x: dict) -> str:
    return C.sha(f"cost6-cell:{x['key']}:{x['ply']}")


def of_game(g, colour: str, source: str) -> list[dict]:
    from tools.cost1 import population as PO
    from zugzwang.core.cost import item as IT
    g.player = colour
    by_ply, rows, out = {m.ply: m for m in g.plies}, g.rows, []
    for m in g.plies:
        if m.classification not in IT.BAD or IT.read_item(by_ply, m.ply, g.final_lines, colour, None) is None:
            continue
        today = PO.today(g, rows, m)[0]
        it = IT.read_item(by_ply, m.ply, g.final_lines, colour, today)
        if it is None:
            continue
        cells = [c for c, (s, ph) in CELLS.items() if s in it["sets"] and it["phase"] == ph]
        if cells:
            out.append({"key": str(g.key), "ply": m.ply, "source": source, "cells": cells, "it": it, "pv": (m.pv_uci or "").split()})
    return out


def _his(row) -> list[dict]:
    from tools.why0 import common as W
    g = W.owner_game(row, C.COPY)
    return of_game(g, g.player, "his") if g.player in ("white", "black") else []


def _oct(line: str) -> list[dict]:
    import pathlib
    import tempfile

    from tools.why0 import common as W
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "g.jsonl"
        p.write_text(line)
        return [x for g in W.lichess_games(p) for c in ("white", "black") for x in of_game(g, c, "oct")]


def items() -> None:
    from tools.why0 import common as W
    C.check_copy()
    gone = C.seen()
    runs = [r for r in W.owner_runs(C.COPY) if C.half(str(r[2])) == 1]
    old = {}
    for o in C.rows(OLD):
        for lj in o["lines"].values():
            if lj.get("sc_how") or lj.get("stable") is not None:
                old[(lj["root"], " ".join(lj["ucis"]), lj["x"])] = (lj.get("sc"), lj.get("sc_how") or "copied", lj.get("stable"))
    n: Counter = Counter()
    with open(C.ANALYSED) as f:
        games = [ln for ln in f if not json.loads(ln).get("error")]
    with ProcessPoolExecutor(5) as ex, open(ITEMS, "w") as f:
        for src, got in ((s, g) for s, it in (("his", ex.map(_his, runs, chunksize=4)), ("oct", ex.map(_oct, games, chunksize=2))) for g in it):
            for x in got:
                if (x["key"], x["ply"]) in gone:
                    n[f"{src} seen before"] += 1
                    continue
                for lj in x["it"]["lines"].values():
                    k = (lj["root"], " ".join(lj["ucis"]), lj["x"])
                    if k in old:
                        lj["sc"], lj["sc_how"], lj["stable"] = old[k]
                        n[f"{src} reads kept"] += 1
                for c in x["cells"]:
                    n[f"{src} {c}"] += 1
                f.write(json.dumps(x) + "\n")
    print(f"cells: {len(runs)} of his half B games, {len(games)} October games; {dict(sorted(n.items()))}, {C.now()}")


def near() -> bool:
    """Rounds 2 and 3: the rules of `cards._near` (their own file of texts, so round 1's stay)."""
    return os.environ.get("COST6_NEAR") == "1"


def init() -> None:
    if near():
        from zugzwang.core.cost import cards as CA
        CA.NEAR = True
    from tools.cost6 import judge as J
    J.init()
    if READS.exists():
        for r in C.rows(READS):
            _R[r["k"]] = r["v"]


def _read(board, depth: int, hash_mb: int, seconds: float, new: list):
    import chess.engine
    from tools.cost5 import engine as E
    k = f"{board.fen()}|{depth}"
    if k not in _R:
        t0 = time.time()
        if hash_mb != C.C5.HASH_MB:
            E._ENGINE.configure({"Hash": hash_mb})
        s = E._ENGINE.analyse(board, chess.engine.Limit(depth=depth, time=seconds), game=object())["score"].relative
        if hash_mb != C.C5.HASH_MB:
            E._ENGINE.configure({"Hash": C.C5.HASH_MB})
        _R[k] = [s.score(), s.mate()]
        new.append({"k": k, "v": _R[k], "s": round(time.time() - t0, 3)})
    return tuple(_R[k])


def one(x: dict) -> tuple[dict, list, list]:
    from tools.cost5 import engine as E
    from zugzwang.core import line_check as LC
    from zugzwang.core.cost import events1 as EV1
    from zugzwang.core.cost import item as IT
    new: list = []
    try:
        it = IT.fill(x["it"], lambda b: _read(b, EV1.END_DEPTH, EV1.END_HASH_MB, EV1.END_SECONDS, new),
                     lambda b: _read(b, LC.STABLE_DEPTH, LC.STABLE_HASH_MB, LC.STABLE_SEARCH_SECONDS, new), E.search)
        x["said"] = IT.say(it)
        x["it"].pop("m5_draft", None)
        x["it"].pop("m5_said", None)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        x["error"] = f"{type(e).__name__}: {e}"[:300]
    return x, new, E.drain()


def text(x: dict, cell: str) -> str | None:
    s = x.get("said") or {}
    return s.get("line") if cell[0] == "L" else s.get("sentence")


def fill(cells: list[str], want: int) -> None:
    done = {(x["key"], x["ply"]): x for x in C.rows(SAID)} if SAID.exists() else {}
    pool = sorted(C.rows(ITEMS), key=lambda x: (x["source"] != "his", order(x)))
    t0, sec, n = time.time(), 0.0, Counter()
    ex = ProcessPoolExecutor(C.WORKERS, initializer=init)
    with open(SAID, "a") as f, open(READS, "a") as rf, open(C.CACHE, "a") as cf:
        for cell in cells:
            mine = [x for x in pool if cell in x["cells"]]
            said, i = {x["key"] for x in done.values() if cell in x["cells"] and text(x, cell)}, 0
            while len(said) < want and i < len(mine):
                todo = [x for x in mine[i:i + 24] if (x["key"], x["ply"]) not in done]
                i += 24
                for x, new, new2 in ex.map(one, todo, chunksize=2):
                    done[(x["key"], x["ply"])] = x
                    f.write(json.dumps(x) + "\n")
                    rf.writelines(json.dumps(r) + "\n" for r in new)
                    cf.writelines(json.dumps(r) + "\n" for r in new2)
                    sec += sum(r["s"] for r in new + new2)
                    n["errors"] += "error" in x
                    if text(x, cell):
                        said.add(x["key"])
            print(f"  {cell}: {len(mine)} moves, {min(i, len(mine))} read, texts in {len(said)} games", flush=True)
    print(f"cells fill: {n['errors']} errors; engine seconds {sec:.0f}; {time.time() - t0:.0f} s, {C.now()}")
    from tools.why0.common import finish
    finish(ex)


if __name__ == "__main__":
    items() if sys.argv[1] == "items" else fill(sys.argv[2:-1], int(sys.argv[-1]))

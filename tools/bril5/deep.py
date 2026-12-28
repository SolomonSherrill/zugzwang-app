"""BRIL-5: the depth-22 searches (BRILLIANT.md "BRIL-5", Q2, Q6, Q7), two one-thread engines, cached by position in deep.jsonl. The order and
the budgets are the plan's: 'c' = the seeded 100 of the "0-0.02" band (50 of each set), then D's candidates, the Lichess sample's first;
'mx' = X's candidates (and the three-ply reading beside it), M's, and the null-move check of a seeded 100. A re-run repeats no search.

    python tools/bril5/deep.py c|mx <budget in engine seconds>"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time

from common import C, DEEP, OUT, Deep, chess, engine, order, search
from data import his, lichess

from zugzwang.core import labelling as L

_ENG = None


def _run(fen: str) -> dict:
    global _ENG
    if _ENG is None:
        _ENG = engine()
    return search(_ENG, fen)


def _quit(_):
    if _ENG is not None:
        _ENG.quit()
    time.sleep(0.5)


def rows(name: str) -> list[dict]:
    p = OUT / f"scan_{name}.jsonl"
    return json.loads(p.read_text())["rows"] if p.exists() else []


def after(r: dict, uci: str) -> str:
    return L._fen_after(r["fen"], uci)


def null_after(r: dict) -> str:
    b = chess.Board(after(r, r["uci"]))
    b.push(chess.Move.null())
    return b.fen()


def picked(what: str) -> list[tuple[str, dict]]:
    """(group, row) in the plan's order."""
    his_rows, li = rows("his"), rows("lichess")
    key = lambda r: order("bril5", r["key"], r["ply"])
    if what == "c":
        small = [("small", r) for s in (li, his_rows) for r in sorted((r for r in s if r.get("gap") == "0-0.02" and "d" not in r), key=key)[:50]]
        return small + [("d", r) for s in (li, his_rows) for r in sorted((r for r in s if "d" in r), key=key)]
    both = sorted(li + his_rows, key=key)
    return ([("x", r) for r in both if "x" in r] + [("x3", r) for r in both if "x3" in r] + [("m", r) for r in both if r.get("m") == "threat"]
            + [("null", r) for r in [r for r in both if r.get("m") == "none"][:100]])


def wants(group: str, r: dict, runs: dict, D: Deep) -> list[str]:
    """The positions the row still needs: the plan's searches, then whatever the rule itself asks once those are in."""
    D.asked = []
    if group in ("small", "d"):
        for u in (r["uci"], r["best"]):
            D(after(r, u))
        if not D.asked and group == "d":
            run = runs[(r["who"] == "sample", r["key"])]
            L.confirmed_label(run.plies, r["i"], run.final, tuple(r["after"]), D, is_book=False, rating=r["rating"])
    elif group in ("x", "x3"):
        D(after(r, r["uci"]))
    elif group == "null":
        D(null_after(r))
    else:
        run = runs[(r["who"] == "sample", r["key"])]
        ma = run.plies[r["i"]]
        L.mate_threat(ma, chess.Board(ma.fen_before), chess.Move.from_uci(ma.played_uci), D, L.stored_verify)
    return list(dict.fromkeys(D.asked))


def main(what: str, budget: float) -> None:
    todo = picked(what)
    keys = {(r["who"] == "sample", r["key"]) for g, r in todo if g in ("d", "m")}
    runs = {(False, x.key): x for x in his() if (False, x.key) in keys}
    if any(s for s, _k in keys):
        runs.update({(True, x.key): x for x in lichess() if (True, x.key) in keys})
    D = Deep()
    mine = OUT / f"deep_{what}.fens"                         # the positions charged to this budget
    charged = set(mine.read_text().splitlines()) if mine.exists() else set()
    spent = sum(D.cache[f]["s"] for f in charged if f in D.cache)
    t0 = time.monotonic()
    ctx = mp.get_context("spawn")
    print(f"{what}: {len(todo)} rows; budget {budget:.0f} engine seconds, {spent:.0f} already spent", flush=True)
    with ctx.Pool(2) as pool, DEEP.open("a") as f, mine.open("a") as g:
        for rnd in range(6):
            fens = list(dict.fromkeys(x for grp, r in todo for x in wants(grp, r, runs, D)))
            if not fens or spent >= budget:
                break
            print(f"round {rnd + 1}: {len(fens)} positions", flush=True)
            n = 0
            for k in range(0, len(fens), 20):                # twenty at a time: the budget is read between them
                if spent >= budget:
                    break
                for r in pool.imap(_run, fens[k:k + 20], chunksize=1):
                    D.cache[r["fen"]] = r
                    f.write(json.dumps(r) + "\n")
                    g.write(r["fen"] + "\n")
                    spent += r["s"]
                    n += 1
                f.flush()
                g.flush()
                if k % 200 == 0:
                    print(f"  {n}/{len(fens)} searched, {spent:.0f} engine s, {time.monotonic() - t0:.0f} s wall", flush=True)
        pool.map(_quit, range(2), chunksize=1)
    left = sum(bool(wants(grp, r, runs, D)) for grp, r in todo)
    print(f"{what}: done, {spent:.0f} engine seconds in all, {time.monotonic() - t0:.0f} s wall; rows still missing a search: {left}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))

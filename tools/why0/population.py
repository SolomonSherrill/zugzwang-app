"""WHY-0 B: the population, counted (WHY.md "The population"). No engine.

    python tools/why0/population.py [owner|lichess|both] [workers=4]

Writes .work/why0/population_<source>.jsonl (every item, keyed: platform game id + ply + form + UCI) and prints the counts by
source, form, label, phase and half, with how many the existing good-move kinds already explain (by rule).
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.why0 import common as CM  # noqa: E402


def _owner(row) -> str:
    g = CM.owner_game(row)
    return json.dumps(CM.items(g))


def run(source: str, workers: int) -> None:
    t0 = time.monotonic()
    out = CM.WORK / f"population_{source}.jsonl"
    allitems = []
    if source == "owner":
        rs = CM.owner_runs()
        with ProcessPoolExecutor(workers) as ex:
            for got in ex.map(_owner, rs, chunksize=8):
                allitems += json.loads(got)
        ngames = len(rs)
    else:
        gs = list(CM.lichess_games())
        ngames = len(gs)
        for g in gs:
            allitems += CM.items(g)
    with open(out, "w") as f:
        for it in allitems:
            f.write(json.dumps(it, separators=(",", ":")) + "\n")
    print(f"== {source}: {ngames} games, {len(allitems)} items ({time.monotonic() - t0:.0f} s); written {out}")
    report(allitems)


def report(its: list[dict]) -> None:
    c = Counter()
    for it in its:
        c[(it["form"], it["label"], it["phase"], "explained" if it["explained"] else "in")] += 1
    print("items by form and label (in the population / already explained):")
    for form in ("played", "best"):
        for lab in CM.LABELS:
            n_in = sum(v for (f, l, _, e), v in c.items() if f == form and l == lab and e == "in")
            n_ex = sum(v for (f, l, _, e), v in c.items() if f == form and l == lab and e == "explained")
            if n_in or n_ex:
                print(f"  {form:6s} {lab:9s} {n_in:7d} / {n_ex:5d}")
    print("in the population by phase and form:")
    for ph in ("opening", "middlegame", "endgame"):
        print(f"  {ph:10s} played {sum(v for (f, _, p, e), v in c.items() if p == ph and f == 'played' and e == 'in'):7d}"
              f"  best {sum(v for (f, _, p, e), v in c.items() if p == ph and f == 'best' and e == 'in'):7d}")
    print("already explained, by rule:", dict(Counter(it["explained"] for it in its if it["explained"])))
    pin = [it for it in its if not it["explained"]]
    print(f"in the population: {len(pin)}; half A {sum(1 for it in pin if it['half'] == 0)}, "
          f"half B {sum(1 for it in pin if it['half'] == 1)}; in check {sum(1 for it in pin if it['in_check'])}; "
          f"games {len({it['key'] for it in pin})}")


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    for s in (("owner", "lichess") if which == "both" else (which,)):
        run(s, workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

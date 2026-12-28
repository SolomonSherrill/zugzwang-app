"""SHIP-3 C5: with the tactics sentences on, today's cards and the cost's texts stay main's word for word, and no move has two sentences.

    python tools/chain1/parity.py dump ROOT OUT.jsonl --games 300     # twice: main's tree (config.CHAIN off) and this one; the app's own path, with Stockfish
    python tools/ship3/parity.py MAIN.jsonl THIS.jsonl                # review/scratch/ship3/parity.out
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

SCRATCH = Path(__file__).resolve().parents[2] / "review" / "scratch" / "ship3"


def main(a: str, b: str) -> int:
    A, B = ([json.loads(x) for x in open(p)] for p in (a, b))
    k = lambda r: (r["key"], r["ply"])                                                          # noqa: E731
    assert [k(r) for r in A] == [k(r) for r in B] and A
    speaks = lambda r: bool(r["cost"] and (r["cost"].get("sentence") or r["cost"].get("line")))  # noqa: E731
    chain = lambda r: bool(r["cost"] and str(r["cost"].get("form") or "").startswith("chain "))  # noqa: E731
    cards = [(x, y) for x, y in zip(A, B) if x["card"] != y["card"]]
    costs = [(x, y) for x, y in zip(A, B) if speaks(x) and x["cost"] != y["cost"]]
    new = [(x, y) for x, y in zip(A, B) if not speaks(x) and x["cost"] != y["cost"]]
    odd = [y for _, y in new if not chain(y)]
    two = [y for y in B if chain(y) and (y["card"]["sentence"] or y["cost"].get("line"))]
    L = [f"SHIP-3 parity, {time.strftime('%F %T')}: main's tree against this one with the switch on: {len({r['key'] for r in B})} of his games, {len(B)} of his moves",
         f"main: {sum(bool(r['card']['sentence']) for r in A)} with a card, {sum(map(speaks, A))} with a text of the cost, {sum(map(chain, A))} with a tactics sentence",
         f"cards not word for word main's (sentence, source, marks): {len(cards)}", f"texts of the cost not word for word main's: {len(costs)}",
         f"moves silent on main that speak now: {len(new)}, {len(odd)} of them not by a tactics sentence: {dict(Counter(y['cost']['form'] for _, y in new if chain(y)).most_common())}",
         f"moves with a tactics sentence and another sentence or line too: {len(two)}"]
    L += [f"  {k(x)}: {x} -> {y}" for x, y in (cards + costs)[:20]] + [f"  {k(y)}: {y}" for y in (odd + two)[:20]]
    L.append("the games: " + " ".join(sorted({r["key"] for r in B})))
    (SCRATCH / "parity.out").write_text("\n".join(L) + "\n")
    print("\n".join(L[:-1]))
    return int(bool(cards or costs or odd or two))


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))

"""CHAIN-1 H14: how much of his mistakes' cost has a text on his half B, today and with the switch on, by label. No engine; reported, not aimed at.

    python tools/chain1/coverage.py RUN        # RUN: a judged run of his half B; review/scratch/chain1/coverage.out

Points: the win probability a move lost. Today: the card has a sentence, or the cost has a text. With the switch on: those, and the moves of RUN that are said."""
from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.chain1 import common as K  # noqa: E402
from tools.chain1 import marks as M  # noqa: E402
from tools.chain1 import table as T  # noqa: E402


def main() -> int:
    run = sys.argv[1]
    said = {(str(r["key"]), r["ply"]): r for r in M.said(run)}
    silent = {(str(r["key"]), r["ply"]) for r in T.silent("his", "B")}
    R = [r for r in K.rows("b13") if r["corpus"] == "his" and r["whose"] == "his" and r["half"] == "B" and r["label"] in ("blunder", "mistake")]
    k = lambda r: (str(r["key"]), r["ply"])                                                     # noqa: E731
    assert set(said) <= silent <= {k(r) for r in R}
    out = [f"CHAIN-1 coverage, {time.strftime('%F %T')}, run {run}: his half B, {len(R)} mistakes and blunders",
           "label | moves | points | with a text today: moves, share of the points | with the switch on: moves, share of the points"]
    for lab in ("blunder", "mistake"):
        L = [r for r in R if r["label"] == lab]
        p = sum(r["loss"] or 0 for r in L)
        now = [r for r in L if k(r) not in silent]
        on = [r for r in L if k(r) not in silent or k(r) in said]
        out.append(f"{lab} | {len(L)} | {p:.1f} | {len(now)}, {sum(r['loss'] or 0 for r in now) / p:.1%} | {len(on)}, {sum(r['loss'] or 0 for r in on) / p:.1%}")
    c = Counter(f"{r['out']['span']} {r['out']['role']} {r['out']['kind']}" for r in said.values())
    out.append(f"the switch adds {len(said)}: " + ", ".join(f"{a} {n}" for a, n in c.most_common()))
    out.append("set: " + " ".join(f"{a}:{b}" for a, b in sorted(said)))
    (K.SCRATCH / "coverage.out").write_text("\n".join(out) + "\n")
    print("\n".join(out[:-1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

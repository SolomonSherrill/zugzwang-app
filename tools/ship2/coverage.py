"""SHIP-2 H: how much of his mistakes' cost has a sentence, by label, before this run and now, and what its B silenced. No engine; reported, not aimed at.

    python tools/ship2/coverage.py THEN NOW COSTTHEN COSTNOW      # review/scratch/ship2/coverage.out

Points: the win probability a move lost, as the study stores it. A move speaks where the card has a sentence or the cost has a text on it. Before this run
the packaged builds had COST-5's sentence (M5) alone, which THEN's cost pass does not hold; the owner's dev build COST-3's sets too."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ship2 import common as S2  # noqa: E402
from tools.ship2 import cost as CO  # noqa: E402


def main() -> int:
    then, now, c_then, c_now = sys.argv[1:5]
    A = {(r["corpus"], r["key"], r["ply"]): r for r in S2.rows(then)}
    B = S2.rows(now)
    texts = [{(r["key"], r["ply"]): r for r in CO.out_rows(c) if r["sentence"] or r["line"]} for c in (c_then, c_now)]
    out = [f"SHIP-2 coverage, {then} and {c_then} against {now} and {c_now}"]
    R = [r for r in B if r["corpus"] == "his" and r["whose"] == "his" and r["half"] == "B"]
    k = lambda r: (r["key"], r["ply"])                                                          # noqa: E731
    was = lambda r: bool(A["his", *k(r)]["card"])                                               # noqa: E731
    sets = Counter("+".join(t["sets"]) for t in texts[1].values())
    out.append(f"his half B: {len(R)} of his moves; the cost's texts by set now: {dict(sets)}")
    out.append("label | moves | points | points with a sentence: the card before | with COST-3's sets, his dev build before | the card now | with the cost, every build now")
    for lab in ("blunder", "mistake", "miss", "inaccuracy"):
        L = [r for r in R if r["label"] == lab]
        p = sum(r["loss"] or 0 for r in L)
        share = [sum(r["loss"] or 0 for r in L if ok(r)) / p for ok in (
            was, lambda r: was(r) or k(r) in texts[0],
            lambda r: bool(r["card"]), lambda r: bool(r["card"]) or k(r) in texts[1])]
        out.append(f"{lab} | {len(L)} | {p:.1f} | " + " | ".join(f"{s:.1%}" for s in share))
    gone = [r for r in R if was(r) and not r["card"]]
    out.append(f"silent now, had a card before: {len(gone)} of his moves on half B, by label: " + ", ".join(
        f"{lab} {sum(r['label'] == lab for r in gone)} ({sum(r['loss'] or 0 for r in gone if r['label'] == lab):.1f} points, {sum(k(r) in texts[1] for r in gone if r['label'] == lab)} with a text of the cost)"
        for lab in sorted({r["label"] for r in gone})))
    src = Counter(A["his", *k(r)]["source"] for r in gone)
    out.append(f"by the family that spoke: {dict(src)}; counting to a far-off move ('by move N'): {sum(' by move ' in (A['his', *k(r)]['card'] or '') for r in gone)}")
    out += ["set: every one of his moves on half B in the study; the moves gone silent:", " ".join(f"{a}:{b}" for a, b in map(k, gone))]
    S2.SCRATCH.joinpath("coverage.out").write_text("\n".join(out) + "\n")
    print("\n".join(out[:-1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

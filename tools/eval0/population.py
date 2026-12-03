"""EVAL-0: the population (EVAL.md "The population") and the band a, chosen on half A.

    python tools/eval0/population.py

Reads `.work/eval0/cand.jsonl`; prints the counts at each filter by source and half, the band rule's table on half A, the chosen
a, and writes `.work/eval0/pop.json` (per candidate: in the population or not, and why) for the later steps.
"""
from __future__ import annotations

import json
from collections import Counter

from tools.eval0 import common as C

GRID = (0.05, 0.10, 0.15, 0.20, 0.25)
STABLE = 0.10
SCORE_MAX = 0.85


def load():
    return [json.loads(line) for line in open(C.DATA / "cand.jsonl")]


def base_status(r) -> str:
    if not r.get("valid", True):
        return "invalid"
    if r["check"]:
        return "check"
    if r["see"] >= 1:
        return "winning_capture"
    if r["wp6"] is None or abs(r["wp6"] - r["wp"]) > STABLE:
        return "unstable"
    return "ok"


def choose_a(rows) -> tuple[float, list[str]]:
    """The smallest a whose edge bins (as the favoured side) show a game score of at most 0.85 (half A games)."""
    lines = []
    chosen = None
    for a in GRID:
        pts = []
        for r in rows:
            if r["src"] != "game" or r["half"] != 0 or r["res"] is None or base_status(r) != "ok":
                continue
            w = r["wp"]
            if a - 0.05 <= w < a:
                pts.append(1 - r["res"])
            elif 1 - a < w <= 1 - a + 0.05:
                pts.append(r["res"])
        sc = sum(pts) / len(pts) if pts else float("nan")
        lines.append(f"  a {a:.2f}: edge bins n {len(pts)}, the favoured side's score {sc:.3f}")
        if chosen is None and pts and sc <= SCORE_MAX:
            chosen = a
    return (chosen if chosen is not None else GRID[-1]), lines


def main() -> None:
    rows = load()
    a, table = choose_a(rows)
    print("The band rule on half A (games passing filters 1-3):")
    print("\n".join(table))
    print(f"chosen a = {a:.2f}: the population's band is [{a:.2f}, {1 - a:.2f}]")
    cnt = Counter()
    status = []
    for r in rows:
        s = base_status(r)
        if s == "ok" and not a <= r["wp"] <= 1 - a:
            s = "decided"
        status.append(s)
        cnt[(r["src"], r["half"], s)] += 1
    print("\nCounts by source, half and status (population = ok):")
    for src in ("game", "db"):
        for h in (0, 1):
            tot = sum(v for (s_, h_, _), v in cnt.items() if s_ == src and h_ == h)
            parts = ", ".join(f"{k} {cnt[(src, h, k)]}" for k in ("ok", "check", "winning_capture", "unstable", "decided", "invalid"))
            print(f"  {src} half {'AB'[h]}: {tot} candidates: {parts}")
    json.dump({"a": a, "status": status}, open(C.DATA / "pop.json", "w"))


if __name__ == "__main__":
    main()

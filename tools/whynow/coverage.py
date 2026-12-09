"""WHY-NOW D: coverage (EXPLANATIONS.md "WHY-NOW", W8), from population.jsonl, items_r1.jsonl and items_r2.jsonl. No engine.

    python tools/whynow/coverage.py > review/scratch/whynow/d_coverage.out

On every one of his moves in the copy: per kind (G his good moves, C his missed chances) and phase, the moves of the kind, those with a
tactic that wins, the testable ones, made it work and already there (round 2's rules, the final ones), and those that get a sentence under
round 1's and round 2's rules; each verdict, and the verdicts and sentences by tactic kind; by half (W1); the sentences by change kind and tactic; the time per tested move (the searches and the reads, the
"seconds" each item records), median and 95th percentile, per verdict.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.whynow import common as C  # noqa: E402

PHASES = ("opening", "middlegame", "endgame")
MADE = ("illegal", "fails", "less")


def load(name: str) -> list[dict]:
    return [json.loads(s) for s in open(C.DATA / name)]


def pct(a: int, b: int) -> str:
    return f"{a}/{b} = {a / b:.3f}" if b else f"{a}/0"


def q(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main() -> int:
    pop = [it for it in load("population.jsonl") if "error" not in it and not it.get("no_side")]
    r1 = {(it["key"], it["ply"], it["kind"]): it for it in load("items_r1.jsonl")}
    r2 = {(it["key"], it["ply"], it["kind"]): it for it in load("items_r2.jsonl")}
    print("WHY-NOW D: coverage (EXPLANATIONS.md \"WHY-NOW\", W8); round 2's rules are the final ones (C), round 1's are B's")
    for kind, name in (("G", "his good moves (best, excellent, great, brilliant)"), ("C", "his missed chances")):
        print(f"\n== {kind}, {name}")
        print(f"  {'phase':11} {'moves':>7} {'tactic':>7} {'testable':>9} {'made (r2)':>10} {'already':>8} {'said r1':>8} {'said r2':>8} "
              f"{'said r2 / moves':>18} {'said r2 / tactic':>18}")
        for ph in (*PHASES, "all"):
            p = [it for it in pop if it["kind"] == kind and (ph == "all" or it["phase"] == ph)]
            keys = [(it["key"], it["ply"], it["kind"]) for it in p if "out" not in it]
            x2 = [r2[k] for k in keys]
            testable = sum(1 for it in x2 if it["verdict"] != "untestable")
            made = sum(1 for it in x2 if it["verdict"] in MADE)
            already = sum(1 for it in x2 if it["verdict"] == "already")
            s1 = sum(1 for k in keys if r1[k].get("sentence"))
            s2 = sum(1 for it in x2 if it.get("sentence"))
            print(f"  {ph:11} {len(p):>7} {len(keys):>7} {testable:>9} {made:>10} {already:>8} {s1:>8} {s2:>8} {pct(s2, len(p)):>18} "
                  f"{pct(s2, len(keys)):>18}")
        x2 = [it for it in r2.values() if it["kind"] == kind]
        vc = Counter(it["verdict"] for it in x2)
        print("  verdicts (r2): " + "; ".join(f"{v} {vc[v]}" for v in ("illegal", "fails", "less", "already", "untestable")))
        print(f"  {'tactic':11} {'tested':>7} {'illegal':>8} {'fails':>6} {'less':>5} {'already':>8} {'untestable':>11} {'said r2':>8}")
        for tk in sorted({it["tactic"]["kind"] for it in x2}):
            xs = [it for it in x2 if it["tactic"]["kind"] == tk]
            c = Counter(it["verdict"] for it in xs)
            print(f"  {tk:11} {len(xs):>7} {c['illegal']:>8} {c['fails']:>6} {c['less']:>5} {c['already']:>8} {c['untestable']:>11} "
                  f"{sum(1 for it in xs if it.get('sentence')):>8}")
        for h, name_h in ((0, "A"), (1, "B")):
            xs = [it for it in x2 if it["half"] == h]
            ph = sum(1 for it in pop if it["kind"] == kind and it["half"] == h)
            print(f"  half {name_h}: moves {ph}, tested {len(xs)}, said r1 {sum(1 for it in xs if r1[(it['key'], it['ply'], it['kind'])].get('sentence'))}, "
                  f"said r2 {sum(1 for it in xs if it.get('sentence'))}")
        said = [it for it in r2.values() if it["kind"] == kind and it.get("sentence")]
        print("  said (r2) by change: " + "; ".join(f"{c} {n}" for c, n in Counter(it["change"]["kind"] for it in said).most_common()))
        print("  said (r2) by tactic: " + "; ".join(f"{c} {n}" for c, n in Counter(it["tactic"]["kind"] for it in said).most_common()))
        print("  said (r2) by verdict: " + "; ".join(f"{c} {n}" for c, n in Counter(it["verdict"] for it in said).most_common()))
        if kind == "G":
            print("  said (r2) by the app's card today: " + "; ".join(
                f"{c} {n}" for c, n in Counter(it.get("card") or "no card" for it in said).most_common()))
        sil = Counter(it.get("silent") for it in r2.values() if it["kind"] == kind and it["verdict"] in MADE and not it.get("sentence"))
        print("  made it work, silent (r2): " + "; ".join(f"{c} {n}" for c, n in sil.most_common()))
    for rnd, rr in (("1", r1), ("2", r2)):
        _times(rnd, rr)
    return 0


def _times(rnd: str, rr: dict) -> None:
    print(f"\n== time per tested move, round {rnd}'s run (the searches and the reads, each item's seconds; 2 engines at one thread, "
          "depth 14, 16 MB hash, nice 5; the load is in EXPLANATIONS.md \"WHY-NOW D\")")
    secs = [it["seconds"] for it in rr.values() if "seconds" in it]
    print(f"  all {len(secs)}: median {statistics.median(secs):.3f} s, p95 {q(secs, 0.95):.3f} s, max {max(secs):.3f} s, "
          f"sum {sum(secs):.0f} s")
    for v in ("illegal", "fails", "less", "already", "untestable"):
        xs = [it["seconds"] for it in rr.values() if it.get("verdict") == v and "seconds" in it]
        if xs:
            print(f"  {v:9} {len(xs):5}: median {statistics.median(xs):.3f} s, p95 {q(xs, 0.95):.3f} s")
    print("  (an untestable item runs no search; an illegal one searched nothing in round 1, the position after their move in round 2)")


if __name__ == "__main__":
    raise SystemExit(main())

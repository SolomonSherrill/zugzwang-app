"""COST-1 D: coverage on all his games (EXPLANATIONS.md "COST-1", P9). No engine: it reads run.py's output.

    python tools/cost1/coverage.py .work/cost1/items.jsonl "<run.py's summary line>" > review/scratch/cost1/d_coverage.out

Per kind and phase: the population, and those that get a COST-1 sentence (M split into no card and under-explained; G both as
labelled and as P3 defines it, a line with an event today's card does not name); the moves in two kinds; the events said, by kind
and line; the time per move (run.py's part plus the sentence, timed here) with the load (run.py's summary line); the set drawn: every
game run.py drew (the copy's runs, read here without an engine) by platform game id, its half and the plies of its items.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost1 import cards as CA  # noqa: E402
from tools.cost1 import common as C  # noqa: E402
from tools.cost1 import counts as CO  # noqa: E402

PHASES = ("opening", "middlegame", "endgame")


def pct(a: int, b: int) -> str:
    return f"{a}/{b} = {a / b:.3f}" if b else f"{a}/0"


def main() -> int:
    path = sys.argv[1]
    header = sys.argv[2] if len(sys.argv) > 2 else ""
    items = [json.loads(line) for line in open(path)]
    print(f"# COST-1 D: coverage over {os.path.basename(path)}, every game of his in the copy (P1)")
    if header:
        print(f"run: {header}")
    print()
    pop = defaultdict(Counter)       # (kind, sub) -> phase -> n
    got = defaultdict(Counter)
    said = Counter()
    both = Counter()
    sent_secs = []
    for it in items:
        ks = it["kinds"]
        if "M" in ks and "C" in ks:
            both["M and C"] += 1
        if "M" in ks and "G" in ks:
            both["M and G"] += 1
        t_sent = 0.0
        for k in ks:
            sub = it.get("m_kind") if k == "M" else ("labelled " + "/".join(sorted({"best", "excellent", "great", "brilliant"}))
                                                       if k == "G" else "after their mistake or blunder")
            pop[(k, sub)][it["phase"]] += 1
            if k == "M" and sub == "explained":
                continue
            t1 = time.perf_counter()
            s = CA.new_sentences(it, k)
            t_sent += time.perf_counter() - t1
            if k == "G" and any(not e.get("named") for e in it["lines"].get("own", {}).get("events", [])):
                p3 = "P3: labelled so, its line with an event today's card does not name"
                pop[(k, p3)][it["phase"]] += 1
                if s:
                    got[(k, p3)][it["phase"]] += 1
            if s:
                got[(k, sub)][it["phase"]] += 1
                roles = {"M": ("punish", "missed"), "C": ("missed",), "G": ("own",)}[k]
                for r in roles:
                    if r in it["lines"]:
                        for e in CA.chosen(it["lines"][r]["events"]):
                            said[(k, r, e["kind"])] += 1
        sent_secs.append(t_sent)
    print("## Coverage: the population and those that get a COST-1 sentence, by kind and phase")
    print("| kind | population | " + " | ".join(PHASES) + " | all |")
    print("|---|---|" + "---|" * (len(PHASES) + 1))
    for (k, sub) in sorted(pop):
        cells = []
        for ph in PHASES:
            cells.append(pct(got[(k, sub)][ph], pop[(k, sub)][ph]) if not (k == "M" and sub == "explained")
                         else f"{pop[(k, sub)][ph]} (not in M)")
        tot_g, tot_p = sum(got[(k, sub)].values()), sum(pop[(k, sub)].values())
        cells.append(pct(tot_g, tot_p) if not (k == "M" and sub == "explained") else f"{tot_p} (not in M)")
        print(f"| {k} | {sub} | " + " | ".join(cells) + " |")
    print()
    print("Moves in two kinds: " + ", ".join(f"{k} {v}" for k, v in sorted(both.items())))
    print()
    print("## The events said (at most two per sentence, P8), by kind of move, line and event")
    for key in sorted(said):
        print(f"  {key[0]} {key[1]} {key[2]}: {said[key]}")
    print()
    print("## The events read, all lines (B's counts over the whole run)")
    for line in CO.events_section(items):
        print(line)
    secs = [it["seconds"] for it in items]
    tot = [a + b for a, b in zip(secs, sent_secs)]
    print()
    for name, xs in (("run.py's part (today's card, the lines, the events and the end search; 5 workers)", secs),
                     ("the sentence (coverage.py, one process, no engine)", sent_secs),
                     ("per move, both (events, the search, the sentence)", tot)):
        print(f"time, {name}: median {statistics.median(xs):.4f} s, p95 {statistics.quantiles(xs, n=20)[-1]:.4f} s, "
              f"max {max(xs):.4f} s over {len(xs)} moves")
    print(f"the load: run.py's line above (run.py); at coverage.py's end {C.load_avg()}")
    print()
    from tools.why0 import common as W
    C.refuse_live(C.COPY)
    drawn = [f"friends:{r[2]}" if r[3] == "friends" else str(r[2]) for r in W.owner_runs(C.COPY)]
    plies = defaultdict(list)
    for it in items:
        plies[it["key"]].append(it["ply"])
    print(f"## The set: every game run.py drew ({len(drawn)}), by platform game id: half, his items' plies "
          f"({sum(1 for k in drawn if not plies.get(k))} with none: no move of his in M, C or G)")
    for key in sorted(drawn):
        ps = sorted(plies.get(key, []))
        print(f"{key} {'AB'[C.half(key)]} " + (",".join(map(str, ps)) if ps else "none"))
    missing = set(plies) - set(drawn)
    if missing:
        print(f"items whose game is not among the drawn: {len(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

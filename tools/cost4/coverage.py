"""COST-4 C: coverage (EXPLANATIONS.md "COST-4", V5). No engine.

    python tools/cost4/coverage.py > review/scratch/cost4/c_coverage.out

Every move of his in the copy (.work/cost4/items4.jsonl): per set (M middlegame, G, C) and phase, the population, the sentences COST-4
says, and against the COST-3 core's text for the same move (reason's switches off): changed, silenced, added, the same. The time per
move (the COST-3 core's sentence and COST-4's, no engine), median, 95th percentile and max, with the load at the start and end; at most
2 worker processes (V9). Then COST-3's own sets (M opening and endgame, L): a digest of every text, to compare with main's code.
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from tools.cost4 import common as C  # noqa: E402

PHASES = ("opening", "middlegame", "endgame")


def one(line: str) -> list[tuple]:
    from zugzwang.core.cost import cards as CA
    from zugzwang.core.cost import events as EV
    from zugzwang.core.cost import reason as RS
    it = json.loads(line)
    out = []
    sets = RS.sets_of(it)
    if not sets:
        return out
    t0 = time.perf_counter()
    R = CA.reads(it, EV.ALL)
    for k in sets:
        old = " ".join(CA.new_sentences(it, k, EV.ALL, R)) or None
        new = " ".join(RS.sentences(it, k, RS.ALL, R)) or None
        out.append((k, it["phase"], old, new))
    dt = time.perf_counter() - t0
    return [(*o, dt if j == 0 else None) for j, o in enumerate(out)]


def cost3_digest(line: str) -> tuple[str, str] | None:
    """COST-3's own sets (V2: unchanged): the texts the COST-3 core makes for M opening/endgame and L, for a digest."""
    from zugzwang.core.cost import cards as CA
    from zugzwang.core.cost import events as EV
    it = json.loads(line)
    k = it.get("kinds") or []
    parts = []
    R = None
    if "M" in k and it.get("m_kind") in ("no_card", "under") and it.get("phase") in ("opening", "endgame"):
        R = CA.reads(it, EV.ALL)
        parts.append("M " + (" ".join(CA.new_sentences(it, "M", EV.ALL, R)) or "-"))
    if "L" in k:
        R = R or CA.reads(it, EV.ALL)
        parts.append("L " + (CA.good_bad(dict(it), EV.ALL, R)[0] or "-"))
    return (f"{it['key']}:{it['ply']}", " | ".join(parts)) if parts else None


def main() -> int:
    load0 = C.load_avg()
    t0 = time.time()
    lines = open(C.ITEMS4).read().splitlines()
    pop = Counter()
    said = Counter()
    change = defaultdict(Counter)
    times = []
    with ProcessPoolExecutor(C.WORKERS) as ex:
        for res in ex.map(one, lines, chunksize=200):
            for k, ph, old, new, dt in res:
                pop[(k, ph)] += 1
                if new:
                    said[(k, ph)] += 1
                if old and new:
                    change[(k, ph)]["same" if old == new else "changed"] += 1
                elif old and not new:
                    change[(k, ph)]["silenced"] += 1
                elif new and not old:
                    change[(k, ph)]["added"] += 1
                else:
                    change[(k, ph)]["none"] += 1
                if dt is not None:
                    times.append(dt)
        h = hashlib.sha1()
        n3 = 0
        for r in ex.map(cost3_digest, lines, chunksize=200):
            if r is not None:
                h.update(repr(r).encode())
                n3 += 1
    load1 = C.load_avg()
    print(f"# COST-4 coverage.py ({time.strftime('%Y-%m-%d')}): items {len(lines)} (.work/cost4/items4.jsonl, every game of his in the "
          f"copy); {time.time() - t0:.0f} s with {C.WORKERS} workers, no engine; load at the start {load0}, at the end {load1}")
    print()
    print("## Said, per set and phase (population: the moves in the set)")
    print()
    print("| set | opening | middlegame | endgame | all |")
    print("|---|---|---|---|---|")
    for k, name in (("M", "M middlegame"), ("G", "G"), ("C", "C")):
        cells = []
        for ph in PHASES:
            n = pop[(k, ph)]
            cells.append(f"{said[(k, ph)]}/{n} = {said[(k, ph)] / n:.3f}" if n else "-")
        n = sum(pop[(k, ph)] for ph in PHASES)
        s = sum(said[(k, ph)] for ph in PHASES)
        print(f"| {name} | " + " | ".join(cells) + f" | {s}/{n} = {s / n if n else 0:.3f} |")
    print()
    print("## Against the COST-3 core's text for the same move")
    print()
    print("| set | phase | same | changed | silenced | added | neither says |")
    print("|---|---|---|---|---|---|---|")
    for k, name in (("M", "M middlegame"), ("G", "G"), ("C", "C")):
        for ph in PHASES:
            c = change[(k, ph)]
            if not pop[(k, ph)]:
                continue
            print(f"| {name} | {ph} | {c['same']} | {c['changed']} | {c['silenced']} | {c['added']} | {c['none']} |")
    print()
    ts = sorted(times)
    q = lambda p: ts[min(len(ts) - 1, int(p * len(ts)))]  # noqa: E731
    print(f"time per move, the COST-3 core's sentence and COST-4's together (no engine): median {statistics.median(ts):.4f} s, "
          f"p95 {q(0.95):.4f} s, max {ts[-1]:.4f} s over {len(ts)} moves")
    print(f"COST-3's own sets (M opening and endgame, L), every text: {n3} moves, digest {h.hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

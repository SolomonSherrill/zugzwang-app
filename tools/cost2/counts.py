"""COST-2 Q11: what each rule changed and silenced, turned on one at a time in the order H, T, K, S, P, per kind (M no card, M
under-explained, C, G, L by label) and line (the punishment, the missed line, the own line; L its one line). No engine.

    python tools/cost2/counts.py .work/cost2/items2.jsonl > review/scratch/cost2/d_counts.out

A step's counts are against the step before it: "changed" (a sentence before and after, different), "silenced" (a sentence before,
none after), "added" (none before, one after), "same".
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

STEPS = ("", "H", "HT", "HTK", "HTKS", "HTKSP")
NAMES = {"H": "H the horizon (and the forecast)", "HT": "T the immediate tactic", "HTK": "K cause", "HTKS": "S the silences",
         "HTKSP": "P the pieces through the captures"}


def kind_keys(it: dict) -> list[tuple[str, str]]:
    out = []
    for k in it["kinds"]:
        if k == "M":
            if it.get("m_kind") != "explained":
                out.append(("M", it["m_kind"]))
        elif k == "L":
            out.append(("L", it["label"]))
        else:
            out.append((k, ""))
    return out


def one(line: str) -> list:
    """Per kind and line (role; L its one line): the sentence at each step."""
    from tools.cost2 import cards as CA
    it = json.loads(line)
    rows = []
    for k, sub in kind_keys(it):
        if k == "L":
            rows.append((k, sub, "line", [CA.good_bad(it, frozenset(st))[0] if st else None for st in STEPS]))
            continue
        per = [CA.role_sentences(it, k, frozenset(st)) for st in STEPS]
        for role in per[0]:
            rows.append((k, sub, role, [p.get(role) for p in per]))
    return rows


def main() -> int:
    path = sys.argv[1]
    lines = open(path).read().splitlines()
    from tools.cost2 import common as C
    import time
    load0, t0 = C.load_avg(), time.time()
    tally = Counter()
    with ProcessPoolExecutor(int(os.environ.get("COST2_WORKERS", "5"))) as ex:
        for rows in ex.map(one, lines, chunksize=200):
            for k, sub0, role, outs in rows:
                sub = f"{sub0} {role}".strip()
                for j in range(1, len(STEPS)):
                    a, b = outs[j - 1], outs[j]
                    if k == "L" and j == 1:
                        continue                         # L has no COST-1 line to compare with: counted from H on
                    what = ("same" if a == b else "changed") if a and b else ("silenced" if a else ("added" if b else "none"))
                    tally[(k, sub, STEPS[j], what)] += 1
                tally[(k, sub, "final", "said" if outs[-1] else "none")] += 1
    print(f"# COST-2 counts over {os.path.basename(path)}: what each rule changed and silenced against the step before it (Q11)")
    print()
    print("| kind | sub | step | changed | silenced | added | same | none |")
    print("|---|---|---|---|---|---|---|---|")
    keys = sorted({(k, s) for k, s, _st, _w in tally})
    for k, s in keys:
        for st in STEPS[1:]:
            c = [tally[(k, s, st, w)] for w in ("changed", "silenced", "added", "same", "none")]
            if sum(c):
                print(f"| {k} | {s or '-'} | {NAMES[st]} | " + " | ".join(map(str, c)) + " |")
    print()
    print("| kind | sub | said at the end | none |")
    print("|---|---|---|---|")
    for k, s in keys:
        print(f"| {k} | {s or '-'} | {tally[(k, s, 'final', 'said')]} | {tally[(k, s, 'final', 'none')]} |")
    print()
    print(f"counts.py ({time.strftime('%Y-%m-%d')}): {time.time() - t0:.0f} s with {os.environ.get('COST2_WORKERS', '5')} workers; "
          f"the load at its start {load0}, at its end {C.load_avg()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""COST-2 D: coverage on all his games (EXPLANATIONS.md "COST-2", Q12). No engine: it reads run.py's output (after fill.py).

    python tools/cost2/coverage.py .work/cost2/items2.jsonl "<run.py's summary line>" "<fill.py's>" > review/scratch/cost2/d_coverage.out

Per kind and phase: the population and those that get a COST-2 sentence (M split into no card and under-explained; G as labelled and
as Q2 defines it; C; L by label, with its forms: "but", the cost alone, no cost); what the sentences say (the tactic by kind, the
events by kind, "then", the forecast); the time per move (run.py's part plus the sentence, timed here) with the load; the set drawn:
every game by platform game id, its half and the plies of its items.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost2 import common as C  # noqa: E402

PHASES = ("opening", "middlegame", "endgame")


def pct(a: int, b: int) -> str:
    return f"{a}/{b} = {a / b:.3f}" if b else f"{a}/0"


def one(line: str) -> dict:
    from tools.cost2 import cards as CA
    it = json.loads(line)
    t0 = time.perf_counter()
    R = CA.reads(it, CA.EV.ALL)
    out = {"key": it["key"], "ply": it["ply"], "phase": it["phase"], "half": it["half"], "kinds": it["kinds"],
           "m_kind": it.get("m_kind"), "label": it["label"], "seconds": it["seconds"], "rows": []}
    for k in it["kinds"]:
        if k == "M" and it.get("m_kind") == "explained":
            out["rows"].append(("M", "explained", None, {}))
            continue
        if k == "L":
            text, form = CA.good_bad(it, CA.EV.ALL, R)
            out["rows"].append(("L", it["label"], form, {}))
            continue
        it2 = {**it, "_kind": k}
        what = {}
        roles = {"M": ("punish", "missed"), "C": ("missed",), "G": ("own",)}[k]
        for role in roles:
            if role in R:
                a = CA.analyse(it2, role, R, CA.EV.ALL)
                if a["tactic"]:
                    what[f"{role} tactic {a['tactic']['kind']}"] = 1
                for e in a["events"]:
                    what[f"{role} {e['kind']}" + (f" {e.get('how')}" if e["kind"] in ("E3", "E5") else "")] = 1
                if a["then"] is not None:
                    what[f"{role} then"] = 1
                if a["forecast"]:
                    what[f"{role} forecast {a['forecast']}"] = 1
                if a.get("needs_stable"):
                    what[f"{role} forecast: no stable read"] = 1
                if R[role]["c"] > 10:
                    what[f"{role} cut past 10 (forcing)"] = 1
                if R[role]["beyond"]:
                    what[f"{role} an event past the cut"] = 1
        s = CA.new_sentences(it, k, CA.EV.ALL, R)
        sub = it.get("m_kind") if k == "M" else ""
        if k == "G":
            own = R.get("own")
            p2 = bool(own) and any(not CA._named(e, it.get("today")) for e in own["events"]) or bool(own and own["tactic"])
            out["rows"].append(("G", "Q2", bool(s) if p2 else None, what if p2 else {}))
        out["rows"].append((k, sub or "", bool(s), what))
    out["sent_seconds"] = time.perf_counter() - t0
    return out


def main() -> int:
    path = sys.argv[1]
    heads = sys.argv[2:]
    lines = open(path).read().splitlines()
    load0 = C.load_avg()
    t0 = time.time()
    pop = defaultdict(Counter)
    got = defaultdict(Counter)
    forms = defaultdict(Counter)
    said = Counter()
    combo = Counter()
    secs, ssecs = [], []
    plies = defaultdict(list)
    with ProcessPoolExecutor(int(os.environ.get("COST2_WORKERS", "5"))) as ex:
        for r in ex.map(one, lines, chunksize=200):
            ks = r["kinds"]
            combo[" + ".join(sorted(ks))] += 1
            secs.append(r["seconds"])
            ssecs.append(r["sent_seconds"])
            plies[r["key"]].append(r["ply"])
            for k, sub, ok, what in r["rows"]:
                if k == "M" and sub == "explained":
                    pop[("M", "explained")][r["phase"]] += 1
                    continue
                if k == "L":
                    pop[("L", sub)][r["phase"]] += 1
                    pop[("L", "all")][r["phase"]] += 1
                    forms[sub][ok] += 1
                    forms["all"][ok] += 1
                    if ok != "no cost":
                        got[("L", sub)][r["phase"]] += 1
                        got[("L", "all")][r["phase"]] += 1
                    continue
                if k == "G" and sub == "Q2":
                    if ok is None:
                        continue
                    pop[("G", "Q2: its line has an event or tactic today's card does not name")][r["phase"]] += 1
                    if ok:
                        got[("G", "Q2: its line has an event or tactic today's card does not name")][r["phase"]] += 1
                    continue
                key = (k, {"M": f"{sub}", "G": "labelled best/excellent/great/brilliant",
                           "C": "after their mistake or blunder"}[k])
                pop[key][r["phase"]] += 1
                if ok:
                    got[key][r["phase"]] += 1
                    for w in what:
                        said[(k, w)] += 1
    print(f"# COST-2 D: coverage over {os.path.basename(path)}, every game of his in the copy (Q1, Q12); measured {time.strftime('%Y-%m-%d')}")
    for h in heads:
        print(f"run: {h}")
    print()
    print("## Coverage: the population and those that get a COST-2 sentence (L: a good-and-bad line), by kind and phase")
    print("| kind | population | " + " | ".join(PHASES) + " | all |")
    print("|---|---|" + "---|" * (len(PHASES) + 1))
    for key in sorted(pop):
        cells = []
        for ph in PHASES:
            cells.append(f"{pop[key][ph]} (not in M)" if key == ("M", "explained") else pct(got[key][ph], pop[key][ph]))
        tp, tg = sum(pop[key].values()), sum(got[key].values())
        cells.append(f"{tp} (not in M)" if key == ("M", "explained") else pct(tg, tp))
        print(f"| {key[0]} | {key[1]} | " + " | ".join(cells) + " |")
    print()
    print("## L, the good-and-bad line, by its form (Q10)")
    print("| label | but | cost (no effect) | cost (the effect contradicts it) | no cost |")
    print("|---|---|---|---|---|")
    for lab in ("inaccuracy", "mistake", "miss", "blunder", "all"):
        f = forms[lab]
        print(f"| {lab} | {f['but']} | {f['cost (no effect)']} | {f['cost (the effect contradicts it)']} | {f['no cost']} |")
    print()
    print("Moves by the kinds they are in (Q2: a move can be in several; M with its explained moves): "
          + ", ".join(f"{k} {v}" for k, v in sorted(combo.items(), key=lambda kv: (-kv[1], kv[0]))))
    print()
    print("## What the sentences say (items with a sentence, by kind; a sentence can say several)")
    for key in sorted(said):
        print(f"  {key[0]} {key[1]}: {said[key]}")
    print()
    for name, xs in (("run.py's part (today's card, the effect, the lines, the reads; 5 workers)", secs),
                     ("the sentence (coverage.py, its own workers, no engine)", ssecs),
                     ("per move, both", [a + b for a, b in zip(secs, ssecs)])):
        print(f"time, {name}: median {statistics.median(xs):.4f} s, p95 {statistics.quantiles(xs, n=20)[-1]:.4f} s, "
              f"max {max(xs):.4f} s over {len(xs)} moves")
    print(f"coverage.py: {time.time() - t0:.0f} s; the load at its start {load0}, at its end {C.load_avg()}")
    print()
    from tools.why0 import common as W
    C.refuse_live(C.COPY)
    drawn = [f"friends:{r[2]}" if r[3] == "friends" else str(r[2]) for r in W.owner_runs(C.COPY)]
    # checker D: a game played in the app (local, coach, imported) has no platform id; run.py keys it "local-" + the database id, which a
    # re-pull renumbers, so its source and played_at (to the microsecond) are printed beside it as the key that lasts
    import sqlite3
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    local = {f"local-{i}": (s, p) for i, s, p in con.execute("SELECT id, source, played_at FROM games WHERE external_id IS NULL OR external_id = ''")}
    con.close()
    print(f"## The set: every game run.py drew ({len(drawn)}), by platform game id (a game played in the app, with none: its source and "
          f"played_at beside run.py's key): half, his items' plies ({sum(1 for k in drawn if not plies.get(k))} with none: no move of his "
          f"in M, C, G or L)")
    for key in sorted(drawn):
        ps = sorted(plies.get(key, []))
        at = f" ({local[key][0]}, played_at {local[key][1]})" if key in local else ""
        print(f"{key}{at} {'AB'[C.half(key)]} " + (",".join(map(str, ps)) if ps else "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

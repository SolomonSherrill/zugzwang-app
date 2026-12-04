"""COST-1: the events' counts over a run.py output (EXPLANATIONS.md "COST-1", P5, P6, P9). No engine.

    python tools/cost1/counts.py .work/cost1/b_sampleA.jsonl > review/scratch/cost1/b_events.out

Per line role (punish, missed, own) and event kind: the events read (said or named by today's card), and those dropped with
why; the end reads; the set drawn, by platform game id and ply, at the end.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

ROLES = ("punish", "missed", "own")
KINDS = ("E1", "E2", "E3", "E4", "E5")


def load(path: str) -> list[dict]:
    return [json.loads(line) for line in open(path)]


def events_section(items: list[dict]) -> list[str]:
    out = []
    lines = Counter()
    ev = Counter()
    sub = Counter()
    dropped = Counter()
    ends = Counter()
    for it in items:
        for role, ln in it["lines"].items():
            lines[role] += 1
            ends[(role, ln["end"]["how"] or "not read")] += 1
            for e in ln["events"]:
                ev[(role, e["kind"], "named" if e.get("named") else "not named")] += 1
                if e["kind"] in ("E3", "E5"):
                    sub[(role, e["kind"], e.get("how"))] += 1
                if e["kind"] == "E2":
                    sub[(role, "E2", f"{e['ending']} ending, result {e.get('result')}")] += 1
            for kind, why in ln["dropped"]:
                dropped[(role, kind, why)] += 1
    kinds = Counter(k for it in items for k in it["kinds"])
    out.append(f"items {len(items)} in {len({it['key'] for it in items})} games; kinds (a move can be in two): "
               + ", ".join(f"{k} {kinds[k]}" for k in ("M", "C", "G")))
    mk = Counter(it.get("m_kind") for it in items if "M" in it["kinds"])
    out.append("M by today's card: " + ", ".join(f"{k} {mk[k]}" for k in ("no_card", "under", "explained")))
    out.append("")
    out.append("lines read, by role: " + ", ".join(f"{r} {lines[r]}" for r in ROLES))
    out.append("")
    out.append("| role | event | not named by today's card | named by today's card |")
    out.append("|---|---|---|---|")
    for r in ROLES:
        for k in KINDS:
            a, b = ev[(r, k, "not named")], ev[(r, k, "named")]
            if a or b:
                out.append(f"| {r} | {k} | {a} | {b} |")
    out.append("")
    out.append("E2, E3 and E5 by form:")
    for key in sorted(sub):
        out.append(f"  {key[0]} {key[1]} {key[2]}: {sub[key]}")
    out.append("")
    out.append("dropped (the event was on the boards, the rule left it out):")
    for key in sorted(dropped):
        out.append(f"  {key[0]} {key[1]}: {key[2]}: {dropped[key]}")
    out.append("")
    out.append("the end read (P6): " + "; ".join(f"{r} {h} {n}" for (r, h), n in sorted(ends.items())))
    secs = [it["seconds"] for it in items]
    if secs:
        q = statistics.quantiles(secs, n=20)[-1] if len(secs) >= 20 else max(secs)
        out.append(f"seconds per item (today's card, the lines, the events and the end search): median {statistics.median(secs):.3f}, "
                   f"p95 {q:.3f}, max {max(secs):.3f}")
    return out


def set_listing(items: list[dict]) -> list[str]:
    out = ["", "## The set: every item, by platform game id and ply (kinds; the events per line)"]
    for it in sorted(items, key=lambda x: (x["key"], x["ply"])):
        evs = "; ".join(f"{r}: " + ",".join(e["kind"] + ("*" if e.get("named") else "") for e in ln["events"])
                        for r, ln in sorted(it["lines"].items()) if ln["events"])
        out.append(f"{it['key']} ply {it['ply']} {'+'.join(it['kinds'])} {it['phase']} {it['label']}" + (f" | {evs}" if evs else ""))
    return out


def main() -> int:
    items = load(sys.argv[1])
    print(f"# COST-1 events over {os.path.basename(sys.argv[1])} (* = named by today's card)")
    for line in events_section(items) + set_listing(items):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())

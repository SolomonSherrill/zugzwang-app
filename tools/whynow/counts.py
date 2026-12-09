"""WHY-NOW B's counts (W2-W6), from population.jsonl and items.jsonl, no engine.

    python tools/whynow/counts.py > review/scratch/whynow/b_counts.out
    python tools/whynow/counts.py --set > review/scratch/whynow/b_items.set.txt   # the set drawn: game id, ply, kind, verdict, said

Per kind (G good moves, C missed chances): the population and why moves are out; the tested items by verdict (illegal, fails, less,
already, untestable); the silences (recapture, exchange, not named); the change kinds (the one named, and every kind that fits); by tactic
kind, phase and half; and the G moves the app's card already explains.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.whynow import common as C  # noqa: E402

VERDICTS = ("illegal", "fails", "less", "already", "untestable")
MADE = ("illegal", "fails", "less")
CHANGES = ("king", "cleared", "put", "unprotected", "defender", "line")


def load(path):
    return [json.loads(s) for s in open(path)]


def pct(a: int, b: int) -> str:
    return f"{a}/{b} = {a / b:.3f}" if b else f"{a}/0"


def table(title: str, items: list[dict], key) -> None:
    by = defaultdict(list)
    for it in items:
        by[key(it)].append(it)
    print(f"\n{title}")
    print(f"  {'':16} {'n':>6} " + " ".join(f"{v:>10}" for v in VERDICTS) + f" {'made':>14} {'said':>6}")
    for k in sorted(by, key=str):
        xs = by[k]
        vc = Counter(x["verdict"] for x in xs)
        made = sum(vc[v] for v in MADE)
        said = sum(1 for x in xs if x.get("sentence"))
        print(f"  {str(k):16} {len(xs):>6} " + " ".join(f"{vc[v]:>10}" for v in VERDICTS) + f" {pct(made, len(xs)):>14} {said:>6}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pop", default=str(C.DATA / "population.jsonl"))
    ap.add_argument("--items", default=str(C.DATA / "items.jsonl"))
    ap.add_argument("--set", action="store_true")
    ap.add_argument("--title", default="WHY-NOW B: the population and the test (EXPLANATIONS.md \"WHY-NOW\", W2-W6)")
    a = ap.parse_args()
    pop = load(a.pop)
    items = load(a.items)
    if a.set:
        print(f"# {a.title.split(':')[0]}: every tested item: platform game id, ply, kind, verdict, said (house rule)")
        for it in sorted(items, key=lambda x: (x["key"], x["ply"], x["kind"])):
            print(f"{it['key']} ply {it['ply']} {it['kind']} {it.get('verdict', 'error')} {'said' if it.get('sentence') else '-'}")
        return 0
    errors = [it for it in pop if "error" in it]
    no_side = [it for it in pop if it.get("no_side")]
    pop = [it for it in pop if "error" not in it and not it.get("no_side")]
    print(a.title)
    print(f"population file: {len(pop)} moves, games without his side {len(no_side)}, errors {len(errors)}")
    print(f"items file: {len(items)} tested, errors {sum(1 for it in items if 'error' in it)}")
    for kind in ("G", "C"):
        p = [it for it in pop if it["kind"] == kind]
        outs = Counter(it.get("out", "in") for it in p)
        name = "G, his good moves (best, excellent, great, brilliant)" if kind == "G" else \
            "C, his missed chances (after their mistake or blunder, his inaccuracy, miss, mistake or blunder)"
        print(f"\n== {name}")
        print(f"  all: {len(p)}; " + "; ".join(f"{k} {v}" for k, v in sorted(outs.items())))
        print(f"  with a tactic that wins (tested): {pct(outs['in'], len(p))}")
        xs = [it for it in items if it["kind"] == kind and "error" not in it]
        vc = Counter(it["verdict"] for it in xs)
        made = sum(vc[v] for v in MADE)
        print(f"  verdicts: " + "; ".join(f"{v} {vc[v]}" for v in VERDICTS))
        testable = len(xs) - vc["untestable"]
        print(f"  made it work (illegal + fails + less): {pct(made, len(xs))} of the tested, {pct(made, testable)} of the testable")
        print(f"  already there before their move (nothing said): {pct(vc['already'], len(xs))} of the tested, "
              f"{pct(vc['already'], testable)} of the testable")
        mk = [it for it in xs if it["verdict"] in MADE]
        sil = Counter(it.get("silent", "said" if it.get("sentence") else "?") for it in mk)
        first = ("said", "recapture", "exchange", "not named")          # B's order (b_counts.out), then round 2's silences
        order = [k for k in first if k in sil] + sorted(k for k in sil if k not in first)
        print("  of the made-it-work: " + "; ".join(f"{k} {sil[k]}" for k in order))
        said = [it for it in mk if it.get("sentence")]
        nk = Counter(it["change"]["kind"] for it in said)
        print("  the change named (first that fits): " + "; ".join(f"{c} {nk[c]}" for c in CHANGES))
        fits = Counter(f["kind"] for it in mk if not it.get("recapture") and not it.get("exchange") for f in it.get("fits", []))
        print("  every kind that fits (made it work, not recapture or exchange): " + "; ".join(f"{c} {fits[c]}" for c in CHANGES))
        co = Counter(len(it.get("fits", [])) for it in said)
        print("  kinds that fit per said sentence: " + "; ".join(f"{k}: {v}" for k, v in sorted(co.items())))
        vbk = Counter((it["change"]["kind"], it["verdict"]) for it in said)
        print("  named kind by verdict: " + "; ".join(f"{c} {'/'.join(str(vbk[(c, v)]) for v in MADE)}" for c in CHANGES)
              + "  (illegal/fails/less)")
        table("  by tactic kind", xs, lambda it: it["tactic"]["kind"])
        table("  by phase", xs, lambda it: it["phase"])
        table("  by half (A = 0, B = 1)", xs, lambda it: it["half"])
        table("  by label", xs, lambda it: it["label"])
        if kind == "G":
            table("  by the app's card today", xs, lambda it: it.get("card") or "no card")
        ut = Counter(it.get("why") for it in xs if it["verdict"] == "untestable")
        print("  untestable: " + "; ".join(f"{k} {v}" for k, v in ut.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

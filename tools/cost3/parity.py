"""COST-3 B: the app's builder (`zugzwang/core/cost/item.py`) against COST-2's run.py items, no engine (EXPLANATIONS.md "COST-3").

    python tools/cost3/parity.py [--games N]     # a seeded sample of the copy's games (sha1("cost3-parity:" + game id)); all with 0

For each of his moves in M (opening, endgame) or L, the item read_item builds from the stored rows, its reads copied from COST-2's
items2.jsonl (the same lines, so the same reads), is compared with COST-2's item: the phase, the lines, and the texts with COST-3's two
fixes off (`events.CAP`, `tactics.TRIGGER`), which must be COST-2's; then with them on, the texts that change are counted. Prints a
summary line and every difference. Reads the copy (`.work/cost2/copy.db`), never the live database.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost2 import common as C  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=300)
    a = ap.parse_args()
    from tools.cost1 import population as PO
    from tools.why0 import common as W
    from zugzwang.core.cost import cards as CA
    from zugzwang.core.cost import events as EV
    from zugzwang.core.cost import item as IT
    from zugzwang.core.cost import tactics as TA
    C.refuse_live(C.COPY)
    t0 = time.time()
    old = {}
    with open(C.DATA / "items2.jsonl") as f:
        for ln in f:
            it = json.loads(ln)
            old[(str(it["key"]), it["ply"])] = it
    runs = W.owner_runs(C.COPY)
    runs.sort(key=lambda r: C.sha(f"cost3-parity:{r[2]}"))
    if a.games:
        runs = runs[: a.games]
    n = same = diff = changed = 0
    by_set: dict = {}
    out = []
    for row in runs:
        g = W.owner_game(row, C.COPY)
        by_ply = {m.ply: m for m in g.plies}
        rows = g.rows
        for m in g.plies:
            o = old.get((str(g.key), m.ply))
            today = PO.today(g, rows, m)[0] if o is not None else None
            it = IT.read_item(by_ply, m.ply, g.final_lines, g.player, today)
            if it is None and o is None:
                continue
            want_sets = [] if o is None else (
                (["M"] if "M" in o["kinds"] and o.get("m_kind") != "explained" and o["phase"] in IT.M_PHASES else [])
                + (["L"] if "L" in o["kinds"] else []))
            if it is None:
                if want_sets:
                    out.append(f"MISSING {g.key} ply {m.ply} {want_sets}")
                    diff += 1
                continue
            n += 1
            probs = []
            if o is None:
                probs.append("no COST-2 item")
            else:
                if it["sets"] != want_sets:
                    probs.append(f"sets {it['sets']} != {want_sets}")
                if it["phase"] != o["phase"]:
                    probs.append(f"phase {it['phase']} != {o['phase']}")
                for role, lj in it["lines"].items():
                    ol = o["lines"].get(role)
                    if ol is None or ol["ucis"] != lj["ucis"] or ol["root"] != lj["root"]:
                        probs.append(f"line {role}")
                    else:
                        lj["sc"], lj["sc_how"], lj["stable"] = ol.get("sc"), ol.get("sc_how") or "copied", ol.get("stable")
                if it.get("effect") != o.get("effect"):
                    probs.append(f"effect {it.get('effect')!r} != {o.get('effect')!r}")
                EV.CAP, TA.TRIGGER = False, False
                s = IT.say(it)
                o2 = dict(o)
                want_m = " ".join(CA.new_sentences(o2, "M")) or None if "M" in it["sets"] else None
                want_l = None
                if "L" in it["sets"]:
                    wl = CA.good_bad(o2)[0]
                    want_l = wl + "." if wl else None
                    if want_m is not None and CA.good_bad(o2)[1] != "but":
                        want_l = None
                if s["sentence"] != want_m:
                    probs.append(f"M: {s['sentence']!r} != {want_m!r}")
                if s["line"] != want_l:
                    probs.append(f"L: {s['line']!r} != {want_l!r}")
                EV.CAP, TA.TRIGGER = True, True
                s2 = IT.say(it)
                for k in it["sets"]:
                    key = "sentence" if k == "M" else "line"
                    st = by_set.setdefault(k + (" " + it["phase"] if k == "M" else ""), [0, 0, 0])
                    st[0] += 1
                    st[1] += s[key] is not None
                    if s[key] != s2[key]:
                        st[2] += 1
                if s != s2:
                    changed += 1
            if probs:
                diff += 1
                out.append(f"DIFF {g.key} ply {m.ply}: " + "; ".join(probs))
            else:
                same += 1
    print(f"# COST-3 parity.py ({time.strftime('%Y-%m-%d')}): games {len(runs)}, his moves in M (opening, endgame) or L {n}; "
          f"the same as COST-2's item with CAP and TRIGGER off {same}, different {diff}; texts the two fixes change {changed}; "
          f"{time.time() - t0:.0f} s, no engine; load {C.load_avg()}")
    for k, (tot, said, ch) in sorted(by_set.items()):
        print(f"  {k}: moves {tot}, said (fixes off) {said}, changed by the fixes {ch}")
    for ln in out:
        print(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())

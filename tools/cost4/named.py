"""COST-4 B (V4): COST-2's marker items in COST-4's sets that were judged partly, false or "not the real reason", by name, with the
COST-3 core's text and COST-4's (no engine). Writes the test fixture and the table.

    python tools/cost4/named.py   # -> tests/fixtures/cost4_named_items.json, review/scratch/cost4/b_named.out
"""
from __future__ import annotations

import json
import re
import sys
import time

from tools.cost4 import common as C  # noqa: E402
from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import reason as RS

LINE = re.compile(r"^(R\d-\d+) (\S+) ply (\d+) ([MGCL]) (\w+): (.*) => \('(\w+)', '(\w+)'\)$")


def marked() -> list[dict]:
    out = []
    for name in ("marks.out", "marks2.out"):
        for line in (C.ROOT / "review" / "scratch" / "cost2" / name).read_text().splitlines():
            m = LINE.match(line)
            if not m:
                continue
            label, key, ply, kind, phase, notes, true, why = m.groups()
            if kind == "L" or (kind == "M" and phase != "middlegame"):
                continue
            if true == "true" and why == "yes":
                continue
            out.append({"label": label, "key": key, "ply": int(ply), "kind": kind, "phase": phase, "marked": [true, why],
                        "notes": notes})
    return out


def main() -> int:
    want = {(d["key"], d["ply"]): d for d in marked()}
    found = {}
    for it in C.items():
        k = (it["key"], it["ply"])
        if k in want:
            found[k] = it
    rows = []
    for k, d in want.items():
        it = found.get(k)
        if it is None:
            rows.append({**d, "missing": True})
            continue
        R = CA.reads(it, EV.ALL)
        cost3 = " ".join(CA.new_sentences(it, d["kind"], EV.ALL, R)) or None
        cost4 = " ".join(RS.sentences(it, d["kind"], RS.ALL, R)) or None
        rows.append({**d, "item": it, "cost3": cost3, "cost4": cost4})
    rows.sort(key=lambda r: r["label"])
    fx = C.ROOT / "tests" / "fixtures" / "cost4_named_items.json"
    fx.write_text(json.dumps({"note": "COST-4 B (V4): COST-2's marker items in COST-4's sets judged partly, false or not the real "
                                      "reason; positions and game ids from the owner's games (not published)",
                              "items": [{k: v for k, v in r.items() if k != "notes"} for r in rows if "item" in r]}, indent=1) + "\n")
    with open(C.SCRATCH / "b_named.out", "w") as f:
        f.write(f"# COST-4 named.py ({time.strftime('%Y-%m-%d')}): COST-2's marker items in M middlegame, G and C judged partly, false "
                f"or not the real reason: {len(rows)}; silent now {sum(1 for r in rows if r.get('item') and not r['cost4'])}; "
                f"missing {sum(1 for r in rows if r.get('missing'))}\n")
        for r in rows:
            f.write(f"\n{r['label']} {r['key']} ply {r['ply']} {r['kind']} {r['phase']} (marked {r['marked'][0]}, reason "
                    f"{r['marked'][1]})\n  notes: {r['notes'][:600]}\n  cost3: {r.get('cost3')}\n  cost4: {r.get('cost4')}\n")
    print(open(C.SCRATCH / "b_named.out").readline().strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())

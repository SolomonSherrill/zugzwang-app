"""COST-4 D: the markers' round-1 items as a test fixture (the item, the sentence they marked, their decided answer, today's sentence). No
engine.

    python tools/cost4/marks_fixture.py R1 review/scratch/cost4/marks.set.txt

Writes tests/fixtures/cost4_marks_<tag>.json (excluded from the public export: it carries his games).
"""
from __future__ import annotations

import json
import re
import sys

from tools.cost4 import common as C  # noqa: E402
from zugzwang.core.cost import reason as RS  # noqa: E402


def main() -> int:
    tag, set_path = sys.argv[1], sys.argv[2]
    keys = json.load(open(C.DATA / "marks" / tag / "keys.json"))
    tally = (C.SCRATCH / "marks.out").read_text() if tag == "R1" else (C.SCRATCH / f"marks_{tag}.out").read_text()
    dec = {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(r"^(\S+-\d{3}) .*=> \('(\w+)', '(\w+)'\)$", tally, re.M)}
    want = {(k["game"], k["ply"]): k for k in keys}
    out = []
    for it in C.items():
        k = want.get((it["key"], it["ply"]))
        if k:
            now = " ".join(RS.sentences(it, k["kind"])) or None
            out.append({"label": k["key"], "kind": k["kind"], "marked": k["new"], "decided": dec.get(k["key"]), "now": now, "item": it})
    out.sort(key=lambda d: d["label"])
    p = C.ROOT / "tests" / "fixtures" / f"cost4_marks_{tag}.json"
    p.write_text(json.dumps(out, indent=0))
    print(f"# COST-4 marks_fixture.py: {len(out)} items of {tag}; changed since marked {sum(1 for d in out if d['now'] != d['marked'])}; "
          f"silent now {sum(1 for d in out if d['now'] is None)}")
    for d in out:
        if d["now"] != d["marked"]:
            print(f"{d['label']} {d['kind']} {d['decided']}: {d['marked']} -> {d['now']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

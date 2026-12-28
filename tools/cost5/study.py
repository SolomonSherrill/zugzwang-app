"""COST-5 C: M5 as an EXPLAIN-MAP study (tools/xmap/diff.py), his games, both halves. No engine.

    python tools/cost5/study.py                    # .work/xp/COST-5/study.jsonl and its .meta.json
    python tools/xmap/diff.py .work/xp/COST-5/study.jsonl --half B --by label,phase,tactical

One row per move M5 speaks on: the baseline's families and "cost5", the text as Review's dev build shows it. Where WHY-NOW speaks it keeps the
slot, so the move is left out (counted).
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost5 import common as C  # noqa: E402


def main() -> int:
    from tools.cost5.read import new_card
    said = {(x["key"], x["ply"]): x for h in "AB" for x in C.rows(C.DATA / f"items{h}.jsonl")
            if x["source"] == "his" and x["set"] == "M5" and x["r"].get("sentence")}
    out = C.DATA / "study.jsonl"
    n = wn = 0
    with open(out, "w") as f:
        for b in C.rows(C.MAIN / "review" / "scratch" / "xmap" / "baseline.jsonl"):
            x = said.pop((b["key"], b["ply"]), None) if b["corpus"] == "his" else None
            if x is None:
                continue
            if "why_now" in b["families"]:
                wn += 1
                continue
            f.write(json.dumps({"corpus": "his", "key": b["key"], "ply": b["ply"], "families": b["families"] + ["cost5"], "text": [new_card(x)]}) + "\n")
            n += 1
    sha = json.loads((C.MAIN / ".work" / "xp" / "copy.json").read_text())["sha256"]
    out.with_suffix(".meta.json").write_text(json.dumps({"copy_sha256": sha}) + "\n")
    print(f"COST-5 study, {C.now()}: {n} moves M5 speaks on; {wn} left out (WHY-NOW speaks there); {len(said)} not in the baseline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

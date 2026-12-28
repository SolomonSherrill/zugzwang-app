"""EXPLAIN-FIX-2 C5: the settled losses said only since the line is read 16 half-moves far, not 12: a study of their own for marks.py. No engine.

    python tools/xfix2/late.py OUT NEW_STUDY[,NEW_STUDY]
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402


def late(r: dict) -> bool:
    """"by move N" more than 12 half-moves after the reply."""
    m = re.search(r" by move (\d+)", r["card"] or "")
    if m is None or r["form"] != "settled":
        return False
    b = r["fen"].split()
    first = int(b[5]) + (b[1] == "b")                      # the number of the reply's move
    return int(m.group(1)) - first >= 6


def main() -> int:
    out, new = sys.argv[1:3]
    rows = [{**r, "families": ["settled late"], "texts": [r["card"]], "reword": True, "form": None} for r in X.rows(*new.split(",")) if r["card"] and late(r)]
    (X.DATA / f"{out}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    shutil.copy(X.DATA / f"{new.split(',')[0]}.meta.json", X.DATA / f"{out}.meta.json")
    print(len(rows), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""EXPLAIN-FIX-2, the second check: the plain losses whose card is new or other than in an earlier study, as a study of their own for marks.py. No engine.

    python tools/xfix2/changed.py OUT OLD[,OLD] NEW[,NEW]
"""
from __future__ import annotations

import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402


def main() -> int:
    out, old, new = sys.argv[1:4]
    was = {(r["corpus"], r["key"], r["ply"]): r["card"] for r in X.rows(*old.split(","))}
    rows = [{**r, "families": ["plain loss new"], "texts": [r["card"]], "reword": True, "form": None} for r in X.rows(*new.split(","))
            if r["card"] and r["source"] == "loss" and r["label"] in X.ERRORS and r["card"] != was[(r["corpus"], r["key"], r["ply"])]
            and X.plain_loss(r["fen"], r["played"], r["after"], traded=True)]
    (X.DATA / f"{out}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    shutil.copy(X.DATA / f"{new.split(',')[0]}.meta.json", X.DATA / f"{out}.meta.json")
    print(len(rows), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

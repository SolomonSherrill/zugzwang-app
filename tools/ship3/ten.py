"""SHIP-3 C6: the ten sentences he approved on CHAIN-1's read page, as positions with their searches recorded (tests/data/ship3_ten.json, read by tests/test_ship3_chain.py).

    python tools/ship3/ten.py        # from the page's key, the silent files and the searches CHAIN-1 kept; no engine; no game id is written
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from pathlib import Path  # noqa: E402

XP = Path.home() / "zugzwang" / ".work" / "xp" / "CHAIN-1"
KEY = Path.home() / "zugzwang" / ".work" / "design" / "reads" / "CHAIN-1-read.key.json"
OUT = Path(__file__).resolve().parents[2] / "tests" / "data" / "ship3_ten.json"
KEEP = ("fen", "uci", "best", "pv", "after", "sb", "sa", "prev", "reply", "reply_label", "reply_best", "next")


def main() -> int:
    from zugzwang.core.chain import item as IT
    kept: dict = {}
    for p in sorted(XP.glob("reads.*.jsonl")):
        for x in map(json.loads, open(p)):
            kept[x["k"]] = x.get("multi", x.get("test"))
    rows = {}
    for p in sorted(XP.glob("silent.*.jsonl")):
        for r in map(json.loads, open(p)):
            rows[str(r["key"]), r["ply"]] = r
    out = []
    for k in json.loads(KEY.read_text()):
        r = rows[str(k["game"]), k["ply"]]
        it, searches = {q: r.get(q) for q in KEEP}, {}

        def many(b, n):
            searches[f"{b.fen()}|{n}"] = kept[f"{b.fen()}|m{n}|16"]
            return searches[f"{b.fen()}|{n}"]

        def test(b, m=None):
            searches[f"{b.fen()}|{m.uci() if m else ''}|test"] = kept[f"{b.fen()}|{m.uci() if m else ''}|14"]
            return searches[f"{b.fen()}|{m.uci() if m else ''}|test"]
        got = IT.judge(it, many, test)
        out.append({"n": k["n"], "approved": k["sentence"], "marks": k["marks"], "item": it, "searches": searches})
        print(k["n"], "as approved" if got.get("sentence") == k["sentence"] else f"NOW {got.get('sentence') or got.get('silent')}\n   WAS {k['sentence']}")
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    print(OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

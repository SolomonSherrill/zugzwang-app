"""SHIP-3 C: the positions of the last checker's mends, for tests/test_ship3_chain.py (tests/data/ship3_mends.json): board, moves and stored lines only, no game id.

    python tools/ship3/mends.py SAID.jsonl ...     # judged runs from before the mends (tools/chain1/run.py)"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEEP = ("fen", "uci", "best", "pv", "after", "sb", "sa", "prev", "reply", "reply_label", "reply_best", "next")
#: (what it shows, how the sentence began before the mends)
WANT = [("a piece comes back a move later", "9.O-O lets Black fork"), ("as much comes back", "16...Bc5 lets White fork"), ("his own line plays the same trap later", "6.Bd3 misses 6.g4"),
        ("a queen for a queen and more", "13.Qa3 lets Black fork"), ("a clean piece keeps its clause", "31.Nc5 lets Black fork")]


def main(files: list[str]) -> int:
    out = []
    rows = [json.loads(x) for p in files for x in open(p)]
    for what, start in WANT:
        r = next(r for r in rows if r["out"].get("sentence", "").startswith(start))
        out.append({"what": what, "before": r["out"]["sentence"], "item": {k: r.get(k) for k in KEEP}})
    (ROOT / "tests" / "data" / "ship3_mends.json").write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    print(len(out), "cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

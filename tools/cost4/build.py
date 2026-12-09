"""COST-4 V1: COST-2's items with the second-best stored line on every good move (no engine).

    python tools/cost4/build.py        # .work/cost2/items2.jsonl -> .work/cost4/items4.jsonl

The second-best line (V3.3) is the first of the stored lines (`move_analyses.lines_json`, the analysis's MultiPV from the position
before the move) whose first move is not the move played; its score is the side to move's (his). Read from .work/cost4/copy.db.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time

from tools.cost4 import common as C  # noqa: E402


def runs_by_key(path) -> dict[str, int]:
    from tools.why0 import common as W
    out = {}
    for run_id, _gid, ext, source, _colour in W.owner_runs(path):
        out[f"friends:{ext}" if source == "friends" else str(ext)] = run_id
    return out


def second_line(lines: list, played: str, root: str, colour: str) -> dict | None:
    for ln in lines or []:
        u = ln.get("uci") or []
        if u and u[0] != played:
            return {"root": root, "ucis": list(u), "x": colour, "cp": ln.get("cp"), "mate": ln.get("mate")}
    return None


def main() -> int:
    C.refuse_live(C.COPY)
    t0 = time.time()
    runs = runs_by_key(C.COPY)
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    n = g = miss = 0
    with open(C.ITEMS4, "w") as out:
        for it in C.items(C.ITEMS2):
            if "G" in it["kinds"]:
                g += 1
                rid = runs.get(it["key"])
                row = con.execute("SELECT lines_json FROM move_analyses WHERE run_id = ? AND ply = ?", (rid, it["ply"])).fetchone() \
                    if rid is not None else None
                lines = json.loads(row[0]) if row and row[0] else []
                it["second"] = second_line(lines, it["uci"], it["fen"], it["colour"])
                if it["second"] is None:
                    miss += 1
            out.write(json.dumps(it) + "\n")
            n += 1
    print(f"# COST-4 build.py ({time.strftime('%Y-%m-%d')}): items {n}; good moves {g}, with no second line {miss}; "
          f"{time.time() - t0:.0f} s, no engine")
    return 0


if __name__ == "__main__":
    sys.exit(main())

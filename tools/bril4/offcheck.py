"""BRIL-4B B (BRILLIANT.md "BRIL-4B", Q5): with both switches off nothing changes. Labels every complete run of the copy from
its stored rows as the relabel does (`label_game`, the game's ratings; BR-F's and BR-H's stored searches only, never a search) and
prints a hash over (platform key, run, ply, label) and the label counts. Run it on the branch and on main's tree: the two lines match.

    ZUGZWANG_DB=<copy> ZUGZWANG_DATA_DIR=<tmp> python tools/bril4/offcheck.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(os.environ.get("BRIL4_TREE", str(Path(__file__).resolve().parents[2])))
sys.path.insert(0, str(ROOT))

from zugzwang import config as C  # noqa: E402
from zugzwang.core import labelling as L  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402


def main() -> None:
    t0 = time.monotonic()
    load0 = " ".join(f"{x:.2f}" for x in os.getloadavg())
    db = Database(Path(os.environ["ZUGZWANG_DB"]), read_only=True)
    runs = db._conn.execute("SELECT r.id, g.external_id, g.id, g.source, g.pgn, r.final_lines_json FROM analysis_runs r"
                            " JOIN games g ON g.id = r.game_id WHERE r.completed_at IS NOT NULL ORDER BY r.id").fetchall()
    h = hashlib.sha256()
    counts: Counter = Counter()
    n = 0
    for rid, ext, gid, source, pgn, final in runs:
        key = str(ext) if ext else f"local-{gid}"
        plies = db.load_move_analyses(rid)
        if not plies:
            continue
        out = L.label_game(plies, json.loads(final) if final else [], ratings=L.game_ratings(source, pgn))
        for ma in out:
            h.update(f"{key} {rid} {ma.ply} {ma.classification}\n".encode())
            counts[ma.classification] += 1
            n += 1
    print(f"tree {ROOT}; switches MATE_IS_THE_MOVE={getattr(C, 'BRILLIANT_MATE_IS_THE_MOVE', 'absent')}"
          f" CEILING_WITHOUT_MOVE={getattr(C, 'BRILLIANT_CEILING_WITHOUT_MOVE', 'absent')}")
    print(f"runs {len(runs)}; plies {n}; sha256 {h.hexdigest()}")
    print("labels " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"{time.monotonic() - t0:.1f} s, one process, load {load0} before, "
          + " ".join(f"{x:.2f}" for x in os.getloadavg()) + " after")


if __name__ == "__main__":
    main()

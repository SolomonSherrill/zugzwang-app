"""SHIP-1 B: two copies relabelled to version 15 by different paths, label for label. No engine.

    python tools/ship1/v15_paths.py <copy A> <copy B> [--out review/scratch/ship1/b_paths.out]

Copy A went 12 -> 14, the catch-up at 14.1, -> 15, the catch-up at 15.1; copy B 12 -> 15 and one catch-up at 15.1 (the owner's path).
Every stored label, keyed by platform game id, ply and run order, compared; read only.
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

Q = ("SELECT g.external_id, m.ply, m.classification FROM move_analyses m JOIN analysis_runs r ON r.id = m.run_id "
     "JOIN games g ON g.id = r.game_id ORDER BY r.id, m.ply")


def labels(path: str) -> dict:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    return {(gid, ply, i): c for i, (gid, ply, c) in enumerate(con.execute(Q))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "review" / "scratch" / "ship1" / "b_paths.out"))
    x = ap.parse_args()
    a, b = labels(x.a), labels(x.b)
    diff = sorted(k for k in a if a[k] != b.get(k))
    with open(x.out, "w") as f:
        print(f"== SHIP-1 B: {Path(x.a).name} vs {Path(x.b).name}, every stored label", file=f)
        print(f"   rows {len(a)} / {len(b)}; brilliant rows {sum(v == 'brilliant' for v in a.values())} / "
              f"{sum(v == 'brilliant' for v in b.values())}; labels that differ: {len(diff)}", file=f)
        for gid, ply, _ in diff:
            print(f"   differs: {gid} ply {ply}", file=f)
    print(open(x.out).read())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

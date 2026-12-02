"""COACH-3 D: the coach's blunder cap, measured on COACH-3 B's positions (keyed by platform game id + stored ply, the set
in review/scratch/coach3/b_positions.set.txt; this script checks its set against that list and prints the check).

For each Maia label and each cap c: the mean loss a move (the coach's win probability given up against its best move,
Stockfish 18 depth 10, measure.py's) of Maia's distribution restricted to the moves searched whose loss is at most c,
renormalised; where none is, the best move. Cap 0.05 is the sound set alone (B's budget); "none" is Maia unrestricted.
spar.py's BLUNDER_CAP (0.20) and SOUND_ALL_MOVES read this table: held to the sound set, the coach gives up far less a
move than the opponents of the user's level do (b_measure.md), so only the pointed move is held to it.

Run: .venv/bin/python -m tools.coach3.cap [--cache <B's cache folder, default <main>/.work/coach3>] [--main <checkout>]
Reads B's cache only (positions.json, engine.json, maia_23m.json); no engine, no Maia, no database.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS = (1300, 1500, 1700, 1900, 2100, 2300)
CAPS = (0.05, 0.10, 0.15, 0.20, 0.30, None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", default=str(ROOT), help="the checkout whose .work/coach3 holds B's cache")
    ap.add_argument("--cache", default=None)
    a = ap.parse_args()
    cache = Path(a.cache) if a.cache else Path(a.main) / ".work" / "coach3"
    pos = json.loads((cache / "positions.json").read_text())
    maia = json.loads((cache / "maia_23m.json").read_text())
    eng = {f"{r['key']}:{r['ply']}": r for r in json.loads((cache / "engine.json").read_text())}
    keys = sorted(k for k in (f"{o['key']}:{o['ply']}" for o in pos["positions"]) if k in eng)
    listed = set()
    set_file = ROOT / "review" / "scratch" / "coach3" / "b_positions.set.txt"
    for line in set_file.read_text().splitlines():
        if line and not line.startswith("#"):
            gid, ply = line.split()[:2]
            listed.add(f"{gid}:{ply}")
    print("# COACH-3 D: the blunder cap on COACH-3 B's positions (tools/coach3/cap.py)")
    print(f"# positions: {len(keys)}; the same set as b_positions.set.txt: {set(keys) == listed} "
          f"({len(listed)} listed)")
    print("# mean loss a move (win probability) of Maia restricted to loss <= cap, renormalised")
    print("label  " + "  ".join(f"{('cap ' + format(c, '.2f')) if c is not None else 'none':>9}" for c in CAPS))
    for label in LABELS:
        row = []
        for cap in CAPS:
            tot = 0.0
            for k in keys:
                loss = {c["move"]: c["loss"] for c in eng[k]["cands"]}
                pr = {m: p for m, p in maia["res"][k].get(str(label), [])
                      if m in loss and (cap is None or loss[m] <= cap)}
                s = sum(pr.values())
                tot += (min(loss.values()) if s <= 0 else sum(p * loss[m] for m, p in pr.items()) / s)
            row.append(tot / len(keys))
        print(f"{label:<6} " + "  ".join(f"{v:>9.4f}" for v in row))


if __name__ == "__main__":
    main()

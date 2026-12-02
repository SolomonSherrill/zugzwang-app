#!/usr/bin/env python3
"""OPEN-6 C: the "At your level" and "You" scores (zugzwang.core.repertoire), beside the drawing's (O6Explore, scores.py).

    ZUGZWANG_DB=<copy> .venv/bin/python tools/open6/scores.py --files DIR [--bands 4 5 6] [--speed blitz] [--today 2026-12-01]

DIR holds the "Your level" files (their manifest names, zugzwang-explorer-<speed>-<band>.zex); each file's sha256 is compared with the app's
manifest (the hosted files), so the figures say whether the hosted files give the same.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "open6"))

from zugzwang.core import explorer as E  # noqa: E402
from zugzwang.core import repertoire as RP  # noqa: E402
from not_covered import eco_rows  # noqa: E402

DRAWING = {"Caro-Kann Defense": 49.5, "French Defense": 49.2, "Sicilian Defense": 49.0, "Scandinavian Defense": 49.0,
           "King's Indian Defense": 48.6, "Modern Defense": 48.4, "Four Knights Game": 48.1, "Slav Defense": 46.3,
           "Queen's Gambit Declined": 45.6, "Queen's Gambit Accepted": 43.3, "Scotch Game": 54.5, "Ruy Lopez": 52.6,
           "Queen's Pawn Game": 51.9, "Italian Game": 51.8, "English Opening": 51.8}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", required=True)
    ap.add_argument("--bands", nargs="*", type=int, default=[4, 5, 6])
    ap.add_argument("--speed", default="blitz")
    ap.add_argument("--today", default=date.today().isoformat())
    a = ap.parse_args()
    specs = [E.spec(E.level_id(b, a.speed)) for b in a.bands]
    paths = [Path(a.files) / s.file for s in specs]
    for p, s in zip(paths, specs):
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        print(f"{p.name}: sha256 {h[:16]}…, the manifest's {s.sha256[:16]}…: {'the same' if h == s.sha256 else 'DIFFERENT'}")
    files = [E.ExplorerFile(p) for p in paths]
    rows = eco_rows()
    db = os.environ.get("ZUGZWANG_DB")
    games = RP.load_games(db, date.fromisoformat(a.today)) if db else []
    print(f"\n{'opening':26s} {'chooser':7s} {'games':>9s} {'score':>6s} {'drawing':>7s}   you (as the chooser)")
    for name, want in DRAWING.items():
        side, d = RP.opening_side(name, rows)            # whose opening it is, and its moves ending on that side's move
        c = RP.level_counts(files, d)
        sc = RP.side_score(c, side)
        n, w, dr = RP.your_counts(games, name, side)
        you = f"{100 * RP.score(n, w, dr):.1f}% of {n}" if n >= RP.MIN_YOURS else f"({n} games)"
        print(f"{name:26s} {side:7s} {c[0]:9d} {100 * sc:6.1f} {want:7.1f}   {you}   [{RP.san_text(d)}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

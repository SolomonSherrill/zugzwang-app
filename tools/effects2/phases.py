"""EFFECTS-2: Lichess's divider (`zugzwang/core/divider.py`) on his games, for the moves EVAL-0 stored without a phase (source "his").

    python tools/effects2/phases.py > review/scratch/effects2/phases.out   # .work/effects2/phases.json: key -> [middle, end]

The games' PGNs from EVAL-0's backup-API copy (read only). The board at index p is the one before the move at ply p (index 0 the start).
Checked against the phase EVAL-0 stored on his "owner" items (the same games, where it has one).
"""
from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess.pgn  # noqa: E402

from tools.effects2 import common as E  # noqa: E402
from zugzwang.core import divider as DV  # noqa: E402


def load() -> dict:
    return json.load(open(E.DATA / "phases.json"))


def phase(phases: dict, key: str, ply: int) -> str | None:
    if key not in phases:
        return None
    middle, end = phases[key]
    return DV.phase_at(ply, middle, end)


def main() -> int:
    E.refuse_live(E.COPY)
    want = set()
    stored = []
    for l in open(E.E1.EVAL0 / "moves.jsonl"):
        it = json.loads(l)
        if it["source"] in ("his", "owner"):
            want.add(it["key"])
        if it["source"] == "owner" and it.get("phase"):
            stored.append((it["key"], it["ply"], it["phase"]))
    con = sqlite3.connect(f"file:{E.COPY}?mode=ro", uri=True)
    out = {}
    for ext, pgn in con.execute("SELECT external_id, pgn FROM games"):
        key = str(ext)
        if key not in want or not pgn:
            continue
        g = chess.pgn.read_game(io.StringIO(pgn))
        if g is None:
            continue
        b = g.board()
        placements = [b.board_fen()]
        for m in g.mainline_moves():
            b.push(m)
            placements.append(b.board_fen())
        out[key] = list(DV.divide(placements))
    con.close()
    E.DATA.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(E.DATA / "phases.json", "w"))
    agree = Counter()
    for key, ply, ph in stored:
        if key in out:
            agree[phase(out, key, ply) == ph] += 1
    print(f"# EFFECTS-2 (2026-12-03): Lichess's divider on his games from EVAL-0's copy: {len(out)} of {len(want)} games divided")
    print(f"against the phase EVAL-0 stored on his owner items: the same {agree[True]}, different {agree[False]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

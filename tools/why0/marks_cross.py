"""WHY-0 C: what the markers' verdicts say about B's own signals (no engine). Reads review/scratch/why0/marks.items.tsv, the three markers'
TSVs (review/scratch/why0/marks/marker<N>.tsv) and .work/why0/points_B.jsonl / points_Bext.jsonl.

    python tools/why0/marks_cross.py

Prints, per kind and overall: the verdicts (true, the point: 2 of 3) split by whether the main point's claim disagrees with the engine's
stored line (B's "disagrees"), and by the main point's weight band; and for prepares and saves, whether the moved piece itself stood
attacked (by SEE >= 1) before the move (the markers' most common note on prepares: "the piece was already hanging").
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.why0 import common as CM  # noqa: E402
from zugzwang.positional.context import see  # noqa: E402

OUT = ROOT / "review" / "scratch" / "why0"


def verdicts() -> dict:
    ms = []
    for n in (1, 2, 3):
        d = {}
        for row in csv.reader(open(OUT / "marks" / f"marker{n}.tsv"), delimiter="\t"):
            if row and row[0].startswith("W"):
                d[row[0]] = (row[1].strip().lower(), row[2].strip().lower())
        ms.append(d)
    out = {}
    for i in ms[0]:
        t = sum(m[i][0] == "yes" for m in ms) >= 2
        p = sum(m[i][1] == "yes" for m in ms) >= 2
        out[i] = (t, p)
    return out


def hanging_mover(fen: str, uci: str) -> bool:
    b = chess.Board(fen)
    m = chess.Move.from_uci(uci)
    b.push(chess.Move.null())
    return any(b.is_capture(c) and c.to_square == m.from_square and see(b, c) >= 1 for c in b.legal_moves)


def main() -> int:
    v = verdicts()
    pts = {}
    for name in ("points_B.jsonl", "points_Bext.jsonl"):
        for line in open(CM.WORK / name):
            e = json.loads(line)
            pts[(e["key"], e["ply"], e["form"])] = e
    rows = [r for r in csv.reader(open(OUT / "marks.items.tsv"), delimiter="\t") if r and r[0].startswith("W")]
    tab = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        i, kind, key, ply, form = r[0], r[1], r[3], int(r[4]), r[5]
        e = pts[(key, ply, form)]
        mid = f"{e['main'][0]}:{e['main'][1]}"
        dis = e["disagree"].get(mid)
        w = e["main_w"]
        band = "w < 0.10" if w < 0.10 else ("0.10 <= w < 0.25" if w < 0.25 else "w >= 0.25")
        t, p = v[i]
        keys = [(kind, "disagrees " + str(dis)), ("all", "disagrees " + str(dis)), (kind, band), ("all", band)]
        if kind in ("prepares", "saves", "prevents"):
            keys.append((kind, "the moved piece stood attacked (SEE >= 1) " + str(hanging_mover(e["fen"], e["uci"]))))
        for k in keys:
            tab[k][0] += 1
            tab[k][1] += t
            tab[k][2] += p
    print("per kind and split: n | true (2 of 3) | the point (2 of 3)")
    for (kind, split), (n, t, p) in sorted(tab.items()):
        print(f"  {kind:9s} {split:52s} n {n:3d} | true {t:3d} | point {p:3d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

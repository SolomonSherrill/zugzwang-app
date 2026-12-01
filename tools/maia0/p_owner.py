"""MAIA-0 E: the owner's puzzle attempts (MAIA.md "The owner's puzzle attempts"), descriptive only.

    .work/maia0/venv/bin/python tools/maia0/p_owner.py <copy.db> <lichess_db_puzzle.csv.zst> <out.md> [--device mps]

Reads a COPY of a backup (never the live database): every row of puzzle_attempts. Each puzzle is looked up by its Lichess
id in the downloaded puzzle file; Maia's probability of the solution's first move at his puzzle rating before the attempt
(SelfElo = OppoElo = that rating), each size. Clean = solved without a hint, without giving up, without a failed try.
Prints the counts, the clean rate, and each size's AUC of the probability against clean (with so few attempts, a
description, not a verdict).
"""
from __future__ import annotations

import argparse
import csv
import io
import sqlite3
import subprocess
import sys
from pathlib import Path

import chess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import auc  # noqa: E402
from tools.maia0.maia_infer import Maia, game_tokens  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("csv")
    ap.add_argument("out")
    ap.add_argument("--device", default="mps")
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    rows = con.execute("SELECT puzzle_id, solved, failed, used_hint, gave_up, rating_before FROM puzzle_attempts").fetchall()
    want = {r[0] for r in rows}
    found = {}
    proc = subprocess.Popen(["zstd", "-dc", a.csv], stdout=subprocess.PIPE)
    rd = csv.reader(io.TextIOWrapper(proc.stdout, encoding="utf-8"))
    head = next(rd)
    col = {c: i for i, c in enumerate(head)}
    for row in rd:
        if row[col["PuzzleId"]] in want:
            found[row[col["PuzzleId"]]] = (row[col["FEN"]], row[col["Moves"]].split(), int(row[col["Rating"]]))
    proc.wait()
    items = []
    for pid, solved, failed, hint, gave_up, rb in rows:
        if pid not in found or rb is None:
            continue
        fen, moves, prating = found[pid]
        items.append((pid, int(bool(solved) and not failed and not hint and not gave_up), float(rb), fen, moves, prating))
    L = [f"# MAIA-0 E: the owner's puzzle attempts (descriptive): {len(rows)} attempts in the copy, {len(items)} found "
         f"in the puzzle file; clean {sum(i[1] for i in items)} ({sum(i[1] for i in items) / max(len(items), 1):.0%})", "",
         "| predictor | AUC against a clean solve |", "|---|---|"]
    L.append(f"| the puzzle's rating (lower = easier) | {auc([-i[5] for i in items], [i[1] for i in items]):.3f} |")
    for size in ("5m", "23m", "79m"):
        m = Maia(size, a.device)
        batch = []
        for pid, clean, rb, fen, moves, _ in items:
            b0 = chess.Board(fen)
            m0 = chess.Move.from_uci(moves[0])
            toks = game_tokens(b0, [m0])
            b = b0.copy()
            b.push(m0)
            batch.append((m.tokens(toks), b, int(round(rb)), int(round(rb))))
        res = m.batch(batch)
        ps = [d.get(it[4][1], 0.0) for d, it in zip(res, items)]
        L.append(f"| Maia {size}: p(solution) at his rating before the attempt | {auc(ps, [i[1] for i in items]):.3f} |")
    Path(a.out).write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""ANALYSIS-1 B: coverage of "Your level" at the owner's band, per pruning candidate, read from the index itself.

For the user's games of one speed in a database copy (ZUGZWANG_DB, never the live one), every position before plies
1..24: is there at least one move in "Your level" (the given bands' slices, each pruned on its own, summed), and is the
move played one of them? Candidates T (games per position in a slice), M (games per move), P (ply cap).

    python tools/explorer/coverage.py INDEX DB SPEED BANDS(4,5,6) > out

The set drawn (platform game id + ply, one per line) goes to the path in $COVERAGE_SET when it is set (the house rule:
a measurement records the exact set it drew).
"""
import io
import sqlite3
import sys

import chess
import chess.pgn
import chess.polyglot
import numpy as np

sys.path.insert(0, __import__("os").path.dirname(__file__) + "/../..")
from zugzwang.core.explorer import poly_move  # noqa: E402

DT = np.dtype([("key", "<u8"), ("mv", "<u2"), ("dims", "u1"), ("mp", "u1"), ("n", "<u4"), ("w", "<u4"), ("d", "<u4")])
SPEED = {"bullet": 1, "blitz": 2, "rapid": 3, "classical": 4}
CANDS = [(T, M, 24) for T in (5, 10, 20, 50) for M in (1, 2, 3, 5)] + [(10, 3, 16), (10, 3, 20), (20, 3, 20)]


def main(index, db, speed, bands):
    bands = [int(b) for b in bands.split(",")]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    cols = {r[1] for r in con.execute("PRAGMA table_info(games)")}
    own = "AND COALESCE(not_owner, 0) = 0" if "not_owner" in cols else ""
    rows = con.execute("SELECT source, external_id, pgn FROM games WHERE speed = ? AND source IN ('chesscom', 'lichess') "
                       f"{own} ORDER BY id", (speed,)).fetchall()
    items = []          # (game key, ply, key, move)
    for src, ext, pgn in rows:
        g = chess.pgn.read_game(io.StringIO(pgn))
        b = g.board()
        for ply, m in enumerate(g.mainline_moves()):
            if ply >= 24:
                break
            items.append((f"{src}:{ext}", ply, chess.polyglot.zobrist_hash(b), poly_move(b, m)))
            b.push(m)
    set_path = __import__("os").environ.get("COVERAGE_SET")
    if set_path:
        with open(set_path, "w") as f:
            f.write("# coverage.py: the positions drawn, platform game id + ply (the position before that ply's move)\n")
            for g, ply, _k, _m in items:
                f.write(f"{g} {ply}\n")
    mm = np.memmap(index, dtype=DT, mode="r")
    keys = np.array(sorted({k for _, _, k, _ in items}), dtype=np.uint64)
    lo = np.searchsorted(mm["key"], keys, side="left")
    hi = np.searchsorted(mm["key"], keys, side="right")
    dims_ok = {(b << 3) | SPEED[speed] for b in bands}
    recs = {}
    for k, a, z in zip(keys.tolist(), lo.tolist(), hi.tolist()):
        c = np.array(mm[a:z])
        recs[k] = [r for r in c.tolist() if r[2] in dims_ok]
    print(f"games {len(rows)} ({speed}), positions {len(items)} (plies 0-23, keyed by platform game id + ply"
          f"{', the set in ' + __import__('os').path.basename(set_path) if set_path else ''}), "
          f"unique {len(keys)}, bands {bands}")
    print("T M P | positions with a row | the move played among the rows")
    for T, M, P in CANDS:
        shown = played = 0
        for _g, _p, k, mv in items:
            per_slice = {}
            for r in recs.get(k, ()):
                per_slice.setdefault(r[2], []).append(r)
            kept = set()
            for _d, rs in per_slice.items():
                if sum(r[4] for r in rs) < T:
                    continue
                kept |= {r[1] for r in rs if r[4] >= M and r[3] <= P}
            shown += bool(kept)
            played += mv in kept
        n = len(items)
        print(f"T{T} M{M} P{P} | {shown} ({100 * shown / n:.1f}%) | {played} ({100 * played / n:.1f}%)")
    # unpruned (every record of the bands)
    shown = sum(bool(recs.get(k)) for _g, _p, k, _m in items)
    played = sum(any(r[1] == mv for r in recs.get(k, ())) for _g, _p, k, mv in items)
    print(f"unpruned | {shown} ({100 * shown / len(items):.1f}%) | {played} ({100 * played / len(items):.1f}%)")


if __name__ == "__main__":
    main(*sys.argv[1:5])

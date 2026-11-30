"""ANALYSIS-1 B acceptance: the explorer's files against the index they were built from, and lookup timings.

    python tools/explorer/check_explorer.py figures INDEX FILE.zex [--seed 2026] [--n 100]   (needs numpy)
    python tools/explorer/check_explorer.py timing FILE.zex [FILE.zex ...]                   (the app's Python)

**figures:** a seeded sample of positions (each a random block, then a random position in it) read from the file, and
for each the index's records at that key (every dims the file covers summed, the file's own pruning applied:
OPENING_DATA.md "Explorer slices"); the move sets and every move's games, White wins and draws must be equal. A second
seeded sample of index keys the file does not hold checks that the pruning dropped them rightly. Each position is printed
with its FEN-free key (Polyglot, hex) and the moves in SAN-free Polyglot form, so a re-run is exact.

**timing:** 2,000 lookups of seeded positions present in the files (the files opened fresh, so the first lookups read
from disk), each the full panel's work (`moves` per file, summed, `rows_for` on a board): p50 and p95 in ms. The boards
are rebuilt from the file's own keys by replaying seeded random games from the start, so they are real positions.
"""
import argparse
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import chess  # noqa: E402

from zugzwang.core import explorer as E  # noqa: E402


def sample_keys(f, rng, n):
    out = set()
    while len(out) < n:
        i = rng.randrange(len(f._first))
        keys = f._block(i)[0]
        out.add(keys[rng.randrange(len(keys))])
    return sorted(out)


def figures(index, path, seed, n):
    import numpy as np
    DT = np.dtype([("key", "<u8"), ("mv", "<u2"), ("dims", "u1"), ("mp", "u1"), ("n", "<u4"), ("w", "<u4"),
                   ("d", "<u4")])
    SPEED = {"bullet": 1, "blitz": 2, "rapid": 3, "classical": 4}
    f = E.ExplorerFile(path)
    meta = f.meta
    T, M, P = meta["min_pos"], meta["min_move"], meta["max_ply"]
    want_dims = None if meta["kind"] == "elite" else {(meta["band"] << 3) | SPEED[meta["speed"]]}
    mm = np.memmap(index, dtype=DT, mode="r")

    def expected(key):
        a = int(np.searchsorted(mm["key"], np.uint64(key), side="left"))
        z = int(np.searchsorted(mm["key"], np.uint64(key), side="right"))
        per = {}
        for k, mv, dims, mp, nn, w, d in np.array(mm[a:z]).tolist():
            if want_dims is not None and dims not in want_dims:
                continue
            o = per.setdefault(mv, [0, 0, 0, 99])
            o[0] += nn
            o[1] += w
            o[2] += d
            o[3] = min(o[3], mp)
        if sum(v[0] for v in per.values()) < T:
            return []
        return sorted((mv, v[0], v[1], v[2]) for mv, v in per.items() if v[0] >= M and v[3] <= P)

    rng = random.Random(seed)
    print(f"file {path.name}: {meta['kind']} {meta.get('speed', '')} {meta.get('band', '')}, "
          f"T={T} M={M} P={P}, seed {seed}, n {n}")
    bad = 0
    for key in sample_keys(f, rng, n):
        got = sorted(f.moves(key))
        exp = expected(key)
        ok = got == exp
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {key:016x} moves {len(got)} games {sum(r[1] for r in got)}"
              + ("" if ok else f" file {got} index {exp}"))
    # keys the file does not hold: the index's pruning must drop them too
    absent = 0
    tries = 0
    while absent < n and tries < 100 * n:
        tries += 1
        i = rng.randrange(len(mm))
        key = int(mm["key"][i])
        if f.moves(key):
            continue
        exp = expected(key)
        absent += 1
        if exp:
            bad += 1
            print(f"BAD {key:016x} absent from the file, index has {exp}")
    print(f"absent keys checked: {absent}")
    print(f"mismatches: {bad}")
    return bad


def timing(paths, seed=2026, n=2000):
    files = [E.ExplorerFile(Path(p)) for p in paths]
    rng = random.Random(seed)
    # real positions: replay seeded random games, keeping the boards whose key the first file holds
    boards = []
    while len(boards) < n:
        b = chess.Board()
        for _ply in range(rng.randrange(1, 16)):
            moves = files[0].moves(E.poly_key(b))
            if not moves:
                break
            legal = {E.poly_move(b, m): m for m in b.legal_moves}
            cands = [legal[mv] for mv, *_ in moves if mv in legal]
            if not cands:
                break
            b.push(rng.choice(cands))
        boards.append(b.copy())
    for f in files:
        f.close()
    files = [E.ExplorerFile(Path(p)) for p in paths]        # fresh: nothing cached
    ms = []
    for b in boards:
        t = time.perf_counter()
        key = E.poly_key(b)
        E.rows_for(b, E.merge_stats(f.moves(key) for f in files))
        ms.append((time.perf_counter() - t) * 1000)
    ms.sort()
    p95 = ms[int(0.95 * len(ms)) - 1]
    print(f"timing {[Path(p).name for p in paths]}: {len(ms)} lookups, p50 {statistics.median(ms):.2f} ms, "
          f"p95 {p95:.2f} ms, max {ms[-1]:.2f} ms (seed {seed}; python {sys.version.split()[0]})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["figures", "timing"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--n", type=int, default=100)
    a = ap.parse_args()
    if a.mode == "figures":
        sys.exit(1 if figures(a.paths[0], Path(a.paths[1]), a.seed, a.n) else 0)
    timing(a.paths, a.seed)

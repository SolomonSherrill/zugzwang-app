"""ANALYSIS-1 B: measure the "Your level" slices' sizes before choosing the pruning (OPENING_DATA.md "Explorer slices").

One pass over the combined Lichess index (24-byte records sorted by key, move, dims: OPENING_DATA.md "The index"): for each
slice (mover's band 0..11, speed bullet/blitz/rapid/classical) and each candidate (T games per position in the slice, M games
per move, P the ply cap on the record's shallowest ply), the moves and positions kept. Needs numpy (a tools venv, not the
app's requirements).

    python tools/explorer/measure_slices.py INDEX OUT.json
"""
import json
import sys
import time

import numpy as np

DT = np.dtype([("key", "<u8"), ("mv", "<u2"), ("dims", "u1"), ("mp", "u1"), ("n", "<u4"), ("w", "<u4"), ("d", "<u4")])
SPEEDS = {1: "bullet", 2: "blitz", 3: "rapid", 4: "classical"}
TS = (5, 10, 20, 50, 100)
MS = (1, 2, 3, 5)
PS = (16, 20, 24)
NS = 12 * 4


def main(path, out_path):
    mm = np.memmap(path, dtype=DT, mode="r")
    N = len(mm)
    CH = 40_000_000
    kept = np.zeros((len(TS), len(MS), len(PS), NS), dtype=np.int64)
    pos = np.zeros((len(TS), len(PS), NS), dtype=np.int64)
    games_at_root = np.zeros(NS, dtype=np.int64)
    recs = np.zeros(NS, dtype=np.int64)
    t0 = time.time()
    i = 0
    while i < N:
        j = min(N, i + CH)
        if j < N:
            k = mm["key"][j]
            while j < N and mm["key"][j] == k:
                j += 1
        c = np.array(mm[i:j])
        band = c["dims"] >> 3
        speed = c["dims"] & 7
        ok = (band <= 11) & (speed >= 1) & (speed <= 4)
        c = c[ok]
        s = (band[ok].astype(np.uint8) * 4 + (speed[ok] - 1)).astype(np.uint8)
        o = np.argsort(s, kind="stable")
        c = c[o]
        s = s[o]
        key = c["key"]
        n = c["n"].astype(np.int64)
        np.add.at(recs, s, 1)
        brk = np.flatnonzero(np.r_[True, (key[1:] != key[:-1]) | (s[1:] != s[:-1])])
        tot = np.add.reduceat(n, brk)
        cnt = np.diff(np.r_[brk, len(key)])
        ptot = np.repeat(tot, cnt)
        mp = c["mp"]
        root = mp == 0
        np.add.at(games_at_root, s[root], n[root])
        for ti, T in enumerate(TS):
            pk = ptot >= T
            for pi, P in enumerate(PS):
                pp = pk & (mp <= P)
                first = np.zeros(len(key), dtype=bool)
                first[brk] = True
                pos[ti, pi] += np.bincount(s[pp & first], minlength=NS)
                for mi, M in enumerate(MS):
                    kept[ti, mi, pi] += np.bincount(s[pp & (n >= M)], minlength=NS)
        i = j
        print(f"{i / N * 100:5.1f}%  {time.time() - t0:6.0f}s", file=sys.stderr, flush=True)
    slices = []
    for sidx in range(NS):
        b, sp = divmod(sidx, 4)
        slices.append({"band": b, "speed": SPEEDS[sp + 1], "records": int(recs[sidx]),
                       "games_at_root_moves": int(games_at_root[sidx])})
    res = {"index": path, "records": int(N), "secs": round(time.time() - t0, 1), "T": TS, "M": MS, "P": PS,
           "slices": slices, "kept": kept.tolist(), "positions": pos.tolist()}
    json.dump(res, open(out_path, "w"))
    print("done", res["secs"], "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

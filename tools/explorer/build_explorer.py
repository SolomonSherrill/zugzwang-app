"""ANALYSIS-1 B: build the explorer's files (OPENING_DATA.md "Explorer slices") and their manifest.

    python tools/explorer/build_explorer.py elite INDEX OUT_DIR --min-pos T --min-move M --max-ply P
    python tools/explorer/build_explorer.py level INDEX OUT_DIR --min-pos T --min-move M --max-ply P
    python tools/explorer/build_explorer.py manifest OUT_DIR    # writes OUT_DIR/manifest.json from the files there

INDEX is an opening index (24-byte records sorted by key, move, dims: OPENING_DATA.md "The index"). **elite** sums every
band and speed into one file. **level** writes one file per (mover's band 0..11, speed bullet/blitz/rapid/classical).
Pruning, per output file: a position is kept when its games in that file's records number at least T (counted before
moves are pruned); a move is kept when it has at least M games and the record's shallowest ply is at most P. Files are
ZEX1 (`zugzwang/core/explorer.py`). Needs numpy (a tools venv, not the app's requirements).
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from zugzwang.core.explorer import MAGIC, VERSION, _HEADER, _INDEX, encode_block  # noqa: E402

DT = np.dtype([("key", "<u8"), ("mv", "<u2"), ("dims", "u1"), ("mp", "u1"), ("n", "<u4"), ("w", "<u4"), ("d", "<u4")])
SPEEDS = {1: "bullet", 2: "blitz", 3: "rapid", 4: "classical"}
BLOCK = 2048
RELEASE_BASE = "https://github.com/SolomonSherrill/zugzwang-app/releases/download/explorer-v1/"


class Sink:
    """One output file: compressed blocks appended to a part file, the index kept in memory."""

    def __init__(self, path: Path):
        self.path = path
        self.tmp = path.with_name(path.name + ".blocks")
        self.f = open(self.tmp, "wb")
        self.index = []           # (first key, length)
        self.records = 0
        self.positions = 0
        self.games_root = 0

    def add(self, key, mv, n, w, d):
        """Sorted (key, move) columns of whole positions."""
        if len(key) == 0:
            return
        brk = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        self.positions += len(brk)
        starts = list(range(0, len(key), BLOCK))
        cut = [0]
        for s in starts[1:]:
            j = int(brk[np.searchsorted(brk, s)]) if s <= brk[-1] else len(key)
            if j > cut[-1] and j < len(key):
                cut.append(j)
        cut.append(len(key))
        for a, b in zip(cut, cut[1:]):
            if b <= a:
                continue
            k = key[a:b]
            kb = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
            counts = np.diff(np.r_[kb, len(k)]).astype("<u2")
            data = encode_block(k[kb].astype("<u8").tobytes(), counts.tobytes(), mv[a:b].astype("<u2").tobytes(),
                                n[a:b].astype("<u4").tobytes(), w[a:b].astype("<u4").tobytes(),
                                d[a:b].astype("<u4").tobytes())
            self.f.write(data)
            self.index.append((int(k[0]), len(data)))
        self.records += len(key)

    def finish(self, meta: dict):
        self.f.close()
        meta = dict(meta, records=self.records, positions=self.positions)
        meta_b = json.dumps(meta, sort_keys=True).encode()
        off = _HEADER.size + len(meta_b) + _INDEX.size * len(self.index)
        with open(self.path, "wb") as out:
            out.write(_HEADER.pack(MAGIC, VERSION, 0, len(self.index), self.records, len(meta_b)))
            out.write(meta_b)
            for first, ln in self.index:
                out.write(_INDEX.pack(first, off, ln))
                off += ln
            with open(self.tmp, "rb") as src:
                while True:
                    buf = src.read(1 << 24)
                    if not buf:
                        break
                    out.write(buf)
        os.unlink(self.tmp)
        return meta


def chunks(mm, ch=40_000_000):
    N = len(mm)
    i = 0
    while i < N:
        j = min(N, i + ch)
        if j < N:
            k = mm["key"][j]
            while j < N and mm["key"][j] == k:
                j += 1
        yield i, j, np.array(mm[i:j])
        i = j


def prune(key, mv, n, w, d, mp, T, M, P):
    """Positions with >= T games (before move pruning), moves with >= M games and shallowest ply <= P."""
    brk = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    tot = np.add.reduceat(n.astype(np.int64), brk)
    ptot = np.repeat(tot, np.diff(np.r_[brk, len(key)]))
    m = (ptot >= T) & (n >= M) & (mp <= P)
    return key[m], mv[m], n[m], w[m], d[m]


def build_elite(index, out_dir, T, M, P, src_note):
    mm = np.memmap(index, dtype=DT, mode="r")
    path = Path(out_dir) / "zugzwang-explorer-elite.zex"
    sink = Sink(path)
    t0 = time.time()
    for i, j, c in chunks(mm):
        k, mv = c["key"], c["mv"]
        g = np.flatnonzero(np.r_[True, (k[1:] != k[:-1]) | (mv[1:] != mv[:-1])])
        n = np.add.reduceat(c["n"].astype(np.uint64), g)
        w = np.add.reduceat(c["w"].astype(np.uint64), g)
        d = np.add.reduceat(c["d"].astype(np.uint64), g)
        mp = np.minimum.reduceat(c["mp"], g)
        sink.add(*prune(k[g], mv[g], n, w, d, mp, T, M, P))
        print(f"elite {j / len(mm) * 100:5.1f}% {time.time() - t0:6.0f}s", file=sys.stderr, flush=True)
    meta = sink.finish({"kind": "elite", "source": src_note, "min_pos": T, "min_move": M, "max_ply": P,
                        "built": datetime.date.today().isoformat()})
    print(json.dumps({"file": path.name, "bytes": path.stat().st_size, **meta}))


def build_level(index, out_dir, T, M, P, src_note):
    mm = np.memmap(index, dtype=DT, mode="r")
    sinks = {}
    for b in range(12):
        for sp, name in SPEEDS.items():
            sinks[(b, sp)] = Sink(Path(out_dir) / f"zugzwang-explorer-{name}-{b}.zex")
    t0 = time.time()
    for i, j, c in chunks(mm):
        band = c["dims"] >> 3
        speed = c["dims"] & 7
        ok = (band <= 11) & (speed >= 1) & (speed <= 4)
        c, band, speed = c[ok], band[ok], speed[ok]
        s = (band.astype(np.uint8) * 4 + (speed - 1)).astype(np.uint8)
        o = np.argsort(s, kind="stable")
        c, s = c[o], s[o]
        edges = np.searchsorted(s, np.arange(49))
        for sid in range(48):
            a, bb = edges[sid], edges[sid + 1]
            if bb <= a:
                continue
            x = c[a:bb]
            sinks[(sid // 4, sid % 4 + 1)].add(*prune(x["key"], x["mv"], x["n"], x["w"], x["d"], x["mp"], T, M, P))
        print(f"level {j / len(mm) * 100:5.1f}% {time.time() - t0:6.0f}s", file=sys.stderr, flush=True)
    for (b, sp), sink in sinks.items():
        meta = sink.finish({"kind": "level", "band": b, "speed": SPEEDS[sp], "source": src_note, "min_pos": T,
                            "min_move": M, "max_ply": P, "built": datetime.date.today().isoformat()})
        print(json.dumps({"file": sink.path.name, "bytes": sink.path.stat().st_size, **meta}))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(out_dir):
    from zugzwang.core.explorer import ExplorerFile
    files = []
    for p in sorted(Path(out_dir).glob("*.zex")):
        f = ExplorerFile(p)
        m = f.meta
        f.close()
        e = {"file": p.name, "bytes": p.stat().st_size, "sha256": sha256(p), "kind": m["kind"],
             "records": m["records"], "positions": m["positions"], "min_pos": m["min_pos"], "min_move": m["min_move"],
             "max_ply": m["max_ply"]}
        if m["kind"] == "elite":
            e["id"] = "elite"
        else:
            e.update(id=f"level-{m['speed']}-{m['band']}", band=m["band"], speed=m["speed"])
        files.append(e)
    man = {"release": "explorer-v1", "release_base": RELEASE_BASE, "format": "ZEX1",
           "built": datetime.date.today().isoformat(),
           "sources": {
               "elite": "Lichess Elite Database by nikonoel (database.nikonoel.fr), 2013-09 to 2025-11, public domain",
               "level": "Lichess open database (database.lichess.org), standard rated games of 2026-08 and 2026-09, CC0"},
           "files": sorted(files, key=lambda e: (e["kind"] != "elite", e.get("speed") or "", e.get("band") or 0))}
    (Path(out_dir) / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    print(len(files), "files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["elite", "level", "manifest"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--min-pos", type=int, default=50)
    ap.add_argument("--min-move", type=int, default=3)
    ap.add_argument("--max-ply", type=int, default=24)
    a = ap.parse_args()
    if a.mode == "manifest":
        write_manifest(a.paths[0])
    else:
        index, out = a.paths
        Path(out).mkdir(parents=True, exist_ok=True)
        note = os.path.basename(index)
        (build_elite if a.mode == "elite" else build_level)(index, out, a.min_pos, a.min_move, a.max_ply, note)

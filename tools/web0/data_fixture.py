"""WEB-0 C6 (WEB.md W7, W13): the files the data-on-demand measurement serves, built into <out dir>.

    python tools/web0/data_fixture.py <out dir> <book.bin> <positions.json>

- <book.bin> (a copy of the book in use) copied, with its ZBI1 block index beside it (`<book>.zbi`);
- `zugzwang-explorer-elite.zex`: a ZEX1 file shaped as the shipped elite file (the manifest's record and position counts,
  the writer's default blocks), holding the positions of <positions.json> (a list of FENs) and random keys to fill the
  count. Synthetic on purpose: the shipped file is not fetched (the run's network list), and a lookup's cost is its
  structure's (the header and index once, one block per lookup), not its numbers'.
- `manifest.json`: the measurement's record (sizes, counts, sha256).
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core import explorer as E  # noqa: E402
from zugzwang.web import remote  # noqa: E402


def main() -> None:
    out, book, positions = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(book, out / "book.bin")
    (out / "book.bin.zbi").write_bytes(remote.build_book_index(out / "book.bin"))
    elite = E.spec(E.ELITE_ID)
    man = E.manifest_info()
    shipped = next(f for f in man["files"] if f["id"] == elite.id)
    n_pos, n_rec = shipped["positions"], shipped["records"]
    rng = random.Random(20261211)
    keys = {E.poly_key(chess.Board(f)) for f in json.loads(positions.read_text())}
    while len(keys) < n_pos:
        keys.add(rng.getrandbits(64))
    keys = sorted(keys)
    per = [1] * n_pos
    for i in rng.choices(range(n_pos), k=n_rec - n_pos):
        per[i] += 1
    recs = []
    for k, c in zip(keys, per):
        for m in sorted(rng.sample(range(1, 4096), c)):
            n = rng.randint(3, 5000)
            w = rng.randint(0, n)
            recs.append((k, m, n, w, rng.randint(0, n - w)))
    E.write_records(out / elite.file, recs, {"kind": "elite", "synthetic": True})
    files = {}
    for p in sorted(out.iterdir()):
        if p.name != "manifest.json":
            files[p.name] = {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    rec = {"files": files, "explorer": {"positions": n_pos, "records": len(recs), "shipped_bytes": shipped["bytes"],
                                        "positions_from_sample": len({E.poly_key(chess.Board(f)) for f in
                                                                      json.loads(positions.read_text())})}}
    (out / "manifest.json").write_text(json.dumps(rec, indent=1))
    print(json.dumps(rec))


if __name__ == "__main__":
    main()

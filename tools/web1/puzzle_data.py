"""WEB-1 C (WEB.md Y7): the website's puzzles, from Lichess's puzzle database (CC0), split by rating band into small files the
site fetches on demand.

    python tools/web1/puzzle_data.py <out folder> [--download-dir DIR]

Lichess's file (config.PUZZLE_LICHESS_URL, the one the app downloads) is read with the app's filters (`puzzle_core`: popularity
at least 0, at least 50 plays). Per 100-point rating band, the PER_BAND most popular puzzles (ties by id) are kept, sorted by id,
and written as <out>/puzzles/<band>/<k>.csv, PART puzzles each, in the CSV's own column order without its header; beside them
<band>/index.json: every kept puzzle's rating, and per theme the positions of its puzzles in the band. <out>/puzzles/manifest.json
names the source file (its Last-Modified and sha256), the bands, and each file's sha256, which the site checks before it stores a
puzzle (`sidecar/web_entry.py`). The site's copy of the set is these files, never the whole database. `tools/web0/build_web.py`
calls `build` into desktop/web/public/data/."""
from __future__ import annotations

import csv
import hashlib
import heapq
import io
import json
import sys
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import zugzwang.config as C  # noqa: E402
from zugzwang.core import puzzle_core  # noqa: E402

#: puzzles kept per 100-point band (the most popular), and per file
PER_BAND = 10_000
PART = 1_000
BAND = 100
COLUMNS = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity", "NbPlays", "Themes", "GameUrl", "OpeningTags"]
FILE = "lichess_db_puzzle.csv.zst"


def fetch(download_dir: Path) -> tuple[Path, str]:
    """Lichess's file in *download_dir* (downloaded when absent), and its Last-Modified as an ISO date."""
    download_dir.mkdir(parents=True, exist_ok=True)
    local = download_dir / FILE
    req = urllib.request.Request(C.PUZZLE_LICHESS_URL, method="HEAD", headers={"User-Agent": C.SYNC_USER_AGENT})
    with urllib.request.urlopen(req) as r:                                   # noqa: S310 (Lichess's https URL)
        size = int(r.headers.get("Content-Length") or 0)
        modified = parsedate_to_datetime(r.headers.get("Last-Modified")).date().isoformat()
    if not local.exists() or (size and local.stat().st_size != size):
        req = urllib.request.Request(C.PUZZLE_LICHESS_URL, headers={"User-Agent": C.SYNC_USER_AGENT})
        with urllib.request.urlopen(req) as r, open(local, "wb") as f:      # noqa: S310
            while chunk := r.read(1 << 20):
                f.write(chunk)
    return local, modified


def select(path: Path) -> tuple[dict[int, list[list[str]]], int]:
    """Per band, the PER_BAND most popular puzzles the app would import, sorted by id; and the rows read."""
    heaps: dict[int, list] = {}
    rows = 0
    with open(path, "rb") as raw:
        text = io.TextIOWrapper(puzzle_core.zstd_reader(io.BufferedReader(raw, 1 << 20)), encoding="utf-8", newline="")
        reader = csv.reader(text)
        header = [h.strip().lstrip("\ufeff") for h in next(reader)]
        ix = [header.index(c) for c in COLUMNS]
        for row in reader:
            rows += 1
            row = row + [""] * (len(header) - len(row))
            rec = [row[i] for i in ix]
            pop, nb, rating = puzzle_core._int(rec[5]), puzzle_core._int(rec[6]), puzzle_core._int(rec[3])
            if pop is None or nb is None or pop < 0 or nb < 50 or rating is None or not rec[0] or not rec[1] \
                    or not rec[2].strip() or puzzle_core._int(rec[4]) is None:
                continue
            band = rating // BAND * BAND
            h = heaps.setdefault(band, [])
            # the most popular kept; among equals, the smaller id (the key's inverse: heapq pops the least)
            key = (pop, [-ord(c) for c in rec[0]])
            if len(h) < PER_BAND:
                heapq.heappush(h, (key, rec))
            elif key > h[0][0]:
                heapq.heapreplace(h, (key, rec))
    return {b: sorted((r for _, r in h), key=lambda r: r[0]) for b, h in sorted(heaps.items())}, rows


def _csv(recs: list[list[str]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerows(recs)
    return buf.getvalue().encode("utf-8")


def build(out: Path, download_dir: Path, *, source: tuple[Path, str] | None = None) -> dict:
    """*source* (a file and its date) instead of Lichess's, for the tests."""
    src, modified = source or fetch(download_dir)
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    bands, rows = select(src)
    root = out / "puzzles"
    man: dict = {"source": FILE, "url": C.PUZZLE_LICHESS_URL, "sourceDate": modified, "sourceSha256": sha,
                 "licence": "CC0 (Lichess's puzzle database)", "rowsRead": rows, "perBand": PER_BAND, "part": PART,
                 "band": BAND, "columns": COLUMNS, "count": 0, "bands": {}}
    for band, recs in bands.items():
        folder = root / str(band)
        folder.mkdir(parents=True, exist_ok=True)
        parts = []
        for k in range(0, len(recs), PART):
            data = _csv(recs[k:k + PART])
            (folder / f"{k // PART}.csv").write_bytes(data)
            parts.append(hashlib.sha256(data).hexdigest())
        themes: dict[str, list[int]] = {}
        for n, r in enumerate(recs):
            for t in r[7].split():
                themes.setdefault(t, []).append(n)
        index = json.dumps({"ratings": [int(r[3]) for r in recs], "themes": themes}, separators=(",", ":")).encode()
        (folder / "index.json").write_bytes(index)
        man["bands"][str(band)] = {"count": len(recs), "parts": parts, "index": hashlib.sha256(index).hexdigest()}
        man["count"] += len(recs)
    (root / "manifest.json").write_text(json.dumps(man, indent=1))
    return {k: man[k] for k in ("sourceDate", "sourceSha256", "rowsRead", "count")} | {"bands": len(man["bands"])}


if __name__ == "__main__":
    a = sys.argv[1:]
    dl = Path(a[a.index("--download-dir") + 1]) if "--download-dir" in a else ROOT / ".work" / "web1-dl"
    print(json.dumps(build(Path(a[0]), dl)))

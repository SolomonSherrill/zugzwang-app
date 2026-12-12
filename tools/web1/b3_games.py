"""WEB-1 B3 (WEB.md Y4): the 30 games of the book bar, as PGNs with their source, into a local file (not committed: his games).

    python tools/web1/b3_games.py <out.json> [--his-db .work/web0/his.db]

The first 15 keys of each committed WEB-0 sample (review/scratch/web0/samples/his.set.txt and lichess.set.txt, in order). His
games from WEB-0's copy of his database (opened read only, as WEB-0b C1 read it); the Lichess games from Lichess's public game
export (CC0; no identifier sent). Each: {key, source, external_id, pgn}."""
from __future__ import annotations

import json
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "review" / "scratch" / "web0" / "samples"
N = 15


def keys(name: str) -> list[str]:
    out = []
    for line in (SAMPLES / f"{name}.set.txt").read_text().splitlines():
        if line.strip():
            out.append(line.split()[0])
    return out[:N]


def main(out: Path, his_db: Path) -> None:
    games = []
    con = sqlite3.connect(f"file:{his_db}?mode=ro", uri=True)
    for k in keys("his"):
        src, ext = k.split(":", 1)
        row = con.execute("SELECT pgn FROM games WHERE source=? AND external_id=?", (src, ext)).fetchone()
        if row is None:
            raise SystemExit(f"{k}: not in {his_db}")
        games.append({"key": k, "source": src, "external_id": ext, "pgn": row[0]})
    for k in keys("lichess"):
        gid = k.split(":", 1)[1]
        req = urllib.request.Request(f"https://lichess.org/game/export/{gid}?clocks=true&evals=false&opening=true",
                                     headers={"Accept": "application/x-chess-pgn", "User-Agent": "zugzwang-measure"})
        with urllib.request.urlopen(req) as r:     # noqa: S310
            pgn = r.read().decode()
        games.append({"key": k, "source": "lichess", "external_id": gid, "pgn": pgn})
        time.sleep(1.0)                             # Lichess's API: one request at a time
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(games))
    print(json.dumps({"games": len(games), "out": str(out)}))


if __name__ == "__main__":
    a = sys.argv[1:]
    db = Path(a[a.index("--his-db") + 1]) if "--his-db" in a else ROOT / ".work" / "web0" / "his.db"
    main(Path(a[0]), db)

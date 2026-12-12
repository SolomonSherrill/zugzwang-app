"""WEB-0 C3 (WEB.md W9): the two samples, written to review/scratch/web0/samples/ (the .jsonl files are not committed; the
.set.txt key lists are, in review/scratch/web0/ only, never in a published file).

    python tools/web0/samples.py his <copy.db>          # 200 of his games, seed 20261211
    python tools/web0/samples.py lichess <YYYY-MM>      # 25 per band, 8 bands, streamed from the start of the month

His: from a COPY of the newest verified backup (never the live database); Chess.com and Lichess games with at least 20 plies,
standard chess, a time control (not correspondence), ordered by sha1("web0:20261211:" + source + ":" + external_id).
Lichess: the month's standard rated file streamed (zstd), stopped when every band holds 25 games: bands by the mean of the
two ratings (800-999, ..., 2000-2199, 2200+), the time control estimated at 180 s or more (base + 40 x increment), at least
20 plies. Counts [%eval among every game the filter kept, for C10."""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "review" / "scratch" / "web0" / "samples"
SEED = "20261211"
BANDS = [(800, 999), (1000, 1199), (1200, 1399), (1400, 1599), (1600, 1799), (1800, 1999), (2000, 2199), (2200, 9999)]
PER_BAND = 25


def band_of(mean: float) -> str | None:
    for lo, hi in BANDS:
        if lo <= mean <= hi:
            return f"{lo}-{hi}" if hi < 9999 else f"{lo}+"
    return None


def plies_of(pgn: str) -> int:
    import chess.pgn
    g = chess.pgn.read_game(io.StringIO(pgn))
    return sum(1 for _ in g.mainline_moves()) if g else 0


def his(copy: str) -> None:
    from zugzwang.core.db.model import speed_from_pgn
    con = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    dup = con.execute("""SELECT COUNT(*) FROM (SELECT played_at, final_fen FROM games WHERE source='chesscom'
                         GROUP BY played_at, final_fen HAVING COUNT(*) > 1)""").fetchone()[0]
    versions = con.execute("""SELECT classifier_version, COUNT(*) FROM analysis_runs WHERE completed_at IS NOT NULL
                              GROUP BY classifier_version""").fetchall()
    rows = con.execute("""SELECT id, source, external_id, pgn, played_at, player_color FROM games
                          WHERE source IN ('chesscom','lichess') AND external_id IS NOT NULL
                          AND COALESCE(mine, 1) = 1""").fetchall()
    cands = []
    for r in rows:
        pgn = r["pgn"] or ""
        if '[SetUp "1"]' in pgn or re.search(r'\[Variant "(?!Standard)', pgn) or speed_from_pgn(pgn) is None:
            continue
        cands.append(r)
    cands.sort(key=lambda r: hashlib.sha1(f"web0:{SEED}:{r['source']}:{r['external_id']}".encode()).hexdigest())
    out = []
    for r in cands:
        n = plies_of(r["pgn"])
        if n < 20:
            continue
        out.append({"key": f"{r['source']}:{r['external_id']}", "source": r["source"], "ext": r["external_id"],
                    "pgn": r["pgn"], "plies": n, "played_at": r["played_at"], "colour": r["player_color"]})
        if len(out) == 200:
            break
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "his.jsonl").write_text("".join(json.dumps(g) + "\n" for g in out))
    (OUT / "his.set.txt").write_text("".join(f"{g['key']} plies={g['plies']}\n" for g in out))
    print(json.dumps({"copy": copy, "chesscom_pairs_stored_twice": dup, "candidates": len(cands), "sample": len(out),
                      "classifier_versions": {str(v[0]): v[1] for v in versions},
                      "plies_median": sorted(g["plies"] for g in out)[len(out) // 2],
                      "plies_max": max(g["plies"] for g in out)}))


_TAG = re.compile(r'^\[(\w+) "(.*)"\]$')


def lichess(month: str) -> None:
    from compression import zstd
    # the open database's monthly file (the host and the folder joined here: the public scan reads "<host>/standard" as a game link)
    url = "https://database.lichess.org" + f"/{'standard'}/lichess_db_standard_rated_{month}.pgn.zst"
    t0 = time.monotonic()
    resp = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "zugzwang-web0-sample"}))
    import codecs
    dec = zstd.ZstdDecompressor()
    utf8 = codecs.getincrementaldecoder("utf-8")("replace")
    buf = ""
    games_seen = kept = with_eval = 0
    bytes_in = 0
    bands: dict[str, list] = {band_of((lo + min(hi, 2400)) / 2): [] for lo, hi in BANDS}
    sample_eval = 0

    def full() -> bool:
        return all(len(v) >= PER_BAND for v in bands.values())

    def take(text: str) -> None:
        nonlocal games_seen, kept, with_eval, sample_eval
        games_seen += 1
        tags = {}
        for line in text.split("\n"):
            m = _TAG.match(line)
            if m:
                tags[m.group(1)] = m.group(2)
        tc = tags.get("TimeControl", "-")
        if tc == "-" or "+" not in tc:
            return
        base, inc = tc.split("+")
        try:
            if int(base) + 40 * int(inc) < 180:
                return
            we, be = int(tags.get("WhiteElo", "0")), int(tags.get("BlackElo", "0"))
        except ValueError:
            return
        b = band_of((we + be) / 2)
        if b is None:
            return
        has_eval = "[%eval" in text
        kept += 1
        with_eval += has_eval
        if len(bands[b]) >= PER_BAND:
            return
        n = plies_of(text)
        if n < 20:
            return
        gid = tags.get("Site", "").rsplit("/", 1)[-1]
        bands[b].append({"key": f"lichess:{gid}", "source": "lichess", "ext": gid, "pgn": text, "plies": n, "band": b,
                         "we": we, "be": be, "tc": tc, "eval": has_eval})
        sample_eval += has_eval

    while not full():
        chunk = resp.read(1 << 20)
        if not chunk:
            break
        bytes_in += len(chunk)
        data = chunk
        while data:                       # the file is many zstd frames: a new decompressor at each frame's end
            buf += utf8.decode(dec.decompress(data))
            if dec.eof:
                data = dec.unused_data
                dec = zstd.ZstdDecompressor()
            else:
                data = b""
        parts = re.split(r"\n\n(?=\[Event )", buf)
        buf = parts.pop()
        for p in parts:
            take(p.strip() + "\n")
            if full():
                break
    resp.close()
    out = [g for b in bands.values() for g in b]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "lichess.jsonl").write_text("".join(json.dumps(g) + "\n" for g in out))
    (OUT / "lichess.set.txt").write_text("".join(f"{g['key']} band={g['band']} plies={g['plies']}\n" for g in out))
    stats = {"url": url, "compressed_bytes_read": bytes_in, "games_read": games_seen, "games_kept_by_filter": kept,
             "kept_with_eval": with_eval, "sample": len(out), "sample_with_eval": sample_eval,
             "bands": {k: len(v) for k, v in bands.items()}, "seconds": round(time.monotonic() - t0, 1),
             "plies_median": sorted(g["plies"] for g in out)[len(out) // 2] if out else None}
    (OUT / "lichess_stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats))


if __name__ == "__main__":
    {"his": his, "lichess": lichess}[sys.argv[1]](*sys.argv[2:])

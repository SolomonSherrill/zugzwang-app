"""ANALYSIS-1 B: "Your games" (the index's first build and its cached read) and where "Your level" places the user, on a
database copy (ZUGZWANG_DB: a copy of the newest backup, never the live database). The app's Python.

    ZUGZWANG_DB=<copy> python tools/explorer/measure_games.py <scratch dir> [set file]

The set file (the house rule: a measurement records the exact set it drew) lists, by platform game id: every game the
index walked, the games that reached the position looked up, and the game each latest rating was read from.
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import chess  # noqa: E402

from zugzwang.core import explorer as E  # noqa: E402

db = Path(os.environ["ZUGZWANG_DB"])
scratch = Path(sys.argv[1])
cache = scratch / "explorer_games.bin"
cache.unlink(missing_ok=True)
print(f"database: a copy of the newest backup ({db.name}); games counted (the user's own): {E.GamesIndex.signature(db)[0]}")
g = E.GamesIndex(cache)
t = time.perf_counter()
g.ensure(db)
print(f"first build: {time.perf_counter() - t:.2f} s, {g.walked} games walked, {len(g._pos):,} positions, cache {cache.stat().st_size:,} bytes")
g2 = E.GamesIndex(cache)
t = time.perf_counter()
g2.ensure(db)
print(f"read back from the cache: {time.perf_counter() - t:.2f} s, {g2.walked} games walked")
b = chess.Board()
for s in "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6".split():
    b.push_san(s)
r = E.lookup(b, "games", library=E.Library(), games=g2)
print(f"after 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6: {r['total']} games, {r['asWhite']} as White; "
      + ", ".join(f"{x['san']} {x['games']}" for x in r["rows"]))
import sqlite3  # noqa: E402

con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
own = E.GamesIndex._own(con)
games = con.execute(f"SELECT source, external_id, played_at, speed, pgn FROM games WHERE {own} ORDER BY id").fetchall()
con.close()
key = E.poly_key(b)
reached = [f"{s}:{x}" for s, x, _p, _sp, pgn in games if any(k == key for k, _m in E._walk(pgn, E.GamesIndex.MAX_PLY))]
print(f"games reaching it (walked again, by platform game id in the set file): {len(reached)}")
ratings = E.user_ratings(db)
for x in ratings:
    print(f"rating: {x['platform']} {x['speed']}: {x['games']} games, latest {x['rating']} ({x['at']})")
if len(sys.argv) > 2:
    with open(sys.argv[2], "w") as f:
        f.write("# measure_games.py: the games walked (platform game id), then the games reaching the position looked up,\n"
                "# then the game each latest rating was read from (platform, speed, game id)\n")
        for s, x, _p, _sp, _pgn in games:
            f.write(f"walked {s}:{x}\n")
        for g in reached:
            f.write(f"reached {g}\n")
        for r in ratings:
            g = next((f"{s}:{x}" for s, x, p, sp, _pgn in games if s == r["platform"] and sp == r["speed"] and p == r["at"]), "?")
            f.write(f"rating {r['platform']} {r['speed']} {g}\n")
for sp in (None, "bullet", "blitz", "rapid", "classical"):
    p = E.place_user(ratings, speed=sp)
    print(f"placement (speed {sp or 'most played'}): {p['label']}; {p['source']}; files {', '.join(p['files'])}")

"""SHIP-3 C5: a made-up library for the website's check: public Lichess games of this run's fresh month whose silent mistakes the tactics sentences speak on, the players
renamed (Avery is the user) and every link dropped, imported and reviewed by the sidecar against a temporary database.

    python tools/ship3/site_library.py OUT.db RUN [--games 3]     # and OUT.json: the plies; the last game is imported and not reviewed
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "sidecar")]

from tools.chain1 import marks as M  # noqa: E402
from tools.ship3 import common as S  # noqa: E402

DROP = ("Site", "GameId", "Link", "Annotator", "WhiteTitle", "BlackTitle", "WhiteFideId", "BlackFideId")


def renamed(pgn: str, side: str, day: int) -> str:
    you = {"white": ("Avery", "Blake"), "black": ("Blake", "Avery")}[side]
    heads = []
    for k, v in re.findall(r'(?m)^\[(\w+) "(.*)"\]', pgn):
        if k not in DROP and k not in ("White", "Black", "UTCDate", "Date"):
            heads.append(f'[{k} "{v}"]')
    heads += [f'[White "{you[0]}"]', f'[Black "{you[1]}"]', f'[UTCDate "2026.12.{day:02d}"]', f'[Date "2026.12.{day:02d}"]']
    return "\n".join(heads) + "\n\n" + pgn[pgn.index("\n\n") + 2:]


def main(out: Path, run: str, n: int) -> int:
    from smoke_test import Client
    by: dict = {}
    for r in M.said(run):
        by.setdefault((r["key"], "white" if " w " in r["fen"] else "black"), []).append(r)
    best = sorted(by.items(), key=lambda q: (-len(q[1]), q[0]))
    games = {g["id"]: g for g in S.rows(S.GAMES)}
    picked, seen = [], set()
    for (key, side), rs in best:
        if key not in seen and len(picked) < n + 1:
            seen.add(key)
            picked.append((key, side, rs))
    for f in out.parent.glob(out.name + "*"):
        f.unlink()
    c, meta = Client(out), []
    try:
        for i, (key, side, rs) in enumerate(picked):
            res = c.request("import_pgn", {"pgn": renamed(games[key]["pgn"], side, 20 - i), "usernames": ["avery"]}, timeout=60)
            gid = (res.get("gameIds") or [res.get("gameId")])[0]
            if i < n:
                c.request("analyze_game", {"game_id": gid}, timeout=60)
                c.wait_event("analysis_done", timeout=900)
            meta.append({"day": 20 - i, "side": side, "reviewed": i < n, "plies": len(games[key]["plies"]), "said": [[r["ply"], r["out"]["sentence"]] for r in sorted(rs, key=lambda r: r["ply"])]})
    finally:
        c.close()
    con = sqlite3.connect(out)                      # one file is uploaded: nothing may wait in its -wal (the last game was missing from the first try)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    out.with_suffix(".json").write_text(json.dumps(meta, indent=1))
    print(time.strftime("%F %T"), json.dumps(meta))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit(main(Path(a[0]), a[1], int(a[a.index("--games") + 1]) if "--games" in a else 3))

#!/usr/bin/env python3
"""WEB-1c B2 (WEB.md V2): a made-up library for the website's render sweep, reviewed by the desktop core.

    python tools/web1c/library.py <out.db> [--games 6]

Public games only: the first <games> keys of WEB-0's committed Lichess sample (review/scratch/web0/samples/lichess.set.txt, read at
run time so no game id is written here), fetched from Lichess's public export (CC0; no identifier sent), with the players renamed to
two invented ones (Avery as White, Blake as Black; the user is "avery") and the Site/GameId/Link headers dropped, plus the 1852
Evergreen game (public domain) as bob v alice. Imported through the sidecar's import_pgn and reviewed by analyze_game at the app's
standard options, against a temporary database and data folder (ZUGZWANG_DB, ZUGZWANG_DATA_DIR); never the owner's data. Stockfish 18
from stockfish/ (tools/get_stockfish.sh)."""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sidecar"))
from smoke_test import Client  # noqa: E402

SAMPLE = ROOT / "review" / "scratch" / "web0" / "samples" / "lichess.set.txt"
EVERGREEN = """[Event "Berlin"]
[Site "Berlin"]
[Date "1852.01.01"]
[White "bob"]
[Black "alice"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. b4 Bxb4 5. c3 Ba5 6. d4 exd4 7. O-O d3 8. Qb3 Qf6 9. e5 Qg6 10. Re1 Nge7 11. Ba3 b5
12. Qxb5 Rb8 13. Qa4 Bb6 14. Nbd2 Bb7 15. Ne4 Qf5 16. Bxd3 Qh5 17. Nf6+ gxf6 18. exf6 Rg8 19. Rad1 Qxf3 20. Rxe7+ Nxe7
21. Qxd7+ Kxd7 22. Bf5+ Ke8 23. Bd7+ Kf8 24. Bxe7# 1-0
"""
DROP = ("Site", "GameId", "Link", "Annotator", "WhiteTitle", "BlackTitle", "WhiteFideId", "BlackFideId")


def public_games(n: int) -> list[str]:
    ids = [ln.split()[0].split(":", 1)[1] for ln in SAMPLE.read_text().splitlines() if ln.strip()][:n]
    out = []
    for i, gid in enumerate(ids):
        req = urllib.request.Request(f"https://lichess.org/game/export/{gid}?clocks=true&evals=false&opening=true",
                                     headers={"Accept": "application/x-chess-pgn", "User-Agent": "zugzwang-measure"})
        with urllib.request.urlopen(req) as r:  # noqa: S310
            pgn = r.read().decode()
        heads = []
        for ln in pgn.splitlines():
            m = re.match(r'\[(\w+) "(.*)"\]', ln)
            if not m:
                continue
            k, v = m.groups()
            if k in DROP:
                continue
            if k == "White":
                v = "Avery"
            elif k == "Black":
                v = "Blake"
            elif k == "UTCDate":
                v = f"2026.12.{12 - i:02d}"
            heads.append(f'[{k} "{v}"]')
        body = pgn[pgn.index("\n\n") + 2:]
        out.append("\n".join(heads) + "\n\n" + body)
        time.sleep(1.0)  # Lichess's API: one request at a time
    return out


def main(out: Path, n: int) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    for f in out.parent.glob(out.name + "*"):
        f.unlink()
    pgns = public_games(n) + [EVERGREEN]
    c = Client(out)
    try:
        ids = []
        for p in pgns:
            res = c.request("import_pgn", {"pgn": p, "usernames": ["avery", "alice"]}, timeout=60)
            ids.extend(res.get("gameIds") or [res.get("gameId")])
        done = []
        for gid in [i for i in ids if i]:
            t0 = time.monotonic()
            c.request("analyze_game", {"game_id": gid}, timeout=60)
            d = c.wait_event("analysis_done", timeout=900)
            done.append({"game": gid, "s": round(time.monotonic() - t0, 1), "w": d.get("whiteAccuracy"), "b": d.get("blackAccuracy")})
        print(json.dumps({"out": str(out), "games": len(ids), "reviews": done}))
    finally:
        c.close()


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), int(a[a.index("--games") + 1]) if "--games" in a else 6)

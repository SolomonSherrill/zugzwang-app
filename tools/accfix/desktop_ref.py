#!/usr/bin/env python3
"""ACC-FIX B3 (WEB.md AF4): the desktop app's path for the made-up copy of the game: imported and reviewed by the sidecar (its own
SQLite, Python's sqlite3) at the app's standard options, against a temporary database and data folder (never the owner's data).
Writes two libraries beside *out*: <out>-noreview.db (the game imported, not reviewed: the website's import in the tests) and
<out>.db (reviewed), and prints the desktop's accuracies as the core computed them and as the database holds them.

    python tools/accfix/desktop_ref.py <pgn> <out-prefix> [--user player_black]
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sidecar"))
from smoke_test import Client  # noqa: E402


def main(pgn_path: Path, prefix: Path, user: str) -> None:
    prefix.parent.mkdir(parents=True, exist_ok=True)
    pgn = pgn_path.read_text()
    work = prefix.parent / (prefix.name + "-work.db")
    for f in prefix.parent.glob(prefix.name + "*"):
        f.unlink()
    c = Client(work)
    try:
        res = c.request("import_pgn", {"pgn": pgn, "usernames": [user]}, timeout=60)
        gid = res.get("gameId") or (res.get("gameIds") or [None])[0]
    finally:
        c.close()
    src = sqlite3.connect(work)
    dst = sqlite3.connect(str(prefix) + "-noreview.db")
    src.backup(dst)
    dst.execute("PRAGMA journal_mode=DELETE")
    dst.close()
    src.close()
    c = Client(work)
    try:
        t0 = time.monotonic()
        c.request("analyze_game", {"game_id": gid}, timeout=60)
        d = c.wait_event("analysis_done", timeout=900)
        secs = round(time.monotonic() - t0, 1)
        g = c.request("get_game", {"game_id": gid}, timeout=60)
    finally:
        c.close()
    src = sqlite3.connect(work)
    dst = sqlite3.connect(str(prefix) + ".db")
    src.backup(dst)
    dst.execute("PRAGMA journal_mode=DELETE")
    row = dst.execute("SELECT typeof(white_accuracy), white_accuracy, typeof(black_accuracy), black_accuracy, engine_name, depth "
                      "FROM analysis_runs WHERE completed_at IS NOT NULL").fetchall()
    dst.close()
    src.close()
    for f in prefix.parent.glob(work.name + "*"):
        f.unlink()
    print(json.dumps({"game": gid, "seconds": secs, "core": {"white": d.get("whiteAccuracy"), "black": d.get("blackAccuracy")},
                      "rpc": {"white": g["analysis"]["whiteAccuracy"], "black": g["analysis"]["blackAccuracy"]},
                      "db": row, "labels": [m["classification"] for m in g["analysis"]["moves"]]}))


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), Path(a[1]), a[a.index("--user") + 1] if "--user" in a else "player_black")

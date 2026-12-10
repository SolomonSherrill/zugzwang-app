#!/usr/bin/env python3
"""SYNC-FIX C2/C4: the repair of the copies Chess.com's new game links made, by hand: a dry run (read only) and the write.

  .venv/bin/python tools/sync_repair.py <db> <out prefix>                    # dry run: opens <db> read only, writes <prefix>.out
  .venv/bin/python tools/sync_repair.py <db> <out prefix> --write --expect <dry run .out>

The dry run works on a database before schema v37 (his live one, read only). The write opens the database through the app's Database
(its migrations, v37 among them), refuses unless the dry run's figures (copies, real new games, ambiguous, what hangs off the copies)
equal the ones in --expect, and then does exactly what the app's start does (`sync_repair.run_at_start`: a verified backup tagged
`app-repair` in the backups folder beside the database, the repair, the map file, the meta record). Prints the counts per table before
and after. The app's start applies the same repair by itself; this tool is for doing it with the app closed, eyes on the figures.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zugzwang.core import sync_repair  # noqa: E402


def _dry(db: Path) -> tuple[dict, dict]:
    con = sqlite3.connect(f"file:{urllib.parse.quote(str(db))}?mode=ro", uri=True)
    try:
        p = sync_repair.plan(con)
        hang = sync_repair.hanging(con, [c["copy"] for c in p["copies"]])
        return p, {**sync_repair.summary(p, hang), "table counts now": sync_repair.table_counts(con)}
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("out")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--expect", type=Path)
    a = ap.parse_args()
    if not a.db.is_file():
        print(f"no database at {a.db}", file=sys.stderr)
        return 2
    p, dry = _dry(a.db)
    lines = [f"database: {a.db.name}", "dry run (read only):", json.dumps(dry, indent=1)]
    played = sorted(c["played_at"] for c in p["copies"] if c.get("played_at"))
    if played:
        lines.append(f"copies played from {played[0]} to {played[-1]}")
    if p["ambiguous"]:
        lines.append(f"ambiguous (left as they are): {json.dumps(p['ambiguous'])}")
    if not a.write:
        Path(a.out + ".out").write_text("\n".join(lines) + "\n")
        print("\n".join(lines))
        return 0
    if a.expect is None:
        print("--write needs --expect <the dry run's .out>", file=sys.stderr)
        return 2
    want = a.expect.read_text()
    mine = json.dumps({k: v for k, v in dry.items() if k != "table counts now"}, indent=1)
    got_txt = want.split("dry run (read only):\n", 1)[-1]
    try:
        expected = json.loads(got_txt[: got_txt.index("\n}") + 2])
    except ValueError:
        print("the --expect file is not a dry run's output", file=sys.stderr)
        return 2
    expected.pop("table counts now", None)
    if json.loads(mine) != expected:
        print("refused: this database's figures are not the dry run's:\n" + mine, file=sys.stderr)
        return 3
    from zugzwang.core.database import Database
    db = Database(a.db)
    try:
        record = sync_repair.run_at_start(db, a.db, force=True)
    finally:
        db.close()
    lines += ["write:", json.dumps(record, indent=1) if record else "nothing to do (nothing written)"]
    Path(a.out + ".out").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())

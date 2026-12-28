"""BRIL-5 Q1: this run's own copy, .work/xp/BRIL-5/relabel.db, from the shared copy with the sqlite3 backup API; the shared copy is read only."""
import sqlite3
import sys

from common import COPY, WORK, connect

dst = WORK / "relabel.db"
if dst.exists():
    sys.exit(f"{dst} exists")
d = sqlite3.connect(dst)
connect(COPY).backup(d)
d.execute("PRAGMA journal_mode=DELETE")
print(dst.name, d.execute("PRAGMA integrity_check").fetchone()[0], d.execute("SELECT count(*) FROM move_analyses").fetchone()[0], "plies")

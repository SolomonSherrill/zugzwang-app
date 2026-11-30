"""POS-1: the owner's games on a copy (POSITIONAL.md "Data and safety"). No engine.

    python tools/pos1/make_copy.py <newest backup .db> <.work/pos1/copy.db>

Copies the backup with the sqlite3 backup API (read-only source), prints its versions, opens it with the app's Database
(main's additive migrations, on the copy only), relabels it to main's CLASSIFIER_VERSION with the app's relabel if behind
(its pre-relabel backup into .work/pos1/relabel-backup/), and prints the result. Refuses the live database.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def facts(con) -> None:
    print("  integrity", con.execute("PRAGMA integrity_check").fetchone()[0])
    print("  schema", con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone())
    print("  complete runs by classifier", con.execute(
        "SELECT classifier_version, count(*) FROM analysis_runs WHERE completed_at IS NOT NULL GROUP BY 1").fetchall())
    print("  coach", con.execute("SELECT coach_version, themes_version, count(*) FROM coach_moments GROUP BY 1,2").fetchall())
    print("  games", con.execute("SELECT count(*) FROM games").fetchone()[0],
          "runs", con.execute("SELECT count(*) FROM analysis_runs").fetchone()[0],
          "plies", con.execute("SELECT count(*) FROM move_analyses").fetchone()[0])


def main() -> int:
    src, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    live = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()
    if src == live or dst == live:
        sys.exit("refusing the live database")
    if dst.exists():
        sys.exit(f"{dst} exists")
    os.environ["ZUGZWANG_DB"] = str(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    d = sqlite3.connect(str(dst))
    s.backup(d)
    s.close()
    print(f"copied {src} -> {dst} with the sqlite3 backup API")
    facts(d)
    d.close()
    from zugzwang.core.classification import CLASSIFIER_VERSION
    from zugzwang.core.database import Database
    from zugzwang.core.relabel import relabel_stale
    db = Database(dst)
    db.close() if hasattr(db, "close") else None
    print("opened with the app's Database (migrations applied on the copy)")
    t0 = time.time()
    r = relabel_stale(dst, backup_dir=dst.parent / "relabel-backup")
    print(f"main's CLASSIFIER_VERSION {CLASSIFIER_VERSION}; relabel_stale: {r}; {time.time() - t0:.1f} s")
    d = sqlite3.connect(str(dst))
    facts(d)
    d.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

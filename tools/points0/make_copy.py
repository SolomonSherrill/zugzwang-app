"""N1: the copy of the newest backup (sqlite3's backup API) and LEVEL-1's Maia rows, into .work/points0/. Never the live database.

    python tools/points0/make_copy.py
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.points0 import common as C  # noqa: E402


def main() -> int:
    C.refuse_live(C.BACKUP)
    C.DATA.mkdir(parents=True, exist_ok=True)
    if C.COPY.exists():
        C.COPY.unlink()
    src = sqlite3.connect(f"file:{C.BACKUP}?mode=ro", uri=True)
    dst = sqlite3.connect(C.COPY)
    src.backup(dst)
    ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
    n = dst.execute("SELECT count(*) FROM games").fetchone()[0]
    dst.close()
    src.close()
    for p in C.MAIA:
        shutil.copyfile(p, C.DATA / p.name)
    print(f"copy of {C.BACKUP.name}: integrity {ok}, {n} games; Maia rows: {', '.join(p.name for p in C.MAIA)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

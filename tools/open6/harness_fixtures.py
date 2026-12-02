"""OPEN-6 C: the harness's Openings fixtures (desktop/harness/open6_fixtures.json) from the real sidecar on a copy.

    .venv/bin/python tools/open6/harness_fixtures.py --db COPY --trainer-book ALL20.bin --explorer-dir DIR \
        --out desktop/harness/open6_fixtures.json

A temporary data folder (explorer/ links to the "Your level" files the placement names, a backup-API copy of COPY), the
sidecar's OPEN-6 methods on it, the day fixed at 2026-12-01 (the harness's, the drawings'): the lobby, Your repertoire (the
openings the schedule joins: the drawing's state) and Explore, and the approved descriptions with their card texts. No
engine. Counts, opening names and moves only: no game, no player.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import queue
import types
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("--db", "--trainer-book", "--explorer-dir", "--out"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    data = Path(tempfile.mkdtemp(prefix="o6fx"))
    (data / "explorer").mkdir()
    db = data / "z.db"
    src = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    dst = sqlite3.connect(db)
    src.backup(dst)
    dst.close()
    src.close()
    os.environ["ZUGZWANG_DATA_DIR"] = str(data)
    os.environ["ZUGZWANG_DB"] = str(db)
    sys.path[:0] = [str(ROOT), str(ROOT / "sidecar")]
    import main as sidecar
    from zugzwang.core import explorer as E
    from zugzwang.core.database import Database
    from zugzwang.core.openings import OpeningsBook
    place = E.place_user(E.user_ratings(db))
    for f in place["files"]:
        name = E.spec(f).file
        os.symlink(Path(a.explorer_dir) / name, data / "explorer" / name)
    sidecar._today = lambda: date(2026, 12, 1)
    sidecar._emit = lambda _e, _d: None
    replies: dict[int, object] = {}
    calls: queue.Queue = queue.Queue()            # post_call: run on this (the app) thread, as the sidecar's loop does

    def reply(rid, res):
        replies[rid] = res
    sidecar._reply = reply
    sidecar._reply_error = lambda rid, msg: reply(rid, {"__error": msg})
    s = object.__new__(sidecar.Server)
    s._db_path = db
    s._db = Database(db)
    s._trainer_openings = OpeningsBook(book_path=Path(a.trainer_book))
    s._openings = s._trainer_openings
    s._coverage = types.SimpleNamespace(running=lambda: False)
    s._trainer_book = None
    s.post_call = calls.put

    def deferred(rid, call):
        call(rid)
        while rid not in replies:
            calls.get(timeout=120)()
        out = replies.pop(rid)
        if isinstance(out, dict) and "__error" in out:
            raise SystemExit(f"error: {out['__error']}")
        return out
    lobby = s.rpc_trainer_lobby()
    st = s._t2_state()
    if st.get("index_thread"):
        st["index_thread"].join()
    lobby = s.rpc_trainer_lobby()
    for k in ("bookPath", "trainerBook", "trainerBookJob"):
        lobby.pop(k, None)
    rep = deferred(1, s.rpc_repertoire)
    explore = deferred(2, s.rpc_openings_explore)
    desc = s.rpc_opening_descriptions()
    out = {"today": "2026-12-01", "trainer_lobby": lobby, "repertoire": rep, "openings_explore": explore,
           "opening_descriptions": desc}
    Path(a.out).write_text(json.dumps(out, sort_keys=True, ensure_ascii=False))
    print(f"wrote {a.out}: {len(lobby['families'])} families; saved as White "
          f"{[c['family'] for c in rep['saved']['white']]}, as Black {[c['family'] for c in rep['saved']['black']]}; "
          f"level installed {explore['levelInstalled']} ({explore['placement']['label']})")
    s._db.close()
    shutil.rmtree(data, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

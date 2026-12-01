"""TRAINER-2 F: the harness's trainer fixtures (desktop/harness/trainer2_fixtures.json) from the real sidecar on a copy.

    .venv/bin/python tools/trainer2/harness_fixtures.py --db COPY --trainer-book STANDARD.bin --elite-book ELITE.bin \
        --explorer-dir DIR --out desktop/harness/trainer2_fixtures.json

A temporary data folder (books/ and explorer/ links to the files named, a copy of COPY), the sidecar's TRAINER-2 methods on
it, the day fixed at 2026-12-01 (the harness's): the lobby, the Ruy Lopez as White and as Black (the engine's verdicts
filled for White, depth 14, so its alternatives and badges are the app's), the Queen's Gambit Declined as White. Paths are
dropped. Opening names and moves only: no game, no player.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("--db", "--trainer-book", "--elite-book", "--explorer-dir", "--out"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    data = Path(tempfile.mkdtemp(prefix="t2fx"))
    (data / "books").mkdir()
    (data / "explorer").mkdir()
    os.symlink(a.elite_book, data / "books" / "zugzwang-book-elite-10-games.bin")
    db = data / "z.db"
    src = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    dst = sqlite3.connect(db)
    src.backup(dst)
    dst.close()
    src.close()
    os.environ["ZUGZWANG_DATA_DIR"] = str(data)
    os.environ["ZUGZWANG_DB"] = str(db)
    sys.path[:0] = [str(ROOT), str(ROOT / "sidecar")]
    import chess
    import chess.engine
    import main as sidecar
    from zugzwang.core import explorer as E
    from zugzwang.core import trainer_lines as TL
    from zugzwang.core.database import Database
    from zugzwang.core.engine_locator import find_stockfish
    from zugzwang.core.openings import OpeningsBook
    place = E.place_user(E.user_ratings(db))
    for b in place["bands"]:
        os.symlink(Path(a.explorer_dir) / f"zugzwang-explorer-{place['speed']}-{b}.zex",
                   data / "explorer" / f"zugzwang-explorer-{place['speed']}-{b}.zex")
    sidecar._today = lambda: date(2026, 12, 1)
    sidecar._emit = lambda e, d: None
    s = object.__new__(sidecar.Server)
    s._db_path = db
    s._db = Database(db)
    s._trainer_openings = OpeningsBook(book_path=Path(a.trainer_book))
    s._openings = s._trainer_openings
    s._coverage = types.SimpleNamespace(running=lambda: False)
    s._trainer_book = None
    # the engine's verdicts for the Ruy Lopez as White
    fam = s._t2_family("Ruy Lopez")
    st = s._t2_state()
    srcs, _info = s._t2_sources("Ruy Lopez")
    eng = chess.engine.SimpleEngine.popen_uci(str(find_stockfish()))
    eng.configure({"Threads": 1, "Hash": 64})
    TL.fill(eng, lambda ch: TL.build(fam.names, chess.WHITE, srcs, ch)[0], chess.WHITE, srcs, st["checks"])
    eng.quit()
    st["cache"].clear()
    lobby = s.rpc_trainer_lobby()
    st["index_thread"].join()
    lobby = s.rpc_trainer_lobby()
    for k in ("bookPath", "trainerBook", "trainerBookJob"):     # paths, and byte counts the public scan reads as ids
        lobby.pop(k, None)
    out = {
        "today": "2026-12-01",
        "placement": {k: place[k] for k in ("label", "speed", "bands", "lichessRating")},
        "trainer_lobby": lobby,
        "trainer_family": {
            "Ruy Lopez|white": s.rpc_trainer_family("Ruy Lopez", "white"),
            "Ruy Lopez|black": s.rpc_trainer_family("Ruy Lopez", "black"),
            "Queen's Gambit Declined|white": s.rpc_trainer_family("Queen's Gambit Declined", "white"),
        },
    }
    for f in out["trainer_family"].values():
        f["engine"] = {"available": True, "running": False, "done": 0, "total": 0}
        f["strong"]["bytes"] = round(f["strong"]["bytes"], -6)          # to the MB shown
    Path(a.out).write_text(json.dumps(out, sort_keys=True))
    print(f"wrote {a.out}: {len(lobby['families'])} families; Ruy Lopez as White {len(out['trainer_family']['Ruy Lopez|white']['lines'])} lines")
    s._db.close()
    shutil.rmtree(data, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

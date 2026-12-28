"""DESIGN-1b D2: the desktop harness's data, so that Explore, Rated and About can be shot (harness/ux1Audit.ts with harness/ux1States.ts).

    python tools/design1/harness_data.py OUT [LIBRARY.db]

Writes OUT/db/anon.db and OUT/db/long.db (WEB-1c's made-up library, or LIBRARY.db, with a rated puzzle set imported from
tests/fixtures/puzzles_small.csv.zst) and OUT/data (a data folder: the opening trainer's own book and the book in use, linked to the dev
run's books, which are only read, never written; no book there: Openings then shows its download, as a new install does). Then:

    cd desktop && ZUGZWANG_DATA_DIR=OUT/data UX1_GAME=1 UX1_LONG_GAME=1 UX1_STATES=harness/ux1States.ts node harness/ux1Audit.ts OUT/db OUT/shots
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _drop_illegal(puzzles: Path) -> None:
    """Some of the fixture's puzzles hold a move their position does not allow (the import does not play the moves): the app draws a
    rated puzzle at random, and on one of those the page logs an error, so a run's result would be the draw's."""
    import chess
    c = sqlite3.connect(puzzles)
    c.row_factory = sqlite3.Row
    for r in c.execute("SELECT * FROM puzzles").fetchall():
        board = chess.Board(r["fen"])
        for uci in r["moves_uci"].split():
            if chess.Move.from_uci(uci) not in board.legal_moves:
                c.execute("DELETE FROM puzzles WHERE id = ?", (r["id"],))
                print("dropped", r["id"], "(an illegal move)")
                break
            board.push_uci(uci)
    c.commit()
    c.close()


def main() -> int:
    out = Path(sys.argv[1]).resolve()
    lib = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "review" / "scratch" / "web1c" / "libraries" / "library.db"
    if ".zugzwang" in out.parts or ".zugzwang" in lib.resolve().parts:
        sys.exit("a temp folder and a made-up library, never his data")
    db, data = out / "db", out / "data"
    db.mkdir(parents=True, exist_ok=True)
    (data / "books").mkdir(parents=True, exist_ok=True)
    os.environ["ZUGZWANG_DATA_DIR"] = str(data)
    anon = db / "anon.db"
    shutil.copyfile(lib, anon)
    os.environ["ZUGZWANG_DB"] = str(anon)
    from zugzwang.core import books
    from zugzwang.core.database import Database
    from zugzwang.core.puzzle_core import import_puzzles_file
    Database(anon).close()                          # the schema brought up to date, the puzzle tables among it
    last = None
    for last in import_puzzles_file(ROOT / "tests" / "fixtures" / "puzzles_small.csv.zst", anon):
        pass
    print("puzzles:", last)
    _drop_illegal(db / "anon-puzzles.db")
    shutil.copyfile(anon, db / "long.db")
    shutil.copyfile(db / "anon-puzzles.db", db / "long-puzzles.db")     # the set lives beside its library
    src = Path.home() / ".zugzwang" / "books"       # read only: linked, never written
    linked = []
    for b in books.MANIFEST:
        f = src / b.file
        if b.id in (books.DEFAULT_ID, books.TRAINER_DEFAULT_ID) and f.exists():
            to = data / "books" / b.file
            if not to.exists():
                to.symlink_to(f)
            linked.append(b.id)
    if books.DEFAULT_ID in linked:
        e = books.spec(books.DEFAULT_ID)
        rec = {"id": e.id, "file": e.file, "sha256": e.sha256, "relabelled": True}
        if books.TRAINER_DEFAULT_ID in linked:
            rec["trainer"] = books.TRAINER_DEFAULT_ID
        (data / "books" / "active.json").write_text(json.dumps(rec))
        (data / "books" / "default.json").write_text(json.dumps({"id": e.id}))
    print("books linked:", ", ".join(linked) or "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

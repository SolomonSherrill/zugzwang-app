"""OPEN-1: the elite book in the manifest (for Review's book moves; not the default, not the trainer's),
and the opening trainer keeping its own book when the elite book is in use. Constructed data only."""
import json
from dataclasses import replace
from tests.sidecar_patch import patch_sidecar

import chess
import pytest

import sidecar.main as sidecar
from tests.bookfile import spec_for, write_book
from zugzwang.core import books
from zugzwang.core.database import Database
from zugzwang.core.openings import OpeningsBook

START = chess.Board()
NF3 = chess.Move.from_uci("g1f3")


def test_the_elite_book_is_the_default_and_not_the_trainers():
    # BOOK1 (FIX-B10, owner 2026-11-28): the default for Review's book labels; the trainer keeps the Standard book
    elite = [b for b in books.MANIFEST if not b.trainer]
    assert len(elite) == 1
    e = elite[0]
    assert e.id.startswith("elite-") and e.label == "Elite" and e.default
    assert books.DEFAULT_ID == e.id == "elite-10" and books.TRAINER_DEFAULT_ID == "all-20"
    assert e.url == "https://github.com/SolomonSherrill/zugzwang-app/releases/download/books-v1/" + e.file
    assert len(e.sha256) == 64 and e.bytes % 16 == 0
    assert "Lichess Elite Database" in e.note and "nikonoel" in e.note
    assert all(b.trainer for b in books.MANIFEST if b is not e)


@pytest.fixture
def two(tmp_path, monkeypatch):
    """A standard (trainer) book holding 1.e4, 1.d4, 1.Nf3 and an elite book holding 1.e4, 1.d4, both installed."""
    std_src = write_book(tmp_path / "std.bin", [(START, chess.Move.from_uci(u)) for u in ("e2e4", "d2d4", "g1f3")])
    el_src = write_book(tmp_path / "el.bin", [(START, chess.Move.from_uci(u)) for u in ("e2e4", "d2d4")])
    std = spec_for(std_src, "std")
    el = replace(spec_for(el_src, "el", default=False), trainer=False)
    monkeypatch.setattr(books, "MANIFEST", (std, el))
    for s, src in ((std, std_src), (el, el_src)):
        books.book_path(s).parent.mkdir(parents=True, exist_ok=True)
        books.book_path(s).write_bytes(src.read_bytes())
    return std, el


def test_the_trainer_keeps_its_book_while_the_elite_book_is_in_use(two, tmp_path):
    std, el = two
    books.set_active("std", relabelled=True)
    assert books.trainer_spec() == std
    assert "trainer" not in json.loads((books.books_dir() / "active.json").read_text())
    books.set_active("el", relabelled=True)
    assert books.active_spec() == el and books.trainer_spec() == std
    assert json.loads((books.books_dir() / "active.json").read_text())["trainer"] == "std"
    assert books.trainer_book_path() == books.book_path(std)
    # Review reads the elite book: 1.Nf3 is not book there
    review = OpeningsBook(eco_dir=tmp_path)
    assert review.is_book_move(START, chess.Move.from_uci("e2e4")) and not review.is_book_move(START, NF3)
    review.close()
    # neither book can be removed while one of them reads it
    with pytest.raises(books.BookError, match="trainer"):
        books.remove(std)
    with pytest.raises(books.BookError, match="in use"):
        books.remove(el)
    # back to the standard book: the trainer reads the book in use again
    books.set_active("std", relabelled=True)
    assert books.trainer_spec() == std
    books.remove(el)
    assert not books.installed(el)


def test_with_only_the_elite_book_installed_the_trainer_has_no_book(two):
    # BOOK1 (FIX-B10): the trainer never reads the elite book (OPEN-1's decided item 9 reversed); its first open
    # downloads the Standard book (tests/test_books_fixb10.py)
    std, el = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)
    assert books.trainer_spec() is None and books.trainer_book_path() is None
    books.set_active(None, relabelled=True)
    assert books.trainer_spec() is None and books.trainer_book_path() is None


@pytest.fixture
def sent(monkeypatch):
    frames = []
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: frames.append(obj))
    return frames


def _server(tmp_path):
    s = object.__new__(sidecar.Server)
    s._openings = OpeningsBook()
    s._load_trainer_book()
    s._books = sidecar.BookRunner(lambda fn: fn())
    s._db = Database(tmp_path / "t.db")
    s._facts_dirty = set()
    s._facts_refill_running = False
    return s


def test_the_sidecar_trainer_reads_its_own_book(two, tmp_path, sent):
    books.set_active("std", relabelled=True)
    books.set_active("el", relabelled=True)
    s = _server(tmp_path)
    assert s._trainer_openings is not s._openings
    assert not s._openings.is_book_move(START, NF3)                       # Review: the elite book
    s._handle_request({"id": 1, "method": "book_moves", "params": {"fen": START.fen(), "threshold": 0.0}})
    assert "g1f3" in sent[-1]["result"]["accepted"]                       # the trainer: the standard book
    s._handle_request({"id": 2, "method": "books_status"})
    st = sent[-1]["result"]
    assert st["active"] == "el" and st["trainerId"] == "std"
    assert [(b["id"], b["trainer"]) for b in st["books"]] == [("std", True), ("el", False)]
    s._db.close()


def test_switching_to_the_elite_book_keeps_the_trainers_coverage_index(two, tmp_path, sent, monkeypatch):
    std, el = two
    books.set_active("std", relabelled=True)
    s = _server(tmp_path)
    assert s._trainer_openings is s._openings                             # one book, one reader
    s._db.save_coverage_batch([("C20", "King's Pawn Game", "white", 1)])
    books.set_active("el", relabelled=True)
    s._book_switched({"id": "el", "relabelledRuns": []})
    assert s._db.coverage_indexed()                                       # the trainer's book did not change
    assert s._trainer_path == books.book_path(std)
    # the trainer's book changes (a second trainer book put in use): dropped. Nothing is deleted, since on Windows a
    # book file the trainer's reader holds open cannot be (FIX-B10 E: the second beta.14 cut's Windows job)
    std2_src = write_book(tmp_path / "std2.bin", [(START, chess.Move.from_uci(u)) for u in ("e2e4", "c2c4")])
    std2 = spec_for(std2_src, "std2", default=False)
    monkeypatch.setattr(books, "MANIFEST", (std, el, std2))
    books.book_path(std2).write_bytes(std2_src.read_bytes())
    books.set_active("std2", relabelled=True)
    s._book_switched({"id": "std2", "relabelledRuns": []})
    assert s._trainer_path == books.book_path(std2)
    assert not s._db.coverage_indexed()
    s._db.close()

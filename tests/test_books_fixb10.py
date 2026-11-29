"""FIX-B10 (owner, 2026-11-28; OPENING_DATA.md "FIX-B10"): BOOK2, the book switch that left an older classifier's
runs on the old book's labels, and its resume after a quit; BOOK1, the elite book the default for Review's book
labels (once per install, after any relabel or analysis), the trainer keeping the Standard book, downloaded on its
first open. Constructed data and the fixture's games (`tests/fixtures/cls_v2_games.db`), no network."""
import shutil
import sqlite3
import subprocess
import sys
import threading
import types
from dataclasses import replace
from pathlib import Path

import chess
import pytest

import sidecar.main as sidecar
from tests.bookfile import spec_for, write_book
from tests.test_book_relabel import FIXTURE, _rows
from zugzwang.core import books, relabel
from zugzwang.core.classification import CLASSIFIER_VERSION
from zugzwang.core.database import Database

REPO = Path(__file__).resolve().parents[1]
START = chess.Board()


@pytest.fixture
def db(tmp_path):
    """The fixture's games at the current classifier, no book in them."""
    p = tmp_path / "data" / "zugzwang.db"
    p.parent.mkdir()
    shutil.copy(FIXTURE, p)
    Database(p).close()
    relabel.relabel_stale(p, backup_dir=tmp_path / "pre")
    return p


@pytest.fixture
def book(tmp_path, db):
    pairs = [(chess.Board(r[2]), chess.Move.from_uci(r[3])) for r in _rows(db) if r[1] < 16]
    return write_book(tmp_path / "fixture-book.bin", pairs)


def _copy(db, name):
    p = db.parent / name
    shutil.copy(db, p)
    return p


def _stamp(db, version):
    con = sqlite3.connect(db)
    con.execute("UPDATE analysis_runs SET classifier_version=? WHERE completed_at IS NOT NULL", (version,))
    con.commit()
    con.close()


def _versions(db):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return {r[0] for r in con.execute("SELECT classifier_version FROM analysis_runs WHERE completed_at IS NOT NULL")}
    finally:
        con.close()


def _labels(db):
    return [(r[0], r[1], r[4], r[5]) for r in _rows(db)]


# ── BOOK2: runs at an older classifier ───────────────────────────────────────

def test_a_switch_relabels_the_book_plies_of_runs_at_an_older_classifier(db, book):
    """The owner's case: his runs at version 11, the code at 12; the switch wrote the flags and no label."""
    old = _copy(db, "old.db")
    _stamp(old, CLASSIFIER_VERSION - 1)
    cur = books.relabel_for_book(db, book, write=True)
    out = books.relabel_for_book(old, book, write=True)
    assert cur["labelsChanged"] > 0 and cur["runsOlderClassifier"] == 0
    assert out["labelsChanged"] == cur["labelsChanged"]
    assert out["runsOlderClassifier"] == out["runsChanged"] == cur["runsChanged"]
    assert _labels(old) == _labels(db)                       # the same book labels as at the current version
    assert _versions(old) == {CLASSIFIER_VERSION - 1}         # the run keeps its own version's stamp


def test_an_older_run_keeps_its_own_labels_off_the_book(db, book):
    old = _copy(db, "old.db")
    _stamp(old, CLASSIFIER_VERSION - 1)
    con = sqlite3.connect(old)
    # a label this classifier would not give, past the book: an older version's, which the switch must keep
    rid, ply = con.execute("SELECT run_id, ply FROM move_analyses WHERE ply = 40 AND classification != 'mistake' "
                           "ORDER BY run_id LIMIT 1").fetchone()
    con.execute("UPDATE move_analyses SET classification='mistake' WHERE run_id=? AND ply=?", (rid, ply))
    con.commit()
    con.close()
    out = books.relabel_for_book(old, book, write=True)
    assert out["labelsChanged"] > 0
    con = sqlite3.connect(old)
    assert con.execute("SELECT classification FROM move_analyses WHERE run_id=? AND ply=?",
                       (rid, ply)).fetchone()[0] == "mistake"
    con.close()


def test_the_dry_run_of_an_older_run_stays_inside_w20(db, book):
    old = _copy(db, "old.db")
    _stamp(old, CLASSIFIER_VERSION - 1)
    seen = []
    out = books.relabel_for_book(old, book, write=False, detail=lambda rid, ch: seen.extend(ch))
    assert out["labelsChanged"] > 0
    assert all(c[5] is not None and not books.outside_w20(c) for c in seen)


# ── BOOK2: switch, quit mid-relabel, reopen ───────────────────────────────────

_CHILD = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[3])
from tests.bookfile import spec_for
from zugzwang.core import books
import sidecar.main as sm
b = spec_for(Path(sys.argv[1]), "fixture")
books.MANIFEST = (b,)
real = books.relabel_for_book
def quitting(*a, progress=None, **k):
    def p(i, n):
        if i == 3:
            os._exit(9)              # the app quits after the third run's transaction
    return real(*a, progress=p, **k)
books.relabel_for_book = quitting
sm._emit = lambda e, d: None
r = sm.BookRunner(lambda fn: fn())
r.start("fixture", Path(sys.argv[2]), lambda out: None)
r._thread.join(120)
sys.exit(0)
"""


def _resumer(db, monkeypatch, relabel_state="idle"):
    s = object.__new__(sidecar.Server)
    s._books = sidecar.BookRunner(lambda fn: fn())
    s._relabel = types.SimpleNamespace(state=relabel_state)
    s._db_path = db
    s._book_resume_pending = True
    done = threading.Event()
    result = {}
    s._book_switched = lambda out: (result.update(out), done.set())
    monkeypatch.setattr(sidecar, "_emit", lambda e, d: None)
    return s, done, result


@pytest.mark.parametrize("older", [False, True], ids=["current", "older-classifier"])
def test_switch_quit_mid_relabel_and_reopen(db, book, monkeypatch, older):
    b = spec_for(book, "fixture")
    monkeypatch.setattr(books, "MANIFEST", (b,))
    books.download(b, opener=lambda url, t: open(book, "rb"))
    if older:
        _stamp(db, CLASSIFIER_VERSION - 1)
    want_db = _copy(db, "uninterrupted.db")
    books.relabel_for_book(want_db, book, write=True)
    want = _labels(want_db)
    assert want != _labels(db)
    # the switch, and the app quitting mid-relabel (a real process exit, three runs written)
    child = subprocess.run([sys.executable, "-c", _CHILD, str(book), str(db), str(REPO)], cwd=REPO,
                           capture_output=True, text=True, timeout=300)
    assert child.returncode == 9, child.stderr
    st = books.active_state()
    assert st["id"] == "fixture" and st["relabelled"] is False
    mid = _labels(db)
    assert mid != want                                             # stopped part-way
    assert len(list((db.parent / "backups").glob("*-pre-book-fixture.db"))) == 1
    # reopen: the resume finishes the relabel
    s, done, result = _resumer(db, monkeypatch)
    s._resume_book_switch()
    assert done.wait(120), s._books.last
    assert books.active_state()["relabelled"] is True
    assert _labels(db) == want
    assert result["labelsChanged"] > 0 and result["integrity"] == "ok"


def test_a_resume_waits_for_the_relabel_on_update(db, book, monkeypatch):
    b = spec_for(book, "fixture")
    monkeypatch.setattr(books, "MANIFEST", (b,))
    books.download(b, opener=lambda url, t: open(book, "rb"))
    books.set_active("fixture", relabelled=False)
    s, done, _ = _resumer(db, monkeypatch, relabel_state="running")
    s._resume_book_switch()
    assert not s._books.running() and s._book_resume_pending       # waits, nothing started
    s._relabel.state = "done"
    s._resume_book_switch()                                        # as _after_relabel calls it
    assert done.wait(120), s._books.last
    assert books.active_state()["relabelled"] is True and not s._book_resume_pending


# ── BOOK1: the default, once per install ──────────────────────────────────────

@pytest.fixture
def two(tmp_path, monkeypatch):
    """A standard (trainer) book and an elite (default) book, both installed, as the manifest's two kinds."""
    std_src = write_book(tmp_path / "std.bin", [(START, chess.Move.from_uci(u)) for u in ("e2e4", "d2d4", "g1f3")])
    el_src = write_book(tmp_path / "el.bin", [(START, chess.Move.from_uci(u)) for u in ("e2e4", "d2d4")])
    std = replace(spec_for(std_src, "std", default=False), trainer_default=True)
    el = replace(spec_for(el_src, "el", default=True), trainer=False)
    monkeypatch.setattr(books, "MANIFEST", (std, el))
    monkeypatch.setattr(books, "DEFAULT_ID", "el")
    monkeypatch.setattr(books, "TRAINER_DEFAULT_ID", "std")
    for s, src in ((std, std_src), (el, el_src)):
        books.book_path(s).parent.mkdir(parents=True, exist_ok=True)
        books.book_path(s).write_bytes(src.read_bytes())
    return std, el, std_src


def test_the_manifest_default_is_the_elite_book_and_the_trainers_the_standard():
    assert books.DEFAULT_ID == "elite-10" and books.spec("elite-10").default and not books.spec("elite-10").trainer
    assert books.TRAINER_DEFAULT_ID == "all-20" and books.spec("all-20").trainer and not books.spec("all-20").default


def test_the_default_switch_is_needed_once(two):
    assert books.default_switch_needed()                           # a new install: no book
    books.set_active("std", relabelled=True)
    assert books.default_switch_needed()                           # an existing install on the Standard book
    books.set_active("el", relabelled=False)
    assert books.default_switch_needed()                           # switched, the relabel not finished
    books.set_active("el", relabelled=True)
    assert not books.default_switch_needed()
    books.set_active("std", relabelled=True)                       # picked in Settings afterwards: it stays
    assert not books.default_switch_needed()


def _bare(db, monkeypatch, events):
    s = object.__new__(sidecar.Server)
    s._books = sidecar.BookRunner(lambda fn: fn())
    s._trainer_book = sidecar.TrainerBookRunner(lambda fn: fn())
    s._relabel = types.SimpleNamespace(state="idle")
    s._sync = types.SimpleNamespace(running=lambda: False)
    s._analysis = types.SimpleNamespace(games_pending=0)
    s._db_path = db
    s._db = None
    s._openings = None
    s._trainer_openings = None
    s._trainer_path = None
    s.post_call = lambda fn: None          # the retry timer's call is made by hand here
    monkeypatch.setattr(sidecar, "_emit", lambda e, d: events.append((e, dict(d))))
    return s


def test_book_default_waits_for_a_relabel_or_an_analysis_then_switches(two, db, monkeypatch):
    std, el, _ = two
    books.set_active("std", relabelled=True)
    events = []
    s = _bare(db, monkeypatch, events)
    done = threading.Event()
    s._book_switched = lambda out: done.set()
    s._relabel.state = "running"
    r = s.rpc_book_default()
    assert r == {"started": False, "waiting": "relabel", "id": "el"} and not s._books.running()
    s._default_timer.cancel()
    s._relabel.state = "done"
    s._analysis.games_pending = 1
    assert s._try_default_switch()["waiting"] == "analysis"
    s._default_timer.cancel()
    s._analysis.games_pending = 0
    assert s._try_default_switch() == {"started": True, "id": "el"}
    assert done.wait(120), s._books.last
    st = books.active_state()
    assert st["id"] == "el" and st["relabelled"] is True and st["trainer"] == "std"
    assert list((db.parent / "backups").glob("*-pre-book-el.db"))   # backed up first, as built
    assert s.rpc_book_default() == {"started": False, "done": True, "id": "el"}
    assert books.trainer_spec() == std                              # the trainer keeps the Standard book


def test_the_trainer_downloads_the_standard_book_on_its_first_open(two, db, monkeypatch):
    std, el, std_src = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)
    assert books.trainer_spec() is None                             # never the elite book
    monkeypatch.setattr(books, "_default_open", lambda url, timeout: open(std_src, "rb"))
    events = []
    s = _bare(db, monkeypatch, events)
    done = threading.Event()
    s._trainer_book = sidecar.TrainerBookRunner(lambda fn: (fn(), done.set()))
    assert s.rpc_trainer_book_install() == {"started": True, "id": "std"}
    assert done.wait(60)
    kinds = [e for e, _ in events]
    assert "trainer_book_progress" in kinds and kinds[-1] == "trainer_book_done"
    assert events[-1][1] == {"id": "std"}
    assert books.trainer_spec() == std and s._trainer_path == books.book_path(std)
    assert books.active_state()["id"] == "el"                       # Review's book is not touched
    assert s.rpc_trainer_book_install() == {"started": False, "installed": True}


def test_a_failed_trainer_download_says_so_and_installs_nothing(two, db, monkeypatch):
    std, el, _ = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)

    def broken(url, timeout):
        raise OSError("network is unreachable")
    monkeypatch.setattr(books, "_default_open", broken)
    events = []
    s = _bare(db, monkeypatch, events)
    s.rpc_trainer_book_install()
    s._trainer_book._thread.join(30)
    assert events[-1][0] == "trainer_book_error" and "unreachable" in events[-1][1]["message"]
    assert books.trainer_spec() is None and not books.installed(std)

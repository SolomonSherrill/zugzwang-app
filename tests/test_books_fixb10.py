"""FIX-B10 (owner, 2026-11-28; OPENING_DATA.md "FIX-B10"), BOOK1: the elite book the default for Review's book labels (once
per install, after any relabel or analysis), the trainer keeping the Standard book, downloaded on its first open.
Constructed data only, no network. BOOK2's tests, on the fixture's games, are `tests/test_book_switch_fixb10.py`
(not published)."""
import threading
import types
from dataclasses import replace
from tests.sidecar_patch import patch_sidecar

import chess
import pytest

import sidecar.main as sidecar
from tests.bookfile import spec_for, write_book
from zugzwang.core import books
from zugzwang.core.database import Database

START = chess.Board()


@pytest.fixture
def db(tmp_path):
    """An empty app database: the switch backs it up and relabels nothing."""
    p = tmp_path / "data" / "zugzwang.db"
    p.parent.mkdir()
    Database(p).close()
    return p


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
    patch_sidecar(monkeypatch, sidecar, "_emit", lambda e, d: events.append((e, dict(d))))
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

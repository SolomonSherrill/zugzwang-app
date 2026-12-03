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
from zugzwang.core.openings import OpeningsBook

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


# ── CHECK-1 C (a tester's report, 2026-12-03): the elite book in use and no Standard book ──────────────────────

def _lobby_server(db, monkeypatch, events, sent):
    monkeypatch.setattr(books, "ELITE_ID", "el")
    s = _bare(db, monkeypatch, events)
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: sent.append(obj))
    s._openings = OpeningsBook()                    # Review's reader: the book in use
    s._load_trainer_book()
    s._db = Database(db)
    s._coverage = types.SimpleNamespace(running=lambda: False)
    # the lobby's lines index (TRAINER-2) is not under test: no thread of its own, so nothing reaches a later test
    s._t2_lobby = lambda index, today: {"families": {fi.name: {"color": "white", "lineCount": None, "progress": None}
                                                     for fi in index}, "linesIndexed": True}
    return s


def test_check1_c_with_only_the_elite_book_openings_offers_the_trainers_download(two, db, monkeypatch):
    """The trainer shared Review's elite reader, so trainer_lobby said a book was there: Openings never offered the
    Standard book, and its index then failed with "No opening book installed (Settings → Opening book)"."""
    std, el, _ = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)
    events, sent = [], []
    s = _lobby_server(db, monkeypatch, events, sent)
    assert s._openings.has_book                                     # Review reads the elite book
    assert s._trainer_ob is not s._openings and not s._trainer_ob.has_book
    s._handle_request({"id": 1, "method": "trainer_lobby"})
    lobby = sent[-1]["result"]
    assert lobby["bookAvailable"] is False and lobby["bookId"] is None
    assert lobby["trainerBook"]["id"] == "std" and lobby["trainerBookJob"] is None
    # the idle-time check judges nothing without the trainer's book (never lines from Review's)
    s._handle_request({"id": 2, "method": "trainer_background", "params": {"idle": True}})
    assert sent[-1]["result"] == {"started": False, "reason": "no book"}
    s._db.close()


def test_check1_c_once_the_standard_book_lands_the_trainer_reads_it(two, db, monkeypatch):
    std, el, std_src = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)
    monkeypatch.setattr(books, "_default_open", lambda url, timeout: open(std_src, "rb"))
    events, sent = [], []
    s = _lobby_server(db, monkeypatch, events, sent)
    done, posted = threading.Event(), []
    s._trainer_book = sidecar.TrainerBookRunner(lambda fn: (posted.append(fn), done.set()))
    assert s.rpc_trainer_book_install() == {"started": True, "id": "std"}
    assert done.wait(60)
    posted[0]()                                                     # on the app thread, as the app posts it
    assert s._trainer_ob.has_book and s._trainer_ob is not s._openings
    assert s._trainer_ob.is_book_move(START, chess.Move.from_uci("g1f3"))        # the Standard book, not the elite
    assert not s._openings.is_book_move(START, chess.Move.from_uci("g1f3"))      # Review's book untouched
    s._handle_request({"id": 1, "method": "trainer_lobby"})
    assert sent[-1]["result"]["bookAvailable"] is True and sent[-1]["result"]["bookId"] == "std"
    s._db.close()


def test_check1_c_the_trainers_download_can_be_cancelled(two, db, monkeypatch):
    std, el, std_src = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)
    gate = threading.Event()

    class Slow:
        """A response that waits for the test before each chunk."""
        def __init__(self):
            self.f = open(std_src, "rb")

        def read(self, n):
            gate.wait(10)
            return self.f.read(1024)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()
    monkeypatch.setattr(books, "_default_open", lambda url, timeout: Slow())
    events = []
    s = _bare(db, monkeypatch, events)
    assert s.rpc_trainer_book_cancel() == {"cancelled": False}                 # nothing running
    assert s.rpc_trainer_book_install() == {"started": True, "id": "std"}
    assert s.rpc_trainer_book_cancel() == {"cancelled": True}
    gate.set()
    s._trainer_book._thread.join(30)
    assert events[-1] == ("trainer_book_cancelled", {"id": "std"})
    assert not books.installed(std) and not list(books.books_dir().glob("*.part"))
    assert books.trainer_spec() is None and books.active_state()["id"] == "el"  # Review's book untouched
    # and it can be asked again
    monkeypatch.setattr(books, "_default_open", lambda url, timeout: open(std_src, "rb"))
    assert s.rpc_trainer_book_install() == {"started": True, "id": "std"}
    s._trainer_book._thread.join(30)
    assert books.installed(std)


def test_check1_c_a_cancel_while_the_download_connects_says_so_at_once(two, db, monkeypatch):
    """The C checker's finding 1: `books.download` sees a cancel only between chunks, so a Cancel while the connection
    was still opening went unseen, the connection failed up to 60 s later and the page showed an error; asked again
    meanwhile, nothing started though the answer said it had."""
    std, el, std_src = two
    books.book_path(std).unlink()
    books.set_active("el", relabelled=True)
    connecting, fail = threading.Event(), threading.Event()
    calls = []

    def opener(url, timeout):
        calls.append(url)
        if len(calls) == 1:              # the first download: stuck connecting, then the connection fails
            connecting.set()
            fail.wait(10)
            raise OSError("<urlopen error [Errno 60] Operation timed out>")
        return open(std_src, "rb")        # the second: the book
    monkeypatch.setattr(books, "_default_open", opener)
    events = []
    s = _bare(db, monkeypatch, events)
    assert s.rpc_trainer_book_install() == {"started": True, "id": "std"}
    first = s._trainer_book._thread
    assert connecting.wait(10)
    assert s.rpc_trainer_book_cancel() == {"cancelled": True}
    assert events[-1] == ("trainer_book_cancelled", {"id": "std"})            # at once, not when the connection gives up
    assert s.rpc_trainer_book_cancel() == {"cancelled": False}               # nothing left to cancel
    # asked again while the first is still connecting: a download of its own starts and lands
    assert s.rpc_trainer_book_install() == {"started": True, "id": "std"}
    assert s._trainer_book._thread is not first
    s._trainer_book._thread.join(30)
    assert books.installed(std) and len(calls) == 2
    fail.set()                           # the first one's connection fails now: not news after its cancel
    first.join(30)
    assert not [e for e in events if e[0] == "trainer_book_error"]
    assert books.installed(std) and not list(books.books_dir().glob("*.part"))
    assert books.active_state()["id"] == "el"                                  # Review's book untouched


def test_check1_c_a_part_left_by_a_closed_app_is_removed_at_start(two, db, monkeypatch):
    """The C checker's round 2: each download has its own part file, so one left by an app closed mid-download is
    never reused; the next start removes it (and nothing else in the books folder)."""
    std, el, std_src = two
    left = books.books_dir() / f"{books.book_path(std).name}.1a2b3c4d.part"
    left.write_bytes(b"x" * 1000)
    before = sorted(p.name for p in books.books_dir().iterdir() if p != left)
    assert books.remove_stale_parts() == [left.name]
    assert not left.exists()
    assert sorted(p.name for p in books.books_dir().iterdir()) == before


def test_check1_c_the_sidecars_start_removes_a_part_left_behind(two, monkeypatch, tmp_path):
    """The C checker's round 3: the removal is the sidecar's start's (`_boot`), before any download; this fails if
    `_boot` stops calling it."""
    std, el, std_src = two
    left = books.books_dir() / f"{books.book_path(std).name}.5e6f7a8b.part"
    left.write_bytes(b"x" * 1000)
    server = object.__new__(sidecar.Server)
    monkeypatch.setenv("ZUGZWANG_DB", str(tmp_path / "zz.db"))
    patch_sidecar(monkeypatch, sidecar, "InsightsRunner", lambda p: "insights")
    patch_sidecar(monkeypatch, sidecar, "find_stockfish", lambda: None)

    class NoEngine:
        error = None
        ready = threading.Event()

        def start(self, path):
            pass
    server._engine = NoEngine()
    import queue
    server._inbox = queue.Queue()
    server._boot()
    assert not left.exists()
    assert books.installed(std) and books.installed(el)          # the books themselves untouched
    server._db.close()

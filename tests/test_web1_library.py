"""WEB-1 D (WEB.md Y8): the library: Import a library (core/library.py, the app's rpc_library_import, the site's twin), the site's
files for Download and Delete (the worker's, measured in the browser: review/scratch/web1/d/), the service worker's list."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import chess
import pytest

from zugzwang.core import library
from zugzwang.core.database import Database
from tests.runs import mark_complete
from tests.sidecar_patch import patch_sidecar
from tests.test_sidecar_rpc import sidecar
from tests.test_web1_engine import web  # noqa: F401 — the fixture

PGN = '[Event "x"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 *'


def _fen() -> str:
    b = chess.Board()
    for s in ("e4", "e5", "Nf3", "Nc6"):
        b.push_san(s)
    return b.fen()


def _game(db, n: int, *, source="lichess", ext: str | None = "auto", played=None) -> int:
    return db.save_game(played_at=played or f"2026-11-{n:02d}T10:00:00+00:00", player_color="white", skill_level=0, result="*",
                        termination="", move_count=4, pgn=PGN.replace('"x"', f'"g{n}"'), final_fen=_fen(), source=source,
                        external_id=(f"li{n:06d}" if ext == "auto" else ext))


def _run(db, gid: int, *, engine="Stockfish", depth=14, complete=True, plies=4) -> int:
    rid = db.save_analysis_run(game_id=gid, engine_name=engine, depth=depth)
    for p in range(plies):
        db._conn.execute("INSERT INTO move_analyses (run_id, ply, fen_before, played_uci, pv_uci, classification) "
                         "VALUES (?, ?, ?, ?, ?, 'best')", (rid, p, chess.STARTING_FEN, "e2e4", "e2e4"))
    db._conn.commit()
    if complete:
        mark_complete(db, rid)
    return rid


def _item(db, *, game_id=None, game_key=None, ply=3, kind="find", puzzle_id=None, source="game") -> int:
    cur = db._conn.execute(
        "INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply, puzzle_id, created_at) "
        "VALUES (?, ?, 'fork', 'chance:fork', ?, 'e2e4', ?, ?, ?, ?, '2026-11-01T00:00:00+00:00')",
        (source, kind, chess.STARTING_FEN, game_id, game_key, ply, puzzle_id))
    db._conn.commit()
    return cur.lastrowid


def _attempt(db, item: int, at: str, correct=1) -> None:
    db._conn.execute("INSERT INTO practice_attempts (item_id, kind, source, at, answer_uci, correct) VALUES (?, 'find', 'game', ?, "
                     "'e2e4', ?)", (item, at, correct))
    db._conn.commit()


@pytest.fixture
def two(tmp_path):
    here = Database(tmp_path / "here" / "zugzwang.db")
    lib = Database(tmp_path / "lib" / "zugzwang.db")
    return here, lib


def _count(db, sql: str) -> int:
    return db._conn.execute(sql).fetchone()[0]


def test_new_games_their_standard_reviews_and_practice_come_in(two):
    here, lib = two
    g1, g2 = _game(lib, 1), _game(lib, 2)
    _run(lib, g1)
    _run(lib, g2, engine="Stockfish lite 18", depth=14)              # the site's lite engine: never standard
    _run(lib, g2, depth=18)                                         # Analyse again at 18: not standard
    _run(lib, g2, complete=False)                                   # a review left half way
    it = _item(lib, game_id=g1, game_key="li000001")
    _attempt(lib, it, "2026-11-02T10:00:00+00:00")
    _attempt(lib, it, "2026-11-03T10:00:00+00:00", correct=0)
    _item(lib, source="probe", kind="find", puzzle_id="00abc", ply=None)
    lib._conn.commit()
    out = library.import_library(here, str(lib.path))
    assert out == {"games": 2, "gamesHere": 0, "reviews": 1, "reviewsHere": 0, "practice": 2, "attempts": 2}
    runs = here._conn.execute("SELECT r.engine_name, r.depth, g.external_id, (SELECT COUNT(*) FROM move_analyses m "
                              "WHERE m.run_id = r.id) FROM analysis_runs r JOIN games g ON g.id = r.game_id").fetchall()
    assert [tuple(r) for r in runs] == [("Stockfish", 14, "li000001", 4)]
    item = here._conn.execute("SELECT i.game_id, g.external_id FROM practice_items i JOIN games g ON g.id = i.game_id").fetchone()
    assert item[1] == "li000001"
    assert library.summary(out) == "Added 2 games, 1 review and 2 Practice items."


def test_a_game_already_here_is_not_stored_twice_and_keeps_its_own_review(two):
    here, lib = two
    mine = _game(here, 1)
    _run(here, mine)
    _game(here, 2)                                                  # here, not reviewed
    for n in (1, 2, 3):
        _run(lib, _game(lib, n))
    out = library.import_library(here, str(lib.path))
    assert (out["games"], out["gamesHere"], out["reviews"], out["reviewsHere"]) == (1, 2, 2, 1)
    assert _count(here, "SELECT COUNT(*) FROM games") == 3
    assert _count(here, "SELECT COUNT(*) FROM analysis_runs") == 3      # its own, and the two it lacked
    assert library.summary(out) == "Added 1 game and 2 reviews (2 games were already here)."
    again = library.import_library(here, str(lib.path))             # twice: nothing more
    assert (again["games"], again["reviews"], again["gamesHere"]) == (0, 0, 3)
    assert library.summary(again) == "Nothing new: the 3 games were already here."
    assert library.summary({"games": 0, "gamesHere": 0, "reviews": 0, "practice": 0}) == "Nothing new: that library has no games."


def test_a_game_with_no_platform_id_is_matched_by_its_content_and_its_practice_key_follows(two):
    here, lib = two
    _game(here, 9, source="local", ext=None)                        # here first: the ids differ
    _game(lib, 5, source="local", ext=None)                         # a game only the library has
    lg = _game(lib, 9, source="local", ext=None)                    # the same game as here's
    new = _game(lib, 7, source="local", ext=None)
    _item(lib, game_id=new, game_key=f"local-{new}")
    _item(lib, game_id=lg, game_key=f"local-{lg}")
    out = library.import_library(here, str(lib.path))
    assert (out["games"], out["gamesHere"], out["practice"]) == (2, 1, 2)
    keys = {r[0]: r[1] for r in here._conn.execute("SELECT game_key, game_id FROM practice_items")}
    assert all(k == f"local-{gid}" for k, gid in keys.items())       # each key names its game's id here
    assert _count(here, "SELECT COUNT(*) FROM games") == 3


def test_a_practice_item_here_keeps_its_own_and_gains_the_attempts_it_lacks(two):
    here, lib = two
    g = _game(here, 1)
    mine = _item(here, game_id=g, game_key="li000001")
    _attempt(here, mine, "2026-11-02T10:00:00+00:00")
    lg = _game(lib, 1)
    theirs = _item(lib, game_id=lg, game_key="li000001")
    _attempt(lib, theirs, "2026-11-02T10:00:00+00:00")             # the same attempt (one database copied to another)
    _attempt(lib, theirs, "2026-11-05T10:00:00+00:00")
    out = library.import_library(here, str(lib.path))
    assert (out["practice"], out["attempts"]) == (0, 1)
    assert _count(here, f"SELECT COUNT(*) FROM practice_attempts WHERE item_id = {mine}") == 2


def test_a_file_that_is_not_a_library_is_refused_and_nothing_changes(two, tmp_path):
    here, _ = two
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database at all" * 100)
    with pytest.raises(library.LibraryError, match="not a Zugzwang library"):
        library.import_library(here, str(junk))
    other = tmp_path / "other.db"
    c = sqlite3.connect(other)
    c.execute("CREATE TABLE notes (x)")
    c.commit()
    c.close()
    with pytest.raises(library.LibraryError, match="not a Zugzwang library"):
        library.import_library(here, str(other))
    assert here._conn.execute("PRAGMA database_list").fetchall()[-1][1] != "lib"    # detached again


def test_an_older_library_without_newer_columns_still_comes_in(two, tmp_path):
    here, lib = two
    _run(lib, _game(lib, 1))
    lib.close()
    c = sqlite3.connect(lib.path)
    c.execute("ALTER TABLE games DROP COLUMN mine")                 # a column a later version added
    c.execute("ALTER TABLE move_analyses DROP COLUMN declined_json")
    c.commit()
    c.close()
    out = library.import_library(here, str(lib.path))
    assert (out["games"], out["reviews"]) == (1, 1)
    assert here._conn.execute("SELECT mine FROM games").fetchone()[0] in (1, None)


def test_a_failure_part_way_stores_nothing(two, monkeypatch):
    here, lib = two
    for n in (1, 2):
        _run(lib, _game(lib, n))
    real = library._shared

    def broken(conn, table, **kw):
        if table == "move_analyses":
            raise RuntimeError("disk full")
        return real(conn, table, **kw)
    monkeypatch.setattr(library, "_shared", broken)
    with pytest.raises(RuntimeError):
        library.import_library(here, str(lib.path))
    assert _count(here, "SELECT COUNT(*) FROM games") == 0


# ── the app's rpc_library_import ──

@pytest.fixture
def server(tmp_path, monkeypatch):
    sent = []
    patch_sidecar(monkeypatch, sidecar, "_emit", lambda ev, data=None: sent.append(("event", ev, data)))
    from features import common
    monkeypatch.setattr(common, "_reply", lambda rid, out: sent.append(("reply", rid, out)))
    monkeypatch.setattr(common, "_reply_exception", lambda rid, exc: sent.append(("error", rid, str(exc))))
    monkeypatch.setattr(common, "_emit", lambda ev, data=None: sent.append(("event", ev, data)))
    monkeypatch.setattr("threading.Thread.start", lambda self: self.run())        # the copy and backup, here
    srv = sidecar.Server.__new__(sidecar.Server)
    srv._db_path = tmp_path / "data" / "zugzwang.db"
    srv._db = Database(srv._db_path)
    calls = []
    srv.post_call = lambda fn: (calls.append(fn), fn())
    srv._start_facts_refill = lambda: sent.append(("start", "facts", None))
    srv._start_coach_refill = lambda: sent.append(("start", "coach", None))
    srv.sent = sent
    return srv


def test_the_app_backs_up_copies_and_merges_on_its_own_thread(server, tmp_path):
    lib = Database(tmp_path / "elsewhere" / "zugzwang-library-2026-12-12.db")
    _run(lib, _game(lib, 1))
    lib.close()
    before = lib.path.read_bytes()
    server.rpc_library_import(7, str(lib.path))
    reply = next(s for s in server.sent if s[0] == "reply")
    assert reply[1] == 7 and reply[2]["games"] == 1 and reply[2]["reviews"] == 1
    assert reply[2]["sentence"] == "Added 1 game and 1 review."
    assert ("event", "library_imported", {k: v for k, v in reply[2].items() if k != "sentence"}) in server.sent
    assert ("start", "coach", None) in server.sent and ("start", "facts", None) in server.sent
    backups = list((server._db_path.parent / "backups").glob("*-app-import.db"))
    assert len(backups) == 1                                        # this database, before
    assert lib.path.read_bytes() == before                          # the chosen file untouched
    assert not list(server._db_path.parent.glob("library-*"))      # its copy removed


def test_the_app_refuses_its_own_database_and_a_missing_file(server, tmp_path):
    server.rpc_library_import(1, str(server._db_path))
    server.rpc_library_import(2, str(tmp_path / "gone.db"))
    errors = [s for s in server.sent if s[0] == "error"]
    assert [e[1] for e in errors] == [1, 2]
    assert "the library this app is using" in errors[0][2] and "not there" in errors[1][2]


# ── the site's twin ──

def test_the_site_merges_the_file_the_page_put_in_and_removes_it(web, tmp_path, monkeypatch):
    import sys
    import types
    gone = []
    monkeypatch.setitem(sys.modules, "js", types.SimpleNamespace(zugzwangSqlPool=types.SimpleNamespace(unlink=gone.append)))
    srv = web.build()
    srv.take_output()
    lib = Database(tmp_path / "put" / "library-import.db")
    _run(lib, _game(lib, 1))
    _game(lib, 2)
    lib.close()
    srv.handle(json.dumps({"id": 5, "method": "library_import", "params": {"path": str(lib.path)}}))
    out = [json.loads(x) for x in srv.take_output()]
    reply = next(o for o in out if o.get("id") == 5)
    assert reply["result"]["games"] == 2 and reply["result"]["reviews"] == 1
    assert any(o.get("event") == "library_imported" for o in out)
    assert gone and gone[0].endswith("library-import.db")
    assert srv.library_flush().endswith("zugzwang.db")


def test_the_site_lets_go_of_everything_before_it_is_deleted(web):
    srv = web.build()
    srv.take_output()
    srv.library_close()
    assert srv._db is None and srv._tasks == [] and not srv._jobs


# ── installable: the service worker's files ──

def test_the_service_worker_lists_the_sites_own_files_and_its_version_follows_them(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("site_sw", Path(__file__).resolve().parents[1] / "tools" / "web1" / "site_sw.py")
    sw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sw)
    pub = tmp_path / "public"
    for rel in ("index.html", "assets/index-abc.js", "download/index.html", "core.worker.js", "pyodide/pyodide.mjs", "py/app.zip",
                "engine/stockfish-18-lite-single.wasm", "engine/stockfish-18-single.part-0.wasm",
                "engine/stockfish-18-single.parts.json", "data/book/0.bin", "dev.html", "_headers"):
        (pub / rel).parent.mkdir(parents=True, exist_ok=True)
        (pub / rel).write_text(rel)
    a = sw.build(pub)
    text = (pub / "sw.js").read_text()
    pre = json.loads(text.split("const PRECACHE = ", 1)[1].split("\n", 1)[0])
    assert "__VERSION__" not in text and "__PRECACHE__" not in text and f"'zugzwang-site-' + VERSION" in text
    assert set(pre) == {"index.html", "assets/index-abc.js", "download/index.html", "core.worker.js", "pyodide/pyodide.mjs", "py/app.zip",
                        "engine/stockfish-18-lite-single.wasm", "manifest.webmanifest", "icons/icon-192.png",
                        "icons/icon-512.png", "./", "download/"}
    man = json.loads((pub / "manifest.webmanifest").read_text())
    assert man["start_url"] == "./" and {i["sizes"] for i in man["icons"]} == {"192x192", "512x512"}
    assert sw.build(pub)["version"] == a["version"]
    (pub / "core.worker.js").write_text("changed")
    assert sw.build(pub)["version"] != a["version"]


def test_the_app_and_the_plain_pages_go_at_the_sites_root(tmp_path):
    """WEB-1 F (WEB.md Y12): build_web.install_site puts the app's build at the root and the pages beside it; the old app/ goes."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_web", Path(__file__).resolve().parents[1] / "tools" / "web0" / "build_web.py")
    bw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bw)
    pub, app, pages = tmp_path / "public", tmp_path / "app-build", tmp_path / "pages"
    for root, rel in ((pub, "app/index.html"), (pub, "assets/index-old.js"), (app, "index.html"), (app, "assets/index-new.js"),
                      (pages, "download/index.html"), (pages, "faq/index.html"), (pages, "img/review.webp")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(rel)
    got = bw.install_site(pub, app, pages)
    assert got == {"app": 2, "pages": 3}
    assert sorted(p.relative_to(pub).as_posix() for p in pub.rglob("*") if p.is_file()) == [
        "assets/index-new.js", "download/index.html", "faq/index.html", "img/review.webp", "index.html"]
    import pytest
    with pytest.raises(SystemExit):
        bw.install_site(pub, tmp_path / "none", pages)


def test_the_plain_pages_link_to_the_app_and_each_other():
    pages = Path(__file__).resolve().parents[1] / "desktop" / "web" / "pages"
    for page in ("download/index.html", "faq/index.html"):
        text = (pages / page).read_text()
        for link in ('href="../"', 'href="../download/"', 'href="../faq/"', 'href="../site.css"'):
            assert link in text, (page, link)
        for img in __import__("re").findall(r'src="\.\./(img/[^"]+)"', text):
            assert (pages / img).is_file(), img

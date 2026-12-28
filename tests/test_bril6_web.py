"""BRIL-6 E1 (BRILLIANT.md "BRIL-6", R10): the website brings the reviews this browser keeps to the classifier's version, in steps: a library at
version 14 or 15 opened by the new build ends as the desktop's relabel leaves it; interrupted, it goes on at the next start; it waits for a
review and for the engine's holder, writes one review in one transaction, and a failure leaves the old labels and the site working.
Fake network and no engine."""
from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import chess
import pytest

from tests.test_bril6 import BEST, PGN as RETI_PGN, Engine as RetiEngine, review
from tests.test_web1_engine import FULL_SHA256, FakeBridge, FakeUci, _game, web  # noqa: F401 (the fixture)
from tests.test_web1_runners import FakeNet
from zugzwang.core import patterns, relabel
from zugzwang.core.classification import CLASSIFIER_VERSION
from zugzwang.core.database import Database
from zugzwang.web import net

LABELS = "SELECT r.id, r.classifier_version, r.payload_json, r.white_accuracy, r.black_accuracy, m.ply, m.classification, m.score_after_cp, " \
         "m.score_after_mate, m.hard_only_move FROM analysis_runs r JOIN move_analyses m ON m.run_id = r.id ORDER BY r.id, m.ply"


def rows(path: Path, sql: str = LABELS) -> list[tuple]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return [tuple(r) for r in con.execute(sql)]
    finally:
        con.close()


def library(path: Path, version: int, n: int = 3, column: bool = True) -> None:
    """A browser's library of *n* reviews of Reti's game as an older build left them: 9. Qd8+ "excellent", their stored searches there."""
    db = Database(path)
    for _ in range(n):
        run = review(db, RetiEngine())
        patterns.write_facts_for_run(db, run)
    db._conn.execute("UPDATE move_analyses SET classification='excellent' WHERE ply=0")
    db._conn.execute("UPDATE analysis_runs SET classifier_version=?", (version,))
    db._conn.execute("UPDATE pattern_facts SET classifier_version=?", (version,))
    db._conn.commit()
    if not column:
        db._conn.execute("ALTER TABLE move_analyses DROP COLUMN deep_json")
        db._conn.commit()
    db.close()


@pytest.fixture
def site(web, tmp_path, monkeypatch):                # noqa: F811
    monkeypatch.setattr(net, "backend", FakeNet({}))
    return web, tmp_path / "zugzwang.db"


def drive(srv, limit: int = 5000) -> int:
    for n in range(limit):
        if not srv.step():
            return n
    raise AssertionError("the server never went idle")


@pytest.mark.parametrize("version", [14, 15])
@pytest.mark.parametrize("column", [True, False])
def test_an_older_library_ends_as_the_desktops_relabel_leaves_it(site, tmp_path, version, column):
    web, path = site                                # noqa: F811
    library(path, version, column=column)
    desk = tmp_path / "desk.db"
    shutil.copy(path, desk)
    Database(desk).close()                          # the column comes with the app's own opening
    relabel.relabel_stale(desk)

    srv = web.build()
    assert srv.busy() or srv._tasks                 # the task is there, the site up at once
    assert [t["name"] for t in srv._tasks] == ["relabel"]
    drive(srv)
    srv.library_flush()
    got = rows(path)
    assert got == rows(desk) and {r[1] for r in got} == {CLASSIFIER_VERSION}
    assert [r[6] for r in got if r[5] == 0] == ["brilliant" if column else "excellent"] * 3     # no stored searches: 15's label
    assert not any(json.loads(x).get("event") == "relabel_error" for x in srv.take_output())
    assert srv._relabelling is False


@pytest.mark.parametrize("old, new", [("excellent", "best"), ("excellent", "mistake"), ("book", "brilliant")])
def test_the_facts_are_what_a_fresh_computation_gives(tmp_path, monkeypatch, old, new):
    """Ply 1 follows an error and missed it, so P4 names it with its label: carried over with the new one, or, when an error or book label
    changed, left for `relabel_reviews` to compute."""
    library(tmp_path / "a.db", 15, n=1)
    db = Database(tmp_path / "a.db")
    db._conn.execute("UPDATE move_analyses SET classification='blunder' WHERE ply=0")
    db._conn.execute("UPDATE move_analyses SET classification=?, best_uci='a7a6' WHERE ply=1", (old,))
    db._conn.commit()
    patterns.write_facts_for_run(db, 1)
    db._conn.execute("UPDATE pattern_facts SET classifier_version=15")
    db._conn.commit()
    from dataclasses import replace
    plies = db.load_move_analyses(1)
    monkeypatch.setattr(relabel, "_labels", lambda _h, _p: iter([replace(m, classification=new) if m.ply == 1 else m for m in plies]))
    assert [x for x in relabel.relabel_run_steps(db._conn, 1) if x is not None] == [1]
    version, js = db._conn.execute("SELECT classifier_version, facts_json FROM pattern_facts").fetchone()
    if new == "best":
        assert version == CLASSIFIER_VERSION and json.loads(js) == patterns.facts_for_run(db, 1)[0]
        assert [m[2] for m in json.loads(js)["p4"]["black"]["missed"]] == ["best"]
    else:
        assert version == 15
    db.close()


def test_the_facts_come_with_the_labels(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    before = rows(path, "SELECT facts_json FROM pattern_facts")
    srv = web.build()
    drive(srv)
    assert srv._db._conn.execute("SELECT classifier_version FROM pattern_facts").fetchall()[0][0] == CLASSIFIER_VERSION
    carried = json.loads(srv._db._conn.execute("SELECT facts_json FROM pattern_facts").fetchone()[0])
    assert carried == patterns.facts_for_run(srv._db, 1)[0] and before       # as computed afresh


def test_a_closed_tab_goes_on_where_it_stopped(site):
    web, path = site                                # noqa: F811
    library(path, 15)
    srv = web.build()
    while True:                                     # until one review is written
        srv.step()
        left = relabel.stale_run_ids(srv._db._conn)
        if len(left) < 3:
            break
    assert left == [1, 2]                           # the newest first, each whole
    srv.step()                                      # part of the next one's labels, nothing of it written
    srv.library_close()
    assert [r[1] for r in rows(path, "SELECT id, classifier_version FROM analysis_runs ORDER BY id")] == [15, 15, CLASSIFIER_VERSION]
    assert [r[6] for r in rows(path) if r[5] == 0] == ["excellent", "excellent", "brilliant"]
    srv = web.build()
    drive(srv)
    assert relabel.stale_run_ids(srv._db._conn) == []


def test_requests_are_answered_between_two_moves_and_nothing_starts_before_the_pause(site, monkeypatch):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    srv = web.build()
    seen = []
    real = relabel.write_labels
    monkeypatch.setattr(relabel, "write_labels", lambda *a: (seen.append(len(asked)), real(*a))[1])
    asked = []
    assert net.backend.started == []                # not a step yet: the first screen's requests go first
    srv.step()
    assert net.backend.started == ["sleep 5000"]
    srv.take_output()
    srv.handle(json.dumps({"id": 7, "method": "web_has_games", "params": {}}))
    assert any(json.loads(x).get("id") == 7 for x in srv.take_output())
    assert relabel.stale_run_ids(srv._db._conn) == [1]
    while relabel.stale_run_ids(srv._db._conn):     # a request after every step: each answered at once, none waits for the review's end
        srv.step()
        asked.append(len(asked))
        srv.handle(json.dumps({"id": 100 + asked[-1], "method": "web_has_games", "params": {}}))
        assert any(json.loads(x).get("id") == 100 + asked[-1] for x in srv.take_output())
    assert seen and seen[0] >= 3                    # its three moves labelled in steps of their own before the one write


def test_it_waits_while_a_review_runs_or_the_engine_is_held(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, FakeBridge(fake, slow=1), "full", "worker", FULL_SHA256)
    srv._engine_held = True
    for _ in range(50):
        srv.step()
    assert relabel.stale_run_ids(srv._db._conn) == [1] and not srv.busy()
    srv._engine_held = False
    srv.rpc_analyze_game(_game(srv))
    while srv._jobs:
        srv.step()
        assert relabel.stale_run_ids(srv._db._conn) == [1] or not srv._jobs
    drive(srv)
    assert relabel.stale_run_ids(srv._db._conn) == []


def test_a_review_waiting_for_the_engines_download_does_not_stop_it(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    srv = web.build()
    assert srv.rpc_analyze_game(_game(srv))["waitingForEngine"] is True
    drive(srv)
    assert 1 not in relabel.stale_run_ids(srv._db._conn)


def test_a_full_disk_leaves_the_old_labels_and_the_site_working(site, monkeypatch):
    web, path = site                                # noqa: F811
    library(path, 15)
    srv = web.build()

    def full(*_a):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(relabel, "write_labels", full)
    srv.take_output()
    drive(srv)
    assert srv.take_output() == []                  # nothing said
    assert not srv._db._conn.in_transaction and len(relabel.stale_run_ids(srv._db._conn)) == 3
    assert [r[6] for r in rows(path) if r[5] == 0] == ["excellent"] * 3
    srv.handle(json.dumps({"id": 8, "method": "web_has_games", "params": {}}))
    assert any(json.loads(x).get("id") == 8 and "result" in json.loads(x) for x in srv.take_output())


def test_a_write_that_fails_part_way_leaves_nothing_of_the_review(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    before = rows(path)
    srv = web.build()
    srv._db._conn.execute("CREATE TEMP TRIGGER full BEFORE UPDATE OF classifier_version ON analysis_runs "
                          "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END")        # the labels are written by then, the stamp fails
    srv.take_output()
    drive(srv)
    assert srv.take_output() == [] and not srv._db._conn.in_transaction
    srv.library_flush()
    assert rows(path) == before


def test_a_library_imported_while_it_runs_is_relabelled_too(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    srv = web.build()
    for _ in range(4):
        srv.step()
    assert srv._relabelling is True
    run = review(srv._db, RetiEngine())
    srv._db._conn.execute("UPDATE analysis_runs SET classifier_version=14 WHERE id=?", (run,))
    srv._db._conn.commit()
    srv._after_library_import({"reviews": 0})
    assert [t["name"] for t in srv._tasks].count("relabel") == 1
    drive(srv)
    assert relabel.stale_run_ids(srv._db._conn) == []


def test_facts_an_error_label_made_stale_are_computed_on_the_site(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    con = sqlite3.connect(path)
    con.execute("UPDATE move_analyses SET classification='inaccuracy' WHERE ply=0")
    con.commit()
    con.close()
    srv = web.build()
    drive(srv)
    got = srv._db._conn.execute("SELECT classifier_version, facts_json FROM pattern_facts").fetchall()
    assert [r[0] for r in got] == [CLASSIFIER_VERSION] and json.loads(got[0][1]) == patterns.facts_for_run(srv._db, 1)[0]


def test_a_library_imported_while_the_facts_are_computed_is_relabelled_too(site):
    web, path = site                                # noqa: F811
    library(path, CLASSIFIER_VERSION, n=1)
    con = sqlite3.connect(path)
    con.execute("UPDATE pattern_facts SET classifier_version=15")
    con.commit()
    con.close()
    srv = web.build()
    while srv._db._conn.execute("SELECT classifier_version FROM pattern_facts").fetchone()[0] == 15:
        srv.step()
    assert srv._relabelling is True                 # the facts are written, the task not yet at its end
    run = review(srv._db, RetiEngine())
    srv._db._conn.execute("UPDATE analysis_runs SET classifier_version=14 WHERE id=?", (run,))
    srv._db._conn.commit()
    srv._after_library_import({"reviews": 0})
    drive(srv)
    assert relabel.stale_run_ids(srv._db._conn) == [] and srv._relabelling is False


def test_everything_deleted_while_it_runs_leaves_no_task(site):
    web, path = site                                # noqa: F811
    library(path, 15)
    srv = web.build()
    for _ in range(4):
        srv.step()
    srv._after_library_import({"reviews": 0})       # another pass asked for
    srv.library_close()
    assert srv._tasks == [] and srv._relabelling is False and not srv.busy()


def test_a_tab_closed_between_the_labels_and_the_facts_computes_them_at_the_next_start(site):
    web, path = site                                # noqa: F811
    library(path, 15, n=1)
    con = sqlite3.connect(path)
    con.execute("UPDATE move_analyses SET classification='inaccuracy' WHERE ply=0")
    con.commit()
    con.close()
    srv = web.build()
    while relabel.stale_run_ids(srv._db._conn):
        srv.step()
    assert srv._db._conn.execute("SELECT classifier_version FROM pattern_facts").fetchone()[0] == 15
    srv.library_close()
    srv = web.build()
    assert [t["name"] for t in srv._tasks] == ["relabel"]
    drive(srv)
    assert srv._db._conn.execute("SELECT classifier_version FROM pattern_facts").fetchone()[0] == CLASSIFIER_VERSION


def test_a_review_replaced_or_changed_meanwhile_is_left(tmp_path):
    library(tmp_path / "a.db", 15, n=1)
    db = Database(tmp_path / "a.db")
    steps = relabel.relabel_run_steps(db._conn, 1)
    next(steps)
    db._conn.execute("UPDATE move_analyses SET is_book=1 WHERE ply=1")
    db._conn.commit()
    assert [x for x in steps if x is not None] == [] and relabel.stale_run_ids(db._conn) == [1]
    steps = relabel.relabel_run_steps(db._conn, 1)
    next(steps)
    db._conn.execute("DELETE FROM analysis_runs")
    db._conn.commit()
    assert [x for x in steps if x is not None] == []
    assert list(relabel.relabel_run_steps(db._conn, 1)) == []
    db.close()


def test_facts_are_not_carried_over_an_error_label(tmp_path):
    library(tmp_path / "a.db", 15, n=1)
    db = Database(tmp_path / "a.db")
    db._conn.execute("UPDATE move_analyses SET classification='inaccuracy' WHERE ply=0")
    db._conn.commit()
    assert [x for x in relabel.relabel_run_steps(db._conn, 1) if x is not None] == [1]
    assert db._conn.execute("SELECT classifier_version FROM pattern_facts").fetchone()[0] == 15       # counts no longer until computed
    db.close()


def test_a_library_at_this_version_starts_nothing(site):
    web, path = site                                # noqa: F811
    library(path, CLASSIFIER_VERSION)
    assert web.build()._tasks == []


def test_an_imported_librarys_older_reviews_are_relabelled(site):
    web, _path = site                               # noqa: F811
    srv = web.build()
    assert srv._tasks == []
    review(srv._db, RetiEngine())
    srv._db._conn.execute("UPDATE analysis_runs SET classifier_version=14")
    srv._db._conn.commit()
    srv._after_library_import({"reviews": 0})
    drive(srv)
    assert relabel.stale_run_ids(srv._db._conn) == [] and RETI_PGN and BEST and chess

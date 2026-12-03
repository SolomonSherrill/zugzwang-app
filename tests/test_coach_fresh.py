"""FIX-B11 B (owner, 2026-11-29 23:48; COACH.md "FIX-B11"): the coach's null searches reproducible, its rows fresh (W32).
Constructed positions only, no owner data."""
import threading
import types
from dataclasses import fields
from tests.sidecar_patch import patch_sidecar

import pytest

import sidecar.main as sidecar
from zugzwang.core import coach as CO
from zugzwang.core.database import SCHEMA_VERSION, Database, MoveAnalysis
from zugzwang.core.themes import THEMES_VERSION

from tests.test_coach_sidecar import _store


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "f.db")


def _runner(log):
    runner = object.__new__(sidecar.AnalysisRunner)
    runner._engine = types.SimpleNamespace(
        analyse=lambda board, limit, game=None: log.append((board.fen(), game)) or {"pv": []})
    return runner


def test_the_migration_adds_the_two_columns(db, tmp_path):
    assert "inputs_fp" in {r[1] for r in db._conn.execute("PRAGMA table_info(coach_moments)")}
    assert "declined_json" in {r[1] for r in db._conn.execute("PRAGMA table_info(move_analyses)")}
    db.close()
    again = Database(tmp_path / "f.db")                   # re-runs
    assert again._conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == str(SCHEMA_VERSION)
    assert SCHEMA_VERSION >= 28                           # v28 is FIX-B11's; later migrations raise it (OPEN-2: 29)


def test_one_game_identity_per_run(db):
    _, run1 = _store(db)
    _, run2 = _store(db)
    log = []
    runner = _runner(log)
    runner._coach_row(db, run1)
    n1 = len(log)
    runner._coach_row(db, run2)
    games1 = {id(g) for _, g in log[:n1]}
    games2 = {id(g) for _, g in log[n1:]}
    assert n1 >= 2 and len(log) > n1
    assert all(g is not None for _, g in log)             # python-chess sends ucinewgame for a new identity
    assert len(games1) == 1 and len(games2) == 1          # one per run: one ucinewgame, before its first search
    assert log[0][1] is not log[n1][1]                    # a new one for the next run


def test_the_row_carries_the_fingerprint_and_a_changed_input_lists_the_run(db):
    _, run = _store(db)
    row = _runner([])._coach_row(db, run)
    assert len(row) == 6 and row[5] == db.coach_input_fingerprints([run])[run]
    db.save_coach_moments([row])
    assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION) == []
    # a classifier relabel that changes only a label: the coach reads no label, so the run stays
    db._conn.execute("UPDATE move_analyses SET classification = 'excellent' WHERE run_id = ? AND ply = 0", (run,))
    assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION) == []
    # each input the coach reads lists the run once changed
    for sql in ("UPDATE move_analyses SET is_book = 1 WHERE run_id = ? AND ply = 0",
                "UPDATE move_analyses SET score_after_cp = score_after_cp + 1 WHERE run_id = ? AND ply = 1",
                "UPDATE move_analyses SET score_before_cp = score_before_cp + 1 WHERE run_id = ? AND ply = 2",
                "UPDATE move_analyses SET best_uci = 'e1e2' WHERE run_id = ? AND ply = 0",
                "UPDATE move_analyses SET pv_uci = 'e1e2' WHERE run_id = ? AND ply = 0",
                "UPDATE move_analyses SET lines_json = '[]' WHERE run_id = ? AND ply = 2",
                "UPDATE analysis_runs SET final_lines_json = '[]' WHERE id = ?"):
        before = db._conn.execute("SELECT * FROM move_analyses WHERE run_id = ?", (run,)).fetchall()
        final = db._conn.execute("SELECT final_lines_json FROM analysis_runs WHERE id = ?", (run,)).fetchone()[0]
        db._conn.execute(sql, (run,))
        assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION) == [run], sql
        assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION, inputs=False) == [], sql
        db._conn.execute("DELETE FROM move_analyses WHERE run_id = ?", (run,))
        db._conn.executemany(f"INSERT INTO move_analyses VALUES ({','.join('?' * len(before[0]))})", before)
        db._conn.execute("UPDATE analysis_runs SET final_lines_json = ? WHERE id = ?", (final, run))
        assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION) == [], sql


def test_a_row_with_no_fingerprint_is_computed_again(db):
    _, run = _store(db)
    db.save_coach_moments([(run, CO.COACH_VERSION, THEMES_VERSION, "[]")])
    assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION) == [run]
    assert db.runs_without_coach_moments(CO.COACH_VERSION, THEMES_VERSION, inputs=False) == []


class _Spy:
    """A ply that records every attribute the coach reads."""

    def __init__(self, ma, seen):
        object.__setattr__(self, "_ma", ma)
        object.__setattr__(self, "_seen", seen)

    def __getattr__(self, name):
        self._seen.add(name)
        return getattr(self._ma, name)


def test_the_fingerprint_covers_everything_the_coach_reads(db):
    _, run = _store(db)
    seen: set[str] = set()
    plies = [_Spy(m, seen) for m in db.load_move_analyses(run)]
    for null in (None, {0: ["d7c6"], 2: ["d7c6"]}):
        CO.moments_for_run(plies, [], "white", null)
        CO.moments_for_run(plies, [], "black", null)
    for i in range(len(plies)):
        CO.needs_null_search(plies, i)
    assert seen, "the coach read the plies"
    cols = {"lines" if c == "lines_json" else c for c in Database.COACH_INPUT_COLUMNS}
    assert seen <= cols, f"read but not fingerprinted: {sorted(seen - cols)}"
    assert "classification" not in cols
    assert {f.name for f in fields(MoveAnalysis)} >= cols


def _bare_server(db, tmp_path, monkeypatch):
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: None)
    srv = object.__new__(sidecar.Server)
    srv._db, srv._db_path = db, tmp_path / "f.db"
    srv._coach = None
    srv._coach_refill_running = False
    srv._coach_again = False
    srv.post_call = lambda fn: fn()
    return srv


def test_the_scan_runs_off_the_app_thread_and_lists_a_stale_run(db, tmp_path, monkeypatch):
    _, run = _store(db)
    db.save_coach_moments([_runner([])._coach_row(db, run)])
    db._conn.execute("UPDATE move_analyses SET is_book = 1 WHERE run_id = ? AND ply = 0", (run,))
    db._conn.commit()
    srv = _bare_server(db, tmp_path, monkeypatch)
    threads, asked = [], []
    monkeypatch.setattr(sidecar.Server, "_coach_scanned",
                        lambda self, todo: (threads.append(threading.current_thread().name), asked.append(todo)))
    srv._start_coach_refill()
    srv._coach_scan_thread.join(10)
    assert asked == [[run]] and threads == ["coach-scan"]
    assert srv._coach_refill_running                      # until the list is handled
    srv._start_coach_refill()                             # asked again meanwhile: once more after
    assert srv._coach_again


def test_a_relabel_and_a_book_switch_start_the_coach_refill(db, tmp_path, monkeypatch):
    srv = _bare_server(db, tmp_path, monkeypatch)
    started = []
    monkeypatch.setattr(sidecar.Server, "_start_coach_refill", lambda self: started.append("coach"))
    monkeypatch.setattr(sidecar.Server, "_start_facts_refill", lambda self: None)
    monkeypatch.setattr(sidecar.Server, "_start_brilliant_backfill", lambda self: None)
    monkeypatch.setattr(sidecar.Server, "_resume_book_switch", lambda self: None)
    monkeypatch.setattr(sidecar.Server, "_try_default_switch", lambda self: None)
    srv._after_relabel()
    assert started == ["coach"]
    monkeypatch.setattr(sidecar.Server, "_refill_dirty_facts", lambda self: None)
    monkeypatch.setattr(sidecar.Server, "_load_trainer_book", lambda self: None)
    patch_sidecar(monkeypatch, sidecar, "OpeningsBook", lambda: None)
    srv._openings = srv._trainer_openings = None
    srv._trainer_path = None
    srv._facts_dirty = set()
    srv._book_switched({"relabelledRuns": [1]})
    assert started == ["coach", "coach"]

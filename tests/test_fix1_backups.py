"""FIX-1 E4 (APPROVED 2026-12-02): the app's own backups, in temporary folders only (core/backups.py,
sidecar/features/backups.py)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

import pytest

import sidecar.main as sidecar
from tests.sidecar_patch import patch_sidecar
from zugzwang.core import backups as B
from zugzwang.core.database import Database


def _db(tmp_path: Path, games: int = 2) -> Path:
    p = tmp_path / "data" / "zugzwang.db"
    db = Database(p)
    for i in range(games):
        db._conn.execute(
            "INSERT INTO games (played_at, player_color, skill_level, result, termination, move_count, pgn, final_fen,"
            " source) VALUES (?,?,?,?,?,?,?,?,?)",
            ("2026-12-01", "white", 0, "*", "none", 1, f"[Event \"t{i}\"]\n\n1. e4 *", "8/8/8/8/8/8/8/8 w - - 0 1", "local"))
    db._conn.commit()
    db.close()
    return p


def _games(p: Path) -> int:
    con = sqlite3.connect(p)
    try:
        return con.execute("SELECT COUNT(*) FROM games").fetchone()[0]
    finally:
        con.close()


def _touch(d: Path, name: str) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    f = d / name
    f.write_bytes(b"x")
    return f


def test_a_backup_is_a_verified_copy_named_by_its_kind(tmp_path):
    p = _db(tmp_path)
    b = B.back_up(p, "manual")
    assert b.app and b.kind == "manual" and b.path.parent == p.parent / "backups"
    assert b.path.name.startswith("zugzwang-") and b.path.name.endswith("-app-manual.db")
    assert _games(b.path) == 2
    with pytest.raises(ValueError):
        B.back_up(p, "nightly")


def test_only_the_apps_own_past_keep_are_removed(tmp_path):
    p = _db(tmp_path)
    d = B.backup_dir(p)
    theirs = [_touch(d, "zugzwang-20250101-000000.db"),                 # scripts/backup-db.sh's
              _touch(d, "zugzwang-20250101-000001-relabel-v8.db"),     # a relabel's
              _touch(d, "notes.txt")]
    old = [_touch(d, f"zugzwang-2025010{i}-000000-app-weekly.db") for i in range(1, 6)]
    B.back_up(p, "manual")
    mine = [b for b in B.list_backups(p) if b.app]
    assert len(mine) == B.KEEP == 3
    assert mine[0].kind == "manual"
    assert all(f.exists() for f in theirs)
    assert [f.exists() for f in old] == [False, False, False, True, True]


def test_weekly_is_due_after_a_week_of_the_apps_own(tmp_path):
    p = _db(tmp_path)
    assert B.weekly_due(p)                                           # none yet
    _touch(B.backup_dir(p), "zugzwang-20261201-120000.db")           # not the app's: still due
    assert B.weekly_due(p, now=datetime(2026, 12, 2))
    _touch(B.backup_dir(p), "zugzwang-20261201-120000-app-update.db")
    assert not B.weekly_due(p, now=datetime(2026, 12, 2))
    assert not B.weekly_due(p, now=datetime(2026, 12, 8, 11, 59))
    assert B.weekly_due(p, now=datetime(2026, 12, 8, 12, 0))


def test_restore_backs_up_first_then_puts_the_chosen_one_in_place_at_the_next_start(tmp_path):
    p = _db(tmp_path, games=2)
    chosen = B.back_up(p, "manual")
    con = sqlite3.connect(p)
    con.execute("DELETE FROM games")
    con.commit()
    con.close()
    assert _games(p) == 0
    Path(str(p) + "-wal").write_bytes(b"stale log")                  # an old log must not be replayed onto the copy
    before = B.request_restore(p, chosen.path.name)
    assert before.kind == "restore" and _games(before.path) == 0     # the current database, backed up first
    assert _games(p) == 0                                            # nothing swapped while the backend runs
    out = B.apply_pending_restore(p)
    assert out["ok"] and out["file"] == chosen.path.name and out["before"] == before.path.name
    assert _games(p) == 2 and not Path(str(p) + "-wal").exists()
    assert B.apply_pending_restore(p) is None                        # once
    assert B.status(p)["lastRestore"]["ok"] is True
    Database(p).close()                                              # the restored file opens (and migrates) as the app's


def test_restore_never_removes_the_backup_it_was_asked_for(tmp_path):
    p = _db(tmp_path)
    d = B.backup_dir(p)
    chosen = B.back_up(p, "weekly")
    chosen.path.rename(d / "zugzwang-20250101-000000-app-weekly.db")   # the oldest of the app's own
    for k in ("manual", "manual"):
        B.back_up(p, k)
    B.request_restore(p, "zugzwang-20250101-000000-app-weekly.db")
    assert (d / "zugzwang-20250101-000000-app-weekly.db").exists()


def test_restore_refuses_a_name_outside_the_folder_and_a_broken_file(tmp_path):
    p = _db(tmp_path)
    for bad in ("../zugzwang.db", "zugzwang.db", "nope.db"):
        with pytest.raises(ValueError):
            B.request_restore(p, bad)
    broken = _touch(B.backup_dir(p), "zugzwang-20250101-000000-app-manual.db")
    broken.write_bytes(b"not a database" * 100)
    with pytest.raises(Exception):
        B.request_restore(p, broken.name)
    assert not (B.backup_dir(p) / B.PENDING).exists()
    # a request whose file broke after it was made leaves the database as it was, and says why
    good = B.back_up(p, "manual")
    B.request_restore(p, good.path.name)
    good.path.write_bytes(b"broken since")
    out = B.apply_pending_restore(p)
    assert out["ok"] is False and out["error"] and _games(p) == 2


def test_the_rpcs_answer_from_their_thread(tmp_path, monkeypatch):
    p = _db(tmp_path)
    sent = []
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: sent.append(obj))
    srv = object.__new__(sidecar.Server)
    srv._db_path = p
    st = srv.rpc_backup_status()
    assert st["last"] is None and st["keep"] == 3 and st["backups"] == []
    before = set(threading.enumerate())
    srv.rpc_backup_now(7, kind="update")
    srv.rpc_backup_now(8, kind="weekly")                            # not the app's to ask for
    for t in set(threading.enumerate()) - before:
        t.join(10)
    r7 = next(o for o in sent if o.get("id") == 7)["result"]
    assert r7["backup"]["kind"] == "update" and r7["last"]["file"] == r7["backup"]["file"]
    assert "unknown backup kind" in str(next(o for o in sent if o.get("id") == 8)["error"])
    before = set(threading.enumerate())
    srv.rpc_backup_restore(9, file=r7["backup"]["file"])
    for t in set(threading.enumerate()) - before:
        t.join(10)
    r9 = next(o for o in sent if o.get("id") == 9)["result"]
    assert r9["restart"] is True and r9["before"]["kind"] == "restore"
    assert json.loads((B.backup_dir(p) / B.PENDING).read_text())["file"] == r7["backup"]["file"]


def test_the_backend_start_applies_a_requested_restore_before_it_opens_the_database(tmp_path, monkeypatch):
    p = _db(tmp_path, games=3)
    chosen = B.back_up(p, "manual")
    con = sqlite3.connect(p)
    con.execute("DELETE FROM games")
    con.commit()
    con.close()
    B.request_restore(p, chosen.path.name)
    opened = []
    real = sidecar.Database

    def spy(path, *a, **k):
        opened.append(_games(Path(path)))
        return real(path, *a, **k)
    monkeypatch.setattr(sidecar, "Database", spy)
    monkeypatch.setenv("ZUGZWANG_DB", str(p))
    srv = object.__new__(sidecar.Server)
    try:
        srv._boot()
    except Exception:
        pass                                                          # the rest of the start needs more than a test has
    assert opened and opened[0] == 3


def test_a_restore_that_fails_at_the_last_step_leaves_the_database_and_its_log_as_they_were(tmp_path, monkeypatch):
    p = _db(tmp_path, games=2)
    chosen = B.back_up(p, "manual")
    B.request_restore(p, chosen.path.name)
    wal = Path(str(p) + "-wal")
    wal.write_bytes(b"committed pages the old backend left")   # what a killed backend's log may still hold
    before = (p.read_bytes(), wal.read_bytes())
    real = B.os.replace

    def failing(src, dst):
        if Path(src).name.endswith(".restoring"):
            raise PermissionError("held by another process")
        return real(src, dst)
    monkeypatch.setattr(B.os, "replace", failing)
    monkeypatch.setattr(B.time, "sleep", lambda s: None)
    out = B.apply_pending_restore(p)
    assert out["ok"] is False and "held by another process" in out["error"]
    assert (p.read_bytes(), wal.read_bytes()) == before
    assert not list(p.parent.glob("*.before-restore*")) and not Path(str(p) + ".restoring").exists()


def test_a_restore_moves_the_old_log_aside_and_removes_it_once_in_place(tmp_path):
    p = _db(tmp_path, games=2)
    chosen = B.back_up(p, "manual")
    B.request_restore(p, chosen.path.name)
    Path(str(p) + "-wal").write_bytes(b"stale log")
    assert B.apply_pending_restore(p)["ok"]
    assert not Path(str(p) + "-wal").exists() and not list(p.parent.glob("*.before-restore*"))
    assert _games(p) == 2

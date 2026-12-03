"""FIX-1 F: bugs and leftovers (FOUND_WHILE_FIXING W33, W34, W35)."""
from __future__ import annotations

import threading

import pytest

import sidecar.main as sidecar
from tests.sidecar_patch import patch_sidecar


def test_w34_a_joined_opening_reaches_the_file(tmp_path, caplog):
    """W34: the auto-join's row is in the file (another connection reads it), and the check says so; a row that did not
    reach it is logged as an error and the open transaction committed."""
    import sqlite3
    from zugzwang.core.database import Database
    db = Database(tmp_path / "r.db")
    assert db.repertoire_join("Italian Game", "white") is True
    other = sqlite3.connect(tmp_path / "r.db")
    assert other.execute("SELECT how FROM repertoire WHERE family='Italian Game'").fetchone() == ("trained",)
    other.close()
    assert Database(tmp_path / "r.db").repertoire_rows()[0]["family"] == "Italian Game"
    # the check itself: a row written on this connection but not committed is caught
    db._conn.execute("INSERT INTO repertoire (family, color, saved, how, added_at) VALUES ('Sicilian Defence','black',1,"
                     "'trained','x')")
    assert db._conn.in_transaction
    with caplog.at_level("ERROR"):
        assert db._check_joined("Sicilian Defence", "black") is False
    assert "W34" in caplog.text and not db._conn.in_transaction
    assert db._check_joined("Sicilian Defence", "black") is True


def test_w33_a_repertoire_request_whose_games_cannot_be_read_is_answered(tmp_path, monkeypatch):
    """W33: RP.load_games raising answered the request with an error, not a NameError on the app thread (the lambda
    reached for the except block's deleted name) and no reply."""
    from zugzwang.core import repertoire as RP
    sent = []
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: sent.append(obj))
    srv = object.__new__(sidecar.Server)
    srv._db = object()
    srv._db_path = tmp_path / "x.db"
    calls = []
    srv.post_call = calls.append
    monkeypatch.setattr(srv, "_rp_state", lambda: {"games": None, "games_sig": None}, raising=False)
    monkeypatch.setattr(srv, "_rp_games_sig", lambda today: "sig", raising=False)

    def broken(db, today):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(RP, "load_games", broken)
    before = set(threading.enumerate())
    srv._rp_with_games(41, lambda games: {"ok": True})
    for t in set(threading.enumerate()) - before:
        t.join(5)
    assert len(calls) == 1
    calls[0]()                                     # what the app thread runs: no NameError
    replies = [o for o in sent if o.get("id") == 41]
    assert len(replies) == 1 and "database is locked" in str(replies[0].get("error"))

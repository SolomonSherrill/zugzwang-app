"""REPORTS-1 C (STATS.md "REPORTS-1", R4, R5, R7): the sidecar's side of error reports. A method's exception that is not a
deliberate one carries its report's text in the error reply; the webview's errors and Flag this's "Send to the developer" are
built here; report_send sends a text only after check_text, never from a development build. Every name here is made up; the
game ids and links are the public scan's reviewed synthetic ones."""

from __future__ import annotations

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.sidecar_patch import patch_sidecar
from zugzwang.core import error_report as er
from zugzwang.core.database import Database

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_reports", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)
from features import reports as F_reports  # noqa: E402  (importable once main.py put sidecar/ on the path)


@pytest.fixture
def server():
    s = object.__new__(sidecar.Server)
    s._db = None
    s._report_names_cache = None
    s._report_usernames = ()
    return s


@pytest.fixture
def sent(monkeypatch):
    frames = []
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: frames.append(obj))
    return frames


@pytest.fixture(autouse=True)
def no_reports_url(monkeypatch):
    monkeypatch.delenv("ZUGZWANG_REPORTS_URL", raising=False)


def _boom_key():
    return {}["zqxjkvwy"]


# ── R4: which errors carry a report ──────────────────────────────────────────────────────────────────────────────────

def test_an_unexpected_exception_carries_its_report(server, sent):
    server.rpc_boom = _boom_key
    server._handle_request({"id": 3, "method": "boom", "params": {}})
    err = sent[0]["error"]
    assert err["message"] == "'zqxjkvwy'"
    r = er.check_text(err["report"], er.Scrubber.here())
    assert r["report"] == "error" and r["where"] == "sidecar boom" and r["error"] == "KeyError"
    assert r["message"] == "'…'"
    assert "sidecar/main.py" in " ".join(r["frames"])


@pytest.mark.parametrize("exc", [RuntimeError("no active game"), ValueError("Not a PGN."),
                                 F_reports.er.NotAReport("x")])
def test_a_deliberate_exception_carries_none(server, sent, exc):
    def raise_it():
        raise exc
    server.rpc_boom = raise_it
    server._handle_request({"id": 4, "method": "boom", "params": {}})
    assert sent == [{"id": 4, "error": {"message": str(exc)}}]


def test_a_library_subclass_of_value_error_is_not_deliberate():
    import chess
    assert not F_reports.is_deliberate(chess.IllegalMoveError("illegal"))
    assert not F_reports.is_deliberate(KeyError("x"))
    from zugzwang.core.friends.client import FriendsError
    assert F_reports.is_deliberate(FriendsError("unreachable", "x"))


# ── the webview's errors ─────────────────────────────────────────────────────────────────────────────────────────────

def test_report_build_for_a_failed_screen(server):
    out = server.rpc_report_build(where="screen", screen="review", kind="TypeError",
                                  message="Cannot read properties of undefined (reading 'ply')",
                                  stack="Xe@tauri://localhost/assets/index-B1x2.js:12:3", usernames=["SomeOneElse99"])
    r = er.check_text(out["text"], er.Scrubber.here())
    assert r["where"] == "screen review" and r["frames"] == ["assets/index-B1x2.js:12:3 in Xe"]
    assert out["canSend"] is False                  # a development build


def test_report_build_scrubs_the_usernames_given(server):
    out = server.rpc_report_build(message="no games for carol", usernames=["carol"])
    assert json.loads(out["text"])["message"] == "no games for <name>"


def test_known_names_come_from_the_games_and_the_friends_tables(server, tmp_path):
    db = Database(tmp_path / "z.db")
    db._conn.execute(
        "INSERT INTO games (played_at, player_color, skill_level, result, termination, move_count, pgn, final_fen) "
        "VALUES ('2026-12-10', 'white', 0, '1-0', 'mate', 1, ?, '8/8/8/8/8/8/8/8 w - - 0 1')",
        ('[Event "x"]\n[White "alice"]\n[Black "carol"]\n\n1. e4 1-0',))
    db._conn.commit()
    server._db = db
    names = server._known_names()
    assert {"alice", "carol"} <= names
    out = server.rpc_report_build(message="carol has no rating")
    assert json.loads(out["text"])["message"] == "<name> has no rating"


# ── R7: Flag this → Send to the developer ────────────────────────────────────────────────────────────────────────────

class _FakeDb:
    def __init__(self, source, external_id):
        self.g = SimpleNamespace(source=source, external_id=external_id,
                                 pgn='[White "carol"]\n[Black "alice"]\n\n1. e4 *')
        self._conn = None

    def get_game(self, gid):
        return self.g

    def load_latest_run(self, gid):
        return None


def test_flag_report_without_and_with_the_link(server):
    server._db = _FakeDb("chesscom", "900000000001")
    out = server.rpc_flag_report(kind="explanation", shown="carol's knight on f3 is lost after Nxe5.",
                                 note="wrong", game_id=1, ply=36, label="Mistake")
    r = json.loads(out["text"])
    assert out["linkAvailable"] is True
    assert "link" not in r and "move" not in r
    assert r["shown"] == "<name>'s knight on f3 is lost after Nxe5."
    er.check_text(out["text"], er.Scrubber.here())
    out2 = server.rpc_flag_report(kind="explanation", shown="x", game_id=1, ply=36, include_link=True)
    r2 = json.loads(out2["text"])
    assert r2["link"] == "https://www.chess.com/game/live/900000000001" and r2["move"] == "19."


def test_flag_report_for_a_game_with_no_page(server):
    server._db = _FakeDb("friends", "Abc-123_xyz")
    out = server.rpc_flag_report(kind="label", shown="x", game_id=1, ply=1, include_link=True)
    assert out["linkAvailable"] is False and "link" not in json.loads(out["text"])


# ── sending ──────────────────────────────────────────────────────────────────────────────────────────────────────────

class _Catcher(BaseHTTPRequestHandler):
    bodies: list[bytes] = []
    status = 200

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        type(self).bodies.append(self.rfile.read(n))
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *a):
        pass


@pytest.fixture
def catcher(monkeypatch):
    _Catcher.bodies = []
    _Catcher.status = 200
    httpd = HTTPServer(("127.0.0.1", 0), _Catcher)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    monkeypatch.setenv("ZUGZWANG_REPORTS_URL", f"http://127.0.0.1:{httpd.server_port}")
    yield _Catcher
    httpd.shutdown()


def test_a_development_build_never_sends(server):
    text = server.rpc_report_build(message="m")["text"]
    with pytest.raises(RuntimeError, match="A development build never sends reports"):
        server.rpc_report_send(text)


def test_send_posts_exactly_the_text_shown(server, catcher):
    out = server.rpc_report_build(where="screen", screen="games", kind="TypeError", message="x is undefined")
    assert out["canSend"] is True
    assert server.rpc_report_send(out["text"]) == {"ok": True}
    assert catcher.bodies == [out["text"].encode("utf-8")]


def test_send_refuses_a_text_it_would_not_build(server, catcher):
    text = server.rpc_report_build(message="m")["text"]
    tampered = text.replace('"message": "m"', '"message": "carol at 900000000001"')
    with pytest.raises(RuntimeError, match="not a report Zugzwang makes"):
        server.rpc_report_send(tampered)
    assert catcher.bodies == []


def test_send_says_why_it_was_not_taken(server, catcher):
    catcher.status = 429
    text = server.rpc_report_build(message="m")["text"]
    with pytest.raises(RuntimeError, match="too many reports"):
        server.rpc_report_send(text)


def test_the_url_from_a_packaged_build_is_the_friends_server(monkeypatch):
    monkeypatch.setattr(F_reports.C, "FROZEN", True)
    monkeypatch.setattr(F_reports.C, "FRIENDS_SERVER_URL", "https://api.zugzwangapp.com")
    assert F_reports.reports_url() == "https://api.zugzwangapp.com"
    monkeypatch.setattr(F_reports.C, "FROZEN", False)
    assert F_reports.reports_url() is None


# ── the fresh checker's round 1 ──────────────────────────────────────────────────────────────────────────────────────

def test_a_deferred_methods_catch_all_carries_its_report(server, sent, monkeypatch):
    """A DEFERRED method's catch-all (its own thread) replies through common._reply_exception: the dispatch recorded its
    method, so where is "sidecar <method>"; a deliberate exception carries none; a method that turns an exception into its own
    sentence (_reply_error) carries none either."""
    from features import common
    monkeypatch.setattr(common, "report_for", server.report_for_exception)
    common.deferred_methods[9] = "insights"
    try:
        {}["zqxjkvwy"]
    except Exception as exc:
        common._reply_exception(9, exc)
    r = er.check_text(sent[0]["error"]["report"], er.Scrubber.here())
    assert r["where"] == "sidecar insights" and r["error"] == "KeyError"
    assert 9 not in common.deferred_methods
    common.deferred_methods[10] = "insights"
    try:
        raise RuntimeError("Not now.")
    except Exception as exc:
        common._reply_exception(10, exc)
    assert sent[1] == {"id": 10, "error": {"message": "Not now."}}
    import urllib.error
    common.deferred_methods[11] = "puzzles_check_update"
    try:
        raise urllib.error.URLError("offline")
    except Exception as exc:
        common._reply_error(11, f"Lichess could not be reached: {exc.reason}")
    assert sent[2] == {"id": 11, "error": {"message": "Lichess could not be reached: offline"}}


def test_the_dispatch_records_a_deferred_methods_name(server, sent, monkeypatch):
    from features import common
    monkeypatch.setattr(common, "report_for", server.report_for_exception)
    monkeypatch.setattr(sidecar, "_DEFERRED_METHODS", frozenset({"later"}))
    seen = {}
    server.rpc_later = lambda req_id: seen.update(method=common.deferred_methods.get(req_id))
    server._handle_request({"id": 13, "method": "later", "params": {}})
    assert seen == {"method": "later"}


def test_an_exceptions_report_takes_the_settings_usernames(server, sent):
    server.rpc_report_names(usernames=["carol"])

    def boom():
        raise TypeError("no games for carol")
    server.rpc_boom = boom
    server._handle_request({"id": 12, "method": "boom", "params": {}})
    assert json.loads(sent[0]["error"]["report"])["message"] == "no games for <name>"


def test_a_flag_with_the_link_passes_the_check(server):
    for source, ext, link in (("chesscom", "900000000001", "https://www.chess.com/game/live/900000000001"),
                              ("lichess", "AbCd1234", "https://lichess.org/AbCd1234")):
        server._db = _FakeDb(source, ext)
        out = server.rpc_flag_report(kind="label", shown="x", game_id=1, ply=1, include_link=True)
        r = er.check_text(out["text"], er.Scrubber.here())
        assert r["link"] == link and r["move"] == "1..."


def test_the_friends_threads_catch_all_carries_its_report(server, sent, monkeypatch):
    """C round 3: a friends_ method's exception that is not a FriendsError reaches runner.py's _serve catch-all, which calls
    the sidecar's fail inside its except block: the reply carries the report, where "sidecar <method>"."""
    from features import common
    from zugzwang.core.friends.runner import FriendsRunner
    monkeypatch.setattr(common, "report_for", server.report_for_exception)
    common.deferred_methods[21] = "friends_signup"
    runner = object.__new__(FriendsRunner)
    import queue as _q
    runner._jobs = _q.Queue()

    def boom():
        raise PermissionError(13, "Permission denied")
    runner._jobs.put((boom, lambda out: common._reply(21, out), server._friends_fail(21)))
    runner._jobs.put(None)
    runner._serve()
    r = er.check_text(sent[0]["error"]["report"], er.Scrubber.here())
    assert r["where"] == "sidecar friends_signup" and r["error"] == "PermissionError"

"""Check my line in the sidecar (CHECK-1 B5, B6): the kept checks (schema v34), the RPC methods, the worker's tokens and
supersession, and the notes never leaving this computer (no PGN export, no Friends payload, no other reader of the table).

Constructed positions only: no game ids or player names (the test is published).
"""
import importlib.util
import json
import re
import threading
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_check", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

from features import check as CK  # noqa: E402  (sidecar/ is on the path once main.py is loaded)
from zugzwang.core import line_check as LC  # noqa: E402
from zugzwang.core.database import SCHEMA_VERSION, Database  # noqa: E402

GUARDED = "4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1"
NOTE = "I thought the knight was loose after Rxd5"


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "c.db")


def _keep(db: Database, note: str | None = NOTE) -> int:
    return db.save_line_check(at="2026-12-03T00:00:00+00:00", screen="analysis", game_id=None, ply=None,
                              start_fen=GUARDED, moves=["d1d5"], expect="material", note=note, verdict="breaks",
                              result=json.dumps({"verdict": "breaks"}))


def test_the_schema_has_the_line_checks_table(db):
    assert SCHEMA_VERSION >= 34
    cols = [r[1] for r in db._conn.execute("PRAGMA table_info(line_checks)")]
    assert cols == ["id", "at", "screen", "game_id", "ply", "start_fen", "moves", "expect", "note", "verdict", "result"]


def test_kept_checks_are_counted_and_deleted(db):
    assert db.count_line_checks() == 0
    _keep(db)
    _keep(db, None)
    assert db.count_line_checks() == 2
    rows = db.line_checks()
    assert rows[0]["note"] == NOTE and json.loads(rows[0]["moves"]) == ["d1d5"]
    assert db.delete_line_checks() == 2 and db.count_line_checks() == 0


def test_the_rpc_methods_count_and_delete(db):
    server = object.__new__(sidecar.Server)
    server._db = db
    _keep(db)
    assert server.rpc_line_checks_status() == {"count": 1}
    assert server.rpc_line_checks_delete() == {"deleted": 1}
    assert server.rpc_line_checks_status() == {"count": 0}


def test_a_finished_check_is_kept_with_its_note(db):
    server = object.__new__(sidecar.Server)
    server._db = db
    job = {"screen": "review", "gameId": None, "ply": 3, "startFen": GUARDED, "moves": ["d1d5"], "expect": "material",
           "note": NOTE}
    server._keep_check(job, {"verdict": "breaks", "title": "Your line breaks at 1. Rxd5", "sentences": [], "rows": [],
                             "at": 0})
    (row,) = db.line_checks()
    assert row["note"] == NOTE and row["verdict"] == "breaks" and row["ply"] == 3


def test_an_illegal_line_or_expectation_is_refused_before_any_search(db):
    server = object.__new__(sidecar.Server)
    server._db = db
    with pytest.raises(ValueError):
        server.rpc_check_line(GUARDED, ["d1d6", "e8e7"], "material")
    with pytest.raises(ValueError):
        server.rpc_check_line(GUARDED, ["d1d5"], "draw")


class _Engine:
    def quit(self):
        pass


def test_the_worker_emits_the_verdict_with_its_token_and_a_newer_check_supersedes(monkeypatch):
    """Two checks in a row: only the newer one's verdict arrives (the older stops between two searches)."""
    events: list[tuple[str, dict]] = []
    started = threading.Event()
    release = threading.Event()

    def fake_check_line(search, start, moves, expect, *, maia=None, ratings=(None, None), is_cancelled=lambda: False,
                        **_):
        if moves == ["d1d5"]:
            started.set()
            release.wait(5)
            if is_cancelled():
                return None
        return {"verdict": "holds", "moves": list(moves)}

    monkeypatch.setattr(LC, "check_line", fake_check_line)
    monkeypatch.setattr(LC, "engine_search", lambda eng: None)
    kept: list[dict] = []
    r = CK.LineCheckRunner(engine_starter=_Engine, emit=lambda ev, p: events.append((ev, p)),
                           on_done=lambda job, res: kept.append(res))
    try:
        t1 = r.check({"startFen": GUARDED, "moves": ["d1d5"], "expect": "material"})
        assert started.wait(5)
        t2 = r.check({"startFen": GUARDED, "moves": ["e1e2"], "expect": "material"})
        release.set()
        deadline = time.time() + 5
        while not events and time.time() < deadline:
            time.sleep(0.01)
        time.sleep(0.1)
    finally:
        r.shutdown()
    assert t2 > t1
    assert events == [("line_checked", {"verdict": "holds", "moves": ["e1e2"], "token": t2})]
    assert [k["moves"] for k in kept] == [["e1e2"]]


def test_two_searches_open_setting_bs_engine_and_pass_its_search(monkeypatch):
    """CHECK-2 S1/S3: with line_check.TWO_SEARCHES on, the worker opens setting B's engine (its own) and hands its search to
    the checker; off, it never opens it."""
    events: list[tuple[str, dict]] = []
    got: list[object] = []

    def fake_check_line(search, start, moves, expect, **kw):
        got.append(kw.get("search_b"))
        return {"verdict": "holds"}
    monkeypatch.setattr(LC, "check_line", fake_check_line)
    monkeypatch.setattr(LC, "engine_search", lambda eng: ("search on", eng))
    opened: list[str] = []

    def start_b():
        opened.append("B")
        return _Engine()
    for two in (False, True):
        monkeypatch.setattr(LC, "TWO_SEARCHES", two)
        events.clear()
        r = CK.LineCheckRunner(engine_starter=_Engine, engine_starter_b=start_b, emit=lambda ev, p: events.append((ev, p)))
        try:
            r.check({"startFen": GUARDED, "moves": ["d1d5"], "expect": "material"})
            deadline = time.time() + 5
            while not events and time.time() < deadline:
                time.sleep(0.01)
        finally:
            r.shutdown()
    assert got[0] is None
    assert isinstance(got[1], tuple) and got[1][0] == "search on"
    assert opened == ["B"]


def test_a_failed_check_says_so_with_its_token(monkeypatch):
    events: list[tuple[str, dict]] = []

    def boom(*a, **k):
        raise RuntimeError("engine gone")
    monkeypatch.setattr(LC, "check_line", boom)
    monkeypatch.setattr(LC, "engine_search", lambda eng: None)
    r = CK.LineCheckRunner(engine_starter=_Engine, emit=lambda ev, p: events.append((ev, p)))
    try:
        tok = r.check({"startFen": GUARDED, "moves": ["d1d5"], "expect": "material"})
        deadline = time.time() + 5
        while not events and time.time() < deadline:
            time.sleep(0.01)
    finally:
        r.shutdown()
    assert events == [("line_checked", {"token": tok, "error": "engine gone"})]


# ── never sent (B5): the table's only readers, and a PGN export with a note kept ──

ALLOWED_READERS = {"zugzwang/core/db/line_checks.py", "zugzwang/core/db/migrations.py", "sidecar/features/check.py",
                   "release/scan_public.py", "zugzwang/core/database.py",     # database.py: the facade's import of the mixin
                   # SYNC-FIX's repair: moves a check made on a copy of a game to the game kept (its game_id only; reads no check's
                   # content, sends nothing)
                   "zugzwang/core/sync_repair.py"}


def test_nothing_else_reads_the_kept_checks():
    """Friends' sync, shared PGNs, reports and uploads read none of it: only the table's own module, the migration, the
    feature that writes it and the release's scan name it."""
    found = set()
    for root in ("zugzwang", "sidecar", "release", "tools"):
        for p in (_REPO / root).rglob("*.py"):
            text = p.read_text(encoding="utf-8", errors="replace")
            if re.search(r"\bline_checks\b", text):
                found.add(p.relative_to(_REPO).as_posix())
    # the public tree has no release/ (EFFECTS-3 E's Windows run): the readers that exist in the tree being tested
    assert found == {p for p in ALLOWED_READERS if (_REPO / p).exists()}


def test_a_shared_pgn_carries_no_note(db):
    import chess
    pgn = '[Event "t"]\n[Result "*"]\n\n1. e4 e5 *\n'
    gid = db.save_game(played_at="2026-12-03T00:00:00", player_color="white", skill_level=0, result="*",
                       termination="unterminated", move_count=2, pgn=pgn, final_fen=chess.Board().fen(), source="imported")
    db.save_line_check(at="2026-12-03T00:00:00+00:00", screen="review", game_id=gid, ply=1, start_fen=chess.STARTING_FEN,
                       moves=["e2e4"], expect="better", note=NOTE, verdict="same", result="{}")
    server = object.__new__(sidecar.Server)
    server._db = db
    out = server.rpc_game_pgn(gid)
    assert NOTE not in out["pgn"]


def test_friends_requests_carry_only_their_arguments(db, monkeypatch):
    """B5, the payload: every request the Friends client can send (each of its calls, run against a stand-in that records
    what it is sent) carries only the values it was called with: no string in a request's URL or body comes from anywhere
    else (the database, a kept check, its note). With test_nothing_else_reads_the_kept_checks (no module but the check
    feature reads the table), a kept note cannot reach a Friends request. A client method that added data of its own would
    fail here by name."""
    import inspect
    import urllib.parse
    import urllib.request

    from zugzwang.core.friends import client as FC

    _keep(db)
    sent: list[bytes] = []

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"{}"

    def urlopen(req, timeout=None, **_kw):
        sent.append((req.full_url + " " + (req.data or b"").decode("utf-8")).encode("utf-8"))
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    cl = FC.FriendsClient("http://127.0.0.1:9", None)
    monkeypatch.setattr(cl, "signed_headers", lambda *a, **k: {})
    samples = {"handle": "someone", "username": "someone", "token": "t", "site": "lichess", "request_id": 1, "accept": True,
               "on": True, "chat_on": True, "tc": "10+0", "colour": "white", "challenge_id": "c1", "game_id": "g1"}
    called = 0
    for name, fn in inspect.getmembers(cl, inspect.ismethod):
        if name.startswith("_") or name in ("request", "signed_headers", "ws_url"):
            continue
        params = [p for p in inspect.signature(fn).parameters.values() if p.default is inspect.Parameter.empty]
        args = {p.name: samples[p.name] for p in params if p.kind == p.KEYWORD_ONLY}
        pos = [samples[p.name] for p in params if p.kind != p.KEYWORD_ONLY]
        fn(*pos, **args)
        called += 1
    assert called >= 20 and len(sent) == called
    allowed = {str(v) for v in samples.values()}

    def leaves(o):
        if isinstance(o, dict):
            for v in o.values():
                yield from leaves(v)
        elif isinstance(o, list):
            for v in o:
                yield from leaves(v)
        elif isinstance(o, str):
            yield o

    for s in sent:
        url, _, body = s.decode("utf-8").partition(" ")
        assert NOTE not in s.decode("utf-8") and "d1d5" not in s.decode("utf-8")
        extra = [x for x in leaves(json.loads(body)) if x not in allowed] if body else []
        assert extra == [], (url, extra)
        path = urllib.parse.urlsplit(url)
        words = [w for w in re.split(r"[/?&=]", urllib.parse.unquote(path.path + "?" + path.query)) if w]
        assert all(w in allowed or re.fullmatch(r"[a-z_0-9.]+", w) for w in words), (url, words)

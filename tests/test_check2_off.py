"""CHECK-2 B (owner, 2026-12-04, CHECK.md "CHECK-2"): one switch turns Check my line off; the sidecar answers every one of
its methods with "not available" where it is off, and the kept checks' table is untouched. FIX-2 C (owner, 2026-12-06,
CHECK.md "FIX-2"): the switch is on in every build, the packaged one too. Constructed positions only (the test is published).
"""
import importlib.util
import json
from pathlib import Path

import pytest

import zugzwang.config as C

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_check2_off", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

from features import check as CK  # noqa: E402  (sidecar/ is on the path once main.py is loaded)
from features import common  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402

GUARDED = "4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1"


@pytest.fixture
def replies(monkeypatch):
    got = []
    monkeypatch.setattr(common, "_reply", lambda rid, result: got.append(("ok", rid, result)))
    monkeypatch.setattr(common, "_reply_error", lambda rid, msg: got.append(("error", rid, msg)))
    return got


@pytest.fixture
def server(tmp_path):
    s = object.__new__(sidecar.Server)
    s._db = Database(tmp_path / "c.db")
    s._db_path = tmp_path / "c.db"
    return s


def test_the_switch_is_on_in_every_build():
    """FIX-2 C: on in a packaged (frozen) build as in a checkout, in the sidecar and in the frontend."""
    assert C.LINE_CHECK_ENABLED is True
    assert "LINE_CHECK_ENABLED = True\n" in (_REPO / "zugzwang/config.py").read_text()
    build = (_REPO / "desktop/src/lib/build.ts").read_text()
    assert "export const SHOW_LINE_CHECK: boolean = true\n" in build


def test_every_line_check_method_is_named_and_exists():
    names = {m[4:] for m in dir(sidecar.Server) if m.startswith("rpc_")}
    assert CK.LINE_CHECK_METHODS == {"check_line", "check_answer", "check_cancel", "line_checks_status",
                                     "line_checks_delete"}
    assert CK.LINE_CHECK_METHODS <= names
    # nothing else of Check my line's is left reachable: every rpc_ method defined in features/check.py is in the set
    assert {m[4:] for m in vars(CK.CheckMixin) if m.startswith("rpc_")} == CK.LINE_CHECK_METHODS


@pytest.mark.parametrize("method,params", [
    ("check_line", {"startFen": GUARDED, "moves": ["d1d5"], "expect": "material"}),
    ("check_answer", {"fen": GUARDED}),
    ("check_cancel", {}),
    ("line_checks_status", {}),
    ("line_checks_delete", {}),
])
def test_a_packaged_build_answers_not_available(monkeypatch, replies, server, method, params):
    monkeypatch.setattr(C, "LINE_CHECK_ENABLED", False)
    server._handle_request({"id": 7, "method": method, "params": params})
    assert replies == [("error", 7, "Check my line is not available in this build of Zugzwang.")]
    assert server._line_check is None            # no worker, no engine started


def test_a_packaged_build_leaves_the_kept_checks_untouched(monkeypatch, replies, server):
    server._db.save_line_check(at="2026-12-04T00:00:00+00:00", screen="analysis", game_id=None, ply=None,
                               start_fen=GUARDED, moves=["d1d5"], expect="material", note=None, verdict="breaks",
                               result=json.dumps({"verdict": "breaks"}))
    monkeypatch.setattr(C, "LINE_CHECK_ENABLED", False)
    server._handle_request({"id": 1, "method": "line_checks_delete", "params": {}})
    assert replies[-1][0] == "error"
    assert server._db.count_line_checks() == 1
    cols = [r[1] for r in server._db._conn.execute("PRAGMA table_info(line_checks)")]
    assert cols == ["id", "at", "screen", "game_id", "ply", "start_fen", "moves", "expect", "note", "verdict", "result"]


def test_a_dev_build_answers(monkeypatch, replies, server):
    monkeypatch.setattr(C, "LINE_CHECK_ENABLED", True)
    server._handle_request({"id": 2, "method": "line_checks_status", "params": {}})
    assert replies == [("ok", 2, {"count": 0})]


def test_other_methods_are_not_refused(monkeypatch, replies, server):
    """Only Check my line's methods: a real method outside it answers as before (the guard runs after the unknown-method
    check, so a real one is what reaches it), and the trainer's own check_line-named method is not one of them."""
    monkeypatch.setattr(C, "LINE_CHECK_ENABLED", False)
    server._handle_request({"id": 3, "method": "ping", "params": {}})
    assert replies[-1][0] == "ok" and replies[-1][1] == 3
    assert "trainer_check_line" not in CK.LINE_CHECK_METHODS and "check_usernames" not in CK.LINE_CHECK_METHODS
    server._handle_request({"id": 4, "method": "no_such_method", "params": {}})
    assert replies[-1] == ("error", 4, "unknown method: no_such_method")

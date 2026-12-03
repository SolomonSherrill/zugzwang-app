"""Show threat (BOARD-1 B8): a null-move search on the live engine for the move the opponent would play if it were
their turn; nothing in check; its own slot on the live runner, superseded only by a newer threat request."""
import importlib.util
import threading
from pathlib import Path
from tests.sidecar_patch import patch_sidecar

import chess
import pytest

from zugzwang.core.engine_locator import find_stockfish

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_threat", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

#: White to move; Black's queen on d4 attacks the rook on a1 (Qxa1+ is the threat).
THREAT_FEN = "4k3/8/8/8/3q4/8/8/R3K3 w - - 0 1"
#: White to move and in check: no null move.
CHECK_FEN = "4k3/8/8/8/8/8/8/R3K2q w - - 0 1"


def _runner():
    r = object.__new__(sidecar.FenAnalysisRunner)
    r._engine = None
    r._lock = threading.Lock()
    r._pending = None
    r._generation = 0
    r._judge_pending = None
    r._judge_generation = 0
    r._threat_pending = None
    r._threat_generation = 0
    r._quit = False
    r._wake = threading.Event()
    return r


def test_a_position_request_never_supersedes_a_threat_search():
    r = _runner()
    token = r.threat(THREAT_FEN)
    r.analyze(chess.STARTING_FEN)
    assert not r._threat_superseded(token)
    newer = r.threat(chess.STARTING_FEN)
    assert r._threat_superseded(token) and not r._threat_superseded(newer)


def test_nothing_in_check(monkeypatch):
    r = _runner()
    out = []
    patch_sidecar(monkeypatch, sidecar, "_emit", lambda name, data: out.append((name, data)))
    r._do_threat(1, CHECK_FEN)
    assert out == [("threat_found", {"token": 1, "fen": CHECK_FEN, "uci": None, "reason": "check"})]


def test_the_rpc_refuses_an_illegal_position():
    server = object.__new__(sidecar.Server)
    server._live = _runner()
    with pytest.raises(Exception):
        server.rpc_threat("not a fen")
    assert server.rpc_threat(THREAT_FEN) == {"token": 1}


@pytest.mark.skipif(find_stockfish() is None, reason="needs Stockfish (tools/get_stockfish.sh)")
def test_the_threat_is_the_opponents_best_move_after_a_pass(monkeypatch):
    r = _runner()
    out = []
    patch_sidecar(monkeypatch, sidecar, "_emit", lambda name, data: out.append((name, data)))
    r._threat_generation = 3  # the newest request
    try:
        r._do_threat(3, THREAT_FEN)
    finally:
        if r._engine is not None:
            r._engine.quit()
    assert len(out) == 1
    name, data = out[0]
    assert name == "threat_found"
    assert data["token"] == 3 and data["fen"] == THREAT_FEN
    assert data["uci"] == "d4a1" and data["san"] == "Qxa1+"

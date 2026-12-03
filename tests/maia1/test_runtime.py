"""MAIA-1B D: Maia's runtime (zugzwang/maia/runtime.py) and the sidecar's Maia methods: predictions from a game's
moves against PyTorch's for the fixture's tiny Maia-3, loading on first use, unloading when idle, one model at a time,
and the switch off (no Maia code path, numpy never imported)."""
from __future__ import annotations
from tests.sidecar_patch import patch_sidecar

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from tools.maia1 import export
from zugzwang.maia import models
from zugzwang.maia.runtime import Runtime

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parents[2]
TINY = dict(dim=32, heads=4, gab_gen=8, gab_per_square=4, gab_inter=16, history=8, blocks=2, head_hid=32, dim_emb=8,
            mlp_dim=64)


@pytest.fixture(scope="module")
def tiny(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("maia") / "tiny.npz"
    export.convert(FIX / "tiny.pt", out, "tiny", cfg=TINY)
    return out


def ref():
    z = np.load(FIX / "tiny_ref.npz", allow_pickle=False)
    games = [str(g).split() for g in z["moves"]]
    legal = np.split(z["legal"], np.cumsum(z["lens"])[:-1])
    ll = np.split(z["legal_logits"], np.cumsum(z["lens"])[:-1])
    return z, games, legal, ll


def test_predictions_from_moves_match_pytorch(tiny):
    """Each fixture position asked as a game's moves with the two players' ratings (white's, black's): the side to move's
    rating is Maia's own, as the fixture was made; probabilities over the legal moves within 1e-5 of PyTorch's."""
    z, games, legal, ll = ref()
    rt = Runtime(path_for=lambda m: tiny)
    try:
        import chess
        for k, (g, p) in enumerate(zip(z["game"], z["ply"])):
            white_to_move = p % 2 == 0
            se, oe = int(z["se"][k]), int(z["oe"][k])
            w, b = (se, oe) if white_to_move else (oe, se)
            row = rt.predict_sync(moves=games[g][:p], white_elo=w, black_elo=b)[0]
            assert row["ply"] == p
            board = chess.Board()
            for u in games[g][:p]:
                board.push_uci(u)
            moves = list(board.legal_moves)
            e = np.exp(ll[k].astype(np.float64) - ll[k].max())
            want = {m.uci(): q for m, q in zip(moves, e / e.sum())}
            got = dict(row["moves"])
            assert set(got) == set(want)
            assert max(abs(got[u] - want[u]) for u in want) < 1e-5
            assert [q for _, q in row["moves"]] == sorted((q for _, q in row["moves"]), reverse=True)
    finally:
        rt.shutdown()


def test_many_plies_of_a_game_in_one_call_match_one_by_one(tiny):
    z, games, _legal, _ll = ref()
    rt = Runtime(path_for=lambda m: tiny)
    try:
        g = games[1]
        plies = list(range(0, 70, 1))                       # past one batch of 64
        rows = rt.predict_sync(moves=g, plies=plies, white_elo=1500, black_elo=1800, value=True, top=3)
        assert [r["ply"] for r in rows] == plies and all(len(r["moves"]) <= 3 for r in rows)
        assert all(abs(sum(r["value"]) - 1) < 1e-5 for r in rows)
        for p in (0, 37, 69):
            one = rt.predict_sync(moves=g[:p], white_elo=1500, black_elo=1800, value=True, top=3)[0]
            assert [u for u, _ in one["moves"]] == [u for u, _ in rows[p]["moves"]]
            assert max(abs(a[1] - b[1]) for a, b in zip(one["moves"], rows[p]["moves"])) < 1e-6
    finally:
        rt.shutdown()


def test_loaded_on_first_use_unloaded_when_idle_and_one_model_at_a_time(tiny):
    rt = Runtime(path_for=lambda m: tiny, idle_s=0.3)
    try:
        assert rt.status()["loaded"] is None and rt.loads == 0          # nothing loaded before a prediction
        rt.predict_sync(model="23m", moves=["e2e4"])
        assert rt.status()["loaded"] == "23m" and rt.loads == 1 and rt.status()["bytes"] > 0
        rt.predict_sync(model="23m", moves=["e2e4", "e7e5"])
        assert rt.loads == 1                                            # kept while in use
        rt.predict_sync(model="79m", moves=["d2d4"])                    # the other model: the first goes
        assert rt.status()["loaded"] == "79m" and rt.loads == 2 and rt.unloads == 1
        deadline = time.monotonic() + 5
        while rt.status()["loaded"] is not None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert rt.status()["loaded"] is None and rt.unloads == 2        # unloaded after the idle time
        rt.predict_sync(model="23m", moves=[])
        assert rt.loads == 3
        rt.unload_now()
        assert rt.status()["loaded"] is None
    finally:
        rt.shutdown()


def test_a_game_over_position_has_no_moves_and_a_bad_ply_is_an_error(tiny):
    rt = Runtime(path_for=lambda m: tiny)
    try:
        mate = ["f2f3", "e7e5", "g2g4", "d8h4"]
        assert rt.predict_sync(moves=mate)[0]["moves"] == []
        with pytest.raises(ValueError, match="outside the game"):
            rt.predict_sync(moves=mate, plies=[9])
    finally:
        rt.shutdown()


def test_a_model_not_downloaded_is_an_error():
    rt = Runtime()
    try:
        with pytest.raises(models.MaiaError, match="not downloaded"):
            rt.predict_sync(moves=[])
    finally:
        rt.shutdown()


SWITCH_OFF = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import sidecar.main as sm
sent = []
sm.common._send = sent.append
s = object.__new__(sm.Server)
out = {"status": s.rpc_maia_status(), "cancel": s.rpc_maia_cancel(), "unload": s.rpc_maia_unload()}
for name, call in (("download", lambda: s.rpc_maia_download("23m")), ("remove", lambda: s.rpc_maia_remove("23m"))):
    try:
        call()
        out[name] = "ran"
    except RuntimeError as exc:
        out[name] = str(exc)
s.rpc_maia_predict(7, moves=["e2e4"])
out["predict"] = sent
out["jobs_maia"] = s._maia_dl is None and s._maia_rt is None
out["imported"] = sorted(m for m in sys.modules if m == "numpy" or m.startswith("numpy.") or m.startswith("zugzwang.maia."))
print(json.dumps(out))
"""


def test_switch_off_no_maia_code_runs_and_numpy_is_never_imported(tmp_path):
    # COACH-3 C: the switch is on in every build; the environment turns it off to test the off path
    env = {**{k: v for k, v in __import__("os").environ.items() if k != "ZUGZWANG_MAIA"}, "ZUGZWANG_MAIA": "0"}
    r = subprocess.run([sys.executable, "-c", SWITCH_OFF, str(ROOT)], capture_output=True, text=True, env=env,
                       timeout=120)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["status"] == {"enabled": False}
    assert out["cancel"] == {"cancelled": False} and out["unload"] == {"unloaded": False}
    assert out["download"] == out["remove"] == "Maia is off in this build."
    assert out["predict"] == [{"id": 7, "error": {"message": "Maia is off in this build."}}]
    assert out["jobs_maia"] is True
    assert out["imported"] == []                     # neither numpy nor any of zugzwang.maia's modules


def test_sidecar_methods_with_the_switch_on(tiny, monkeypatch):
    import sidecar.main as sm
    monkeypatch.setenv("ZUGZWANG_MAIA", "1")
    sent = []
    patch_sidecar(monkeypatch, sm, "_send", sent.append)
    s = object.__new__(sm.Server)
    st = s.rpc_maia_status()
    assert st["enabled"] and [m["id"] for m in st["models"]] == ["23m", "79m"]
    assert st["defaultId"] == "23m" and not any(m["installed"] for m in st["models"]) and st["runtime"] is None
    s._maia_rt = Runtime(path_for=lambda m: tiny)
    try:
        s.rpc_maia_predict(3, moves=["e2e4", "c7c5"], white_elo=1400, black_elo=1600, top=2)
        deadline = time.monotonic() + 30
        while not sent and time.monotonic() < deadline:
            time.sleep(0.02)
        assert sent[0]["id"] == 3
        res = sent[0]["result"]
        assert res["model"] == "23m" and res["positions"][0]["ply"] == 2 and len(res["positions"][0]["moves"]) == 2
        assert s.rpc_maia_unload()["unloaded"] is True
        with pytest.raises(models.MaiaError):
            s.rpc_maia_remove("nope")
        assert s.rpc_maia_remove("79m") == {"removed": "79m"}
    finally:
        s._maia_rt.shutdown()


PREPARE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
os.environ["ZUGZWANG_MAIA_THREADS"] = "1"
from zugzwang.maia import runtime
assert "numpy" not in sys.modules
runtime.prepare()
print(json.dumps({"numpy": "numpy" in sys.modules, "prepared": runtime._PREPARED,
                  "openblas": os.environ.get("OPENBLAS_NUM_THREADS")}))
"""


def test_prepare_imports_numpy_with_its_threads_limited():
    """The Windows sidecar's early import (sidecar/main.py): numpy imported, the thread count set before it."""
    import os
    r = subprocess.run([sys.executable, "-c", PREPARE, str(ROOT)], capture_output=True, text=True, timeout=120,
                       env={k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"})
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == {"numpy": True, "prepared": 1, "openblas": "1"}

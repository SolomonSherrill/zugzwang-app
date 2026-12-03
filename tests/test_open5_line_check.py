"""OPEN-5 F1 (DESIGN.md "OPEN-5"): the sidecar's `trainer_check_line`: the picked line's positions judged first, on its own engine,
stored as the opening's are; with a stand-in engine (no Stockfish here)."""
from __future__ import annotations
from tests.sidecar_patch import patch_sidecar

import types

from tests.test_trainer2_sidecar import sidecar, srv  # noqa: F401  (the fixture and the module)
from zugzwang.core import trainer_lines as TL


class _Engine:
    def configure(self, _opts):
        pass

    def quit(self):
        pass


class _Now:
    """threading.Thread run at once, so the job's end can be checked."""

    def __init__(self, target, name=None, daemon=None):
        self.target = target

    def start(self):
        self.target()


def _setup(srv, monkeypatch, events):  # noqa: F811
    import chess.engine as CE
    patch_sidecar(monkeypatch, sidecar, "find_stockfish", lambda: "stockfish")
    monkeypatch.setattr(CE.SimpleEngine, "popen_uci", staticmethod(lambda _p: _Engine()))
    searched = []

    def evaluate(_eng, board, moves, depth=TL.ENGINE_DEPTH):
        searched.append(board.fen())
        return {"best": sorted(moves)[0] if moves else None, "loss": {u: 0.0 for u in moves}}
    monkeypatch.setattr(TL, "evaluate", evaluate)
    patch_sidecar(monkeypatch, sidecar, "_emit", lambda ev, data: events.append((ev, data)))
    monkeypatch.setattr(sidecar.threading, "Thread", _Now)
    monkeypatch.setattr(srv, "post_call", lambda fn: fn(), raising=False)
    return searched


def test_the_picked_line_is_judged_and_stored_then_needs_nothing(srv, monkeypatch):  # noqa: F811
    events: list = []
    searched = _setup(srv, monkeypatch, events)
    fam = srv.rpc_trainer_family("Ruy Lopez", "white")
    berlin = next(l for l in fam["lines"] if l["name"] == "Ruy Lopez: Berlin Defense")
    r = srv.rpc_trainer_check_line("Ruy Lopez", "white", berlin["eco"], berlin["name"])
    assert r == {"started": True}
    assert searched                                                   # its positions were searched
    done = [d for e, d in events if e == "trainer_check_line_done"]
    assert len(done) == 1 and done[0]["name"] == "Ruy Lopez: Berlin Defense" and done[0]["positions"] == len(searched)
    assert all(d["name"] == "Ruy Lopez: Berlin Defense" for e, d in events if e == "trainer_check_line_progress")
    assert srv._db.trainer_checks()                                   # stored, as the opening's check stores
    # the same line again: nothing left to judge, it starts at once
    assert srv.rpc_trainer_check_line("Ruy Lopez", "white", berlin["eco"], berlin["name"]) == {"started": False, "checked": True}


def test_no_engine_or_no_such_line(srv, monkeypatch):  # noqa: F811
    events: list = []
    _setup(srv, monkeypatch, events)
    assert srv.rpc_trainer_check_line("Ruy Lopez", "white", "C00", "No Such Line") == {"started": False, "reason": "no such line"}
    patch_sidecar(monkeypatch, sidecar, "find_stockfish", lambda: None)
    assert srv.rpc_trainer_check_line("Ruy Lopez", "white", "C65", "Ruy Lopez: Berlin Defense") == {"started": False, "reason": "no engine"}


def test_the_openings_check_pauses_for_the_line_and_goes_on_after(srv, monkeypatch):  # noqa: F811
    events: list = []
    _setup(srv, monkeypatch, events)
    resumed = []
    monkeypatch.setattr(srv, "rpc_trainer_check", lambda fam, col: resumed.append((fam, col)) or {"started": True}, raising=False)
    srv._t2_state()["job"] = oj = {"family": "Ruy Lopez", "color": "white", "running": True, "cancel": False, "done": 0, "total": 0}
    oj_stops = lambda: oj.update(running=False)  # noqa: E731  (the paused job stores what it judged and ends)
    monkeypatch.setattr(sidecar.threading, "Timer", lambda _t, fn: types.SimpleNamespace(start=lambda: (oj_stops(), fn())))
    fam = srv.rpc_trainer_family("Ruy Lopez", "white")
    berlin = next(l for l in fam["lines"] if l["name"] == "Ruy Lopez: Berlin Defense")
    assert srv.rpc_trainer_check_line("Ruy Lopez", "white", berlin["eco"], berlin["name"]) == {"started": True}
    assert oj["cancel"] is True                                       # paused (it stores what it judged)
    assert resumed == [("Ruy Lopez", "white")]                        # and goes on once the line's check ends
    # another opening's check is left alone, and a paused one never goes on over a check started meanwhile
    srv._t2_state()["job"] = other = {"family": "Italian Game", "color": "white", "running": True, "cancel": False, "done": 0, "total": 0}
    srv._t2_state().get("line_jobs", {}).clear()
    srv.rpc_trainer_check_line("Ruy Lopez", "white", berlin["eco"], berlin["name"])
    assert other["cancel"] is False and resumed == [("Ruy Lopez", "white")]
    st = srv._t2_state()
    st["paused"] = {"key": ("Ruy Lopez", "white"), "job": oj}
    srv._t2_resume_check("Ruy Lopez", "white")                         # the Italian Game's check is running: not resumed
    assert resumed == [("Ruy Lopez", "white")] and st["paused"] is None

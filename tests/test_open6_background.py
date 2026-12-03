"""OPEN-6 D4 (DESIGN.md "OPEN-6" D4): the background check while the app is idle: the repertoire's openings and those with a
scheduled line judged by the trainer's own check, stored as it stores; it starts when idle, yields at once (after the position
in hand) to input, analysis and the trainer's own checks, resumes on the next idle, and never judges a position twice. With a
stand-in engine (no Stockfish here)."""
from __future__ import annotations
from tests.sidecar_patch import patch_sidecar

from tests.test_open5_line_check import _setup
from tests.test_trainer2_sidecar import D0, sidecar, srv  # noqa: F401  (the fixture and the module)
from zugzwang.core import trainer_lines as TL


def _done(events):
    return [d for e, d in events if e == "trainer_background_done"]


def test_idle_starts_it_and_it_judges_the_repertoire_then_needs_nothing(srv, monkeypatch):  # noqa: F811
    events: list = []
    searched = _setup(srv, monkeypatch, events)
    assert srv.rpc_trainer_background(True) == {"started": False, "checked": True}     # nothing in the repertoire yet
    srv._db.repertoire_save("Ruy Lopez", "white")
    r = srv.rpc_trainer_background(True)
    assert r == {"started": True, "openings": 1}
    assert searched and len(searched) == len(set(searched))                        # each position once
    d = _done(events)
    assert len(d) == 1 and d[0]["openings"] == 1 and d[0]["of"] == 1 and d[0]["yielded"] is None
    assert d[0]["positions"] == len(searched)
    assert srv._db.trainer_checks()                                                # stored, as trainer_check stores
    assert {e for e, _ in events} >= {"trainer_background_progress", "trainer_background_done"}
    # done: the next idle finds nothing to judge, and the picked line starts at once
    assert srv.rpc_trainer_background(True) == {"started": False, "checked": True}
    fam = srv.rpc_trainer_family("Ruy Lopez", "white")
    berlin = next(l for l in fam["lines"] if l["name"] == "Ruy Lopez: Berlin Defense")
    assert srv.rpc_trainer_check_line("Ruy Lopez", "white", berlin["eco"], berlin["name"]) == {"started": False, "checked": True}


def test_an_opening_with_a_scheduled_line_counts_too(srv, monkeypatch):  # noqa: F811
    events: list = []
    _setup(srv, monkeypatch, events)
    srv._db.record_trainer_run(eco="C65", name="Ruy Lopez: Berlin Defense", color="black", mode="learn", today=D0, moves=4,
                               errors=0, hints=0, ended="line_end")
    assert srv._bg_targets() == [("Ruy Lopez", "black")]
    srv._db.repertoire_save("Ruy Lopez", "white")
    assert srv._bg_targets() == [("Ruy Lopez", "white"), ("Ruy Lopez", "black")]   # the repertoire's first


def test_input_makes_it_yield_and_the_next_idle_resumes_without_judging_anything_twice(srv, monkeypatch):  # noqa: F811
    events: list = []
    searched = _setup(srv, monkeypatch, events)
    srv._db.repertoire_save("Ruy Lopez", "white")
    inner = TL.evaluate

    def evaluate(eng, board, moves, depth=TL.ENGINE_DEPTH):
        v = inner(eng, board, moves, depth)
        if len(searched) == 3:
            assert srv.rpc_trainer_background(False) == {"yielded": True}           # the user's input, mid-search
        return v
    monkeypatch.setattr(TL, "evaluate", evaluate)
    assert srv.rpc_trainer_background(True)["started"] is True
    d = _done(events)
    assert len(searched) == 3 and d[-1]["yielded"] == "input" and d[-1]["openings"] == 0   # stopped after the position in hand
    assert len(srv._db.trainer_checks()) == 3                                       # what it judged is kept
    monkeypatch.setattr(TL, "evaluate", inner)
    assert srv.rpc_trainer_background(True)["started"] is True                      # resumed
    d = _done(events)
    assert d[-1]["yielded"] is None and d[-1]["openings"] == 1
    assert len(searched) > 3 and len(searched) == len(set(searched))                # nothing judged twice
    assert srv.rpc_trainer_background(True) == {"started": False, "checked": True}


def test_it_yields_to_analysis_and_to_the_trainers_own_checks(srv, monkeypatch):  # noqa: F811
    import types
    events: list = []
    searched = _setup(srv, monkeypatch, events)
    srv._db.repertoire_save("Ruy Lopez", "white")
    srv._analysis = types.SimpleNamespace(games_pending=1)
    assert srv.rpc_trainer_background(True) == {"started": False, "busy": "analysis"}
    srv._analysis.games_pending = 0
    srv._analysis_live = types.SimpleNamespace(busy=lambda: True)                  # a live search on the Analysis board
    assert srv.rpc_trainer_background(True) == {"started": False, "busy": "analysis"}
    srv._analysis_live = types.SimpleNamespace(busy=lambda: False)
    # the picked line's check starts while it runs: it stops after the position in hand
    inner = TL.evaluate

    def evaluate(eng, board, moves, depth=TL.ENGINE_DEPTH):
        v = inner(eng, board, moves, depth)
        if len(searched) == 2:
            srv._t2_state().setdefault("line_jobs", {})[("Ruy Lopez", "white", "C65", "x")] = {"running": True}
        return v
    monkeypatch.setattr(TL, "evaluate", evaluate)
    assert srv.rpc_trainer_background(True)["started"] is True
    assert len(searched) == 2 and _done(events)[-1]["yielded"] == "trainer"
    assert srv.rpc_trainer_background(True) == {"started": False, "busy": "trainer"}
    srv._t2_state()["line_jobs"].clear()
    monkeypatch.setattr(TL, "evaluate", inner)
    assert srv.rpc_trainer_background(True)["started"] is True
    assert _done(events)[-1]["yielded"] is None and len(searched) == len(set(searched))


def test_no_engine(srv, monkeypatch):  # noqa: F811
    events: list = []
    _setup(srv, monkeypatch, events)
    patch_sidecar(monkeypatch, sidecar, "find_stockfish", lambda: None)
    assert srv.rpc_trainer_background(True) == {"started": False, "reason": "no engine"}
    assert srv.rpc_trainer_background(False) == {"yielded": False}


def test_the_live_stream_says_busy_while_it_searches(monkeypatch):
    """OPEN-6 D4 (checker D, 3): the Analysis board's live search, asked for or running, is what the background check yields to."""
    import chess
    from zugzwang.core.live_stream import LiveStream
    ls = LiveStream(lambda: object(), lambda *_: None)  # type: ignore[arg-type,return-value]
    assert ls.busy() is False
    seen: list = []
    monkeypatch.setattr(ls, "_stream", lambda *a: seen.append(ls.busy()))
    ls._search(1, chess.STARTING_FEN, 20)
    assert seen == [True] and ls.busy() is False
    ls._job = (2, chess.STARTING_FEN, 20)
    assert ls.busy() is True


def _held_runner(monkeypatch):
    """Review's position runner with each search held open until released: no engine (the three searches stand in)."""
    import threading
    runner = sidecar.FenAnalysisRunner()
    entered, release = threading.Event(), threading.Event()

    def held(*_a):
        entered.set()
        release.wait(5)
    for name in ("_do_fen", "_do_judge", "_do_threat"):
        monkeypatch.setattr(runner, name, held)
    return runner, entered, release


def _settle(runner, entered, release):
    import time
    release.set()
    for _ in range(100):
        if not runner.busy():
            return
        time.sleep(0.02)


def test_reviews_position_runner_says_busy_while_a_search_is_asked_for_or_running(monkeypatch):
    """CLEAN-1 G1 (OPEN-6 Gaps 2): a position search, a Try judgement or a threat search, asked for or running, is busy."""
    import chess
    runner, entered, release = _held_runner(monkeypatch)
    try:
        assert runner.busy() is False
        for ask in (lambda: runner.analyze(chess.STARTING_FEN), lambda: runner.judge(chess.STARTING_FEN, "e2e4"),
                    lambda: runner.threat(chess.STARTING_FEN)):
            entered.clear()
            release.clear()
            ask()
            assert runner.busy() is True                                          # asked for
            assert entered.wait(5)
            assert runner.busy() is True                                          # running
            _settle(runner, entered, release)
            assert runner.busy() is False                                         # done
    finally:
        release.set()
        runner.shutdown()


def test_the_background_check_yields_to_reviews_position_runner(srv, monkeypatch):  # noqa: F811
    """CLEAN-1 G1 (OPEN-6 Gaps 2): while Review searches a position, the background check does not start, and a running one
    yields after the position in hand; once Review is done it starts. A stand-in engine throughout."""
    import chess
    runner, entered, release = _held_runner(monkeypatch)           # its thread started before _setup's stand-ins
    events: list = []
    searched = _setup(srv, monkeypatch, events)
    srv._db.repertoire_save("Ruy Lopez", "white")
    srv._live = runner
    try:
        runner.analyze(chess.STARTING_FEN)
        assert entered.wait(5)
        assert srv.rpc_trainer_background(True) == {"started": False, "busy": "analysis"}
        _settle(runner, entered, release)
        inner = TL.evaluate

        def evaluate(eng, board, moves, depth=TL.ENGINE_DEPTH):
            v = inner(eng, board, moves, depth)
            if len(searched) == 2:
                release.clear()
                runner.analyze(chess.STARTING_FEN)                                # the user steps to a position in Review
            return v
        monkeypatch.setattr(TL, "evaluate", evaluate)
        assert srv.rpc_trainer_background(True)["started"] is True
        assert len(searched) == 2 and _done(events)[-1]["yielded"] == "analysis"
        _settle(runner, entered, release)
        monkeypatch.setattr(TL, "evaluate", inner)
        assert srv.rpc_trainer_background(True)["started"] is True                # resumed once Review is done
        assert _done(events)[-1]["yielded"] is None and len(searched) == len(set(searched))
    finally:
        release.set()
        runner.shutdown()

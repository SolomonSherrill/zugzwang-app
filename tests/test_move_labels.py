"""ANALYSIS-2 C (BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2: labels on dragged moves and in Analysis"): a dragged move,
or a move played in Analysis, is labelled by the game's classifier from the same rows the analysis loop builds; brilliant's
depth-22 checks run in the background and the label changes when they pass; no label for a move still being searched."""
from __future__ import annotations

import threading
import time

import chess
import chess.engine

from tests.test_engine_death import stockfish  # noqa: F401  (fixture)
from zugzwang.core import labelling
from zugzwang.core import label_runner as LR
from zugzwang.core import move_labels as ML
from zugzwang.core.analysis import analyze_game_plies

PGN = ('[Event "t"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O '
       '9. h3 Nb8 10. d4 Nbd7 11. Nbd2 Bb7 12. Bc2 Re8 13. Nf1 Bf8 14. Ng3 g6 15. Bg5 h6 16. Bxh6 *')


def _analysed(stockfish_path, depth=10):
    engine = chess.engine.SimpleEngine.popen_uci(stockfish_path)
    try:
        events = list(analyze_game_plies(engine, PGN, depth))
    finally:
        engine.quit()
    plies = sorted({e[3].ply: e[3] for e in events if e[0] == "ply"}.values(), key=lambda m: m.ply)
    return plies, events[-1][2]


def test_label_line_gives_the_analysis_loops_labels(stockfish):  # noqa: F811
    """The same before-searches give the same labels: the path's rows are the analysis loop's."""
    plies, final = _analysed(stockfish)
    moves = [p.played_uci for p in plies]
    start = plies[0].fen_before

    def before(j, _fen):
        return {"lines": final} if j == len(plies) else ML.before_from_row(plies[j])

    out = ML.label_line(start, moves, 0, before)
    assert [o.label for o in out] == [p.classification for p in plies]
    # as Review drags from ply 20: the stored rows before it, its own position from the stored row
    out = ML.label_line(start, moves, 20, before, rows_before=plies[:20],
                        book_open=ML.book_open_after(plies, 20))
    assert [o.index for o in out] == list(range(20, len(plies)))
    assert [o.label for o in out] == [p.classification for p in plies[20:]]


def _fake_lines(moves, j):
    """Position j's line: the rest of the game, the engine's first choice; level scores."""
    return [{"cp": 20, "mate": None, "uci": list(moves[j:j + 6]) or [], "san": []}]


MOVES = ["e2e4", "e7e5", "g1f3", "b8c6"]


def test_no_label_for_a_move_still_being_searched():
    known = {0, 1}                       # position 2 not searched yet

    def before(j, _fen):
        return ML.before_from_lines(_fake_lines(MOVES, j)) if j in known else None

    out = ML.label_line(chess.STARTING_FEN, MOVES, 0, before)
    assert [o.index for o in out] == [0]          # move 1 needs position 2
    known.add(2)
    out = ML.label_line(chess.STARTING_FEN, MOVES, 0, before)
    assert [o.index for o in out] == [0, 1]


def test_a_brilliant_appears_after_its_check(monkeypatch):
    """A candidate asks for its depth-22 search, shows its ladder label as checking, and turns brilliant once it holds."""
    def fake_brilliant(ma, after=None, *, rating=None, verify=None, declined=None, deep=None):
        if ma.played_uci != "g1f3":
            return False
        r = verify(ma)
        return r is not None and r[0] >= 0
    monkeypatch.setattr(labelling, "brilliant", fake_brilliant)

    def before(j, _fen):
        if j == len(MOVES):
            return {"lines": [{"cp": -20, "mate": None, "uci": ["d2d4"], "san": []}]}
        return ML.before_from_lines(_fake_lines(MOVES, j))

    needs = ML.Needs()
    out = ML.label_line(chess.STARTING_FEN, MOVES, 0, before, needs=needs)
    third = out[2]
    assert third.label == "best" and third.checking
    assert needs.items == [("verify", ML.positions(chess.STARTING_FEN, MOVES)[2], "g1f3")]
    checks = {needs.items[0]: (35, None)}
    out = ML.label_line(chess.STARTING_FEN, MOVES, 0, before, checks=checks)
    assert out[2].label == "brilliant" and not out[2].checking
    # a failed search proves nothing, and is not asked for again
    needs = ML.Needs()
    failed = {("verify", ML.positions(chess.STARTING_FEN, MOVES)[2], "g1f3"): ML.FAILED}
    out = ML.label_line(chess.STARTING_FEN, MOVES, 0, before, checks=failed, needs=needs)
    assert out[2].label == "best" and not out[2].checking and needs.items == []


def test_the_runner_labels_as_positions_arrive_and_after_the_check(monkeypatch):
    gate = {i: threading.Event() for i in range(len(MOVES) + 1)}
    fens = ML.positions(chess.STARTING_FEN, MOVES)

    def fake_search(_engine, fen, depth=ML.DEPTH):
        j = fens.index(fen)
        gate[j].wait(5)
        if j == len(MOVES):
            return [{"cp": -20, "mate": None, "uci": ["d2d4"], "san": []}]
        return _fake_lines(MOVES, j)
    monkeypatch.setattr(ML, "search_position", fake_search)

    def fake_brilliant(ma, after=None, *, rating=None, verify=None, declined=None, deep=None):
        r = verify(ma) if ma.played_uci == "g1f3" else None
        return r is not None
    monkeypatch.setattr(labelling, "brilliant", fake_brilliant)
    monkeypatch.setattr(ML, "verification_search", lambda _e, _f, _u, _c=None: (40, None))

    events: list[dict] = []
    bg: list = []
    runner = LR.LabelRunner(lambda: object(), lambda name, d: events.append(d), lambda: None,
                            lambda screen, fn: bg.append((screen, fn)))

    def labels():
        return {la["index"]: la for la in (events[-1]["labels"] if events else [])}

    try:
        runner.request(LR.Job(key="k", screen="review", start_fen=chess.STARTING_FEN, moves=MOVES, from_index=0,
                              rows=[], book_open=True, ratings=None))
        gate[0].set()
        time.sleep(0.3)
        assert 0 not in labels()                  # position 1 still being searched
        gate[1].set()
        _until(lambda: 0 in labels())
        assert labels()[0]["label"] == "best" and 1 not in labels()
        for j in range(2, len(MOVES) + 1):
            gate[j].set()
        _until(lambda: events[-1]["done"])
        assert labels()[2] == {"index": 2, "label": "best", "checking": True}
        assert [s for s, _ in bg] == ["review"]
        assert bg[0][1](object(), lambda: False) is True       # the live engine runs the check
        _until(lambda: labels()[2]["label"] == "brilliant")
        assert labels()[2]["checking"] is False
    finally:
        runner.shutdown()


def test_analysis_checks_run_at_once_on_the_label_engine(monkeypatch):
    """OPEN-2 E1 (owner, 2026-11-30): Analysis's depth-22 check runs on the label worker's own engine as soon as no label
    line waits, not behind the live lines (ANALYSIS-2 waited for depth 24: p50 21.5 s); it yields to a label line."""
    fens = ML.positions(chess.STARTING_FEN, MOVES)

    def fake_search(_engine, fen, depth=ML.DEPTH):
        j = fens.index(fen)
        if j == len(MOVES):
            return [{"cp": -20, "mate": None, "uci": ["d2d4"], "san": []}]
        return _fake_lines(MOVES, j)
    monkeypatch.setattr(ML, "search_position", fake_search)

    def fake_brilliant(ma, after=None, *, rating=None, verify=None, declined=None, deep=None):
        r = verify(ma) if ma.played_uci == "g1f3" else None
        return r is not None
    monkeypatch.setattr(labelling, "brilliant", fake_brilliant)
    engines: list = []
    cancelled: list = []

    def fake_verify(engine, _f, _u, is_cancelled=None):
        engines.append(engine)
        cancelled.append(is_cancelled())
        return (40, None)
    monkeypatch.setattr(ML, "verification_search", fake_verify)
    events: list[dict] = []
    label_engine = object()
    holder: dict = {}

    def background(screen, fn):                    # as sidecar/main.py's _label_background routes it
        assert screen == "analysis"
        holder["runner"].submit_check(fn)
    runner = holder["runner"] = LR.LabelRunner(lambda: label_engine, lambda name, d: events.append(d), lambda: None,
                                               background)

    def labels():
        return {la["index"]: la for la in (events[-1]["labels"] if events else [])}
    try:
        runner.request(LR.Job(key="a", screen="analysis", start_fen=chess.STARTING_FEN, moves=MOVES, from_index=0,
                              rows=[], book_open=True, ratings=None))
        _until(lambda: 2 in labels() and labels()[2]["label"] == "brilliant" and not labels()[2]["checking"])
        assert engines == [label_engine]           # on the label engine, with nothing else to drive it
        assert cancelled == [False]                # no label line waited
        assert not runner.bg.pending()
    finally:
        runner.shutdown()


def test_a_check_on_the_label_engine_yields_to_a_label_line():
    runner = LR.LabelRunner(lambda: object(), lambda name, d: None, lambda: None, lambda s, fn: None)
    seen = []

    def fn(_engine, busy):
        seen.append(busy())
        return not busy()
    with runner._lock:
        runner._jobs["waiting"] = None            # a label line waits
    runner.bg.submit(fn)
    runner._run_check()
    assert seen == [True] and runner.bg.pending()  # stopped, kept first
    with runner._lock:
        runner._jobs.clear()
    runner._run_check()
    assert seen == [True, False] and not runner.bg.pending()


def test_the_background_slot_yields_to_the_live_lines():
    slot = LR.Background()
    calls = []

    def fn(_engine, busy):
        calls.append(busy())
        return not busy()
    slot.submit(fn)
    slot.run_one(object(), lambda: True)          # the live lines want the engine: stopped, kept first
    assert slot.pending()
    slot.run_one(object(), lambda: False)
    assert not slot.pending() and calls == [True, False]


def test_the_live_search_keeps_its_depth_14_answer(stockfish):  # noqa: F811
    from zugzwang.core.live_stream import LiveStream
    live14 = LR.Live14()
    seen = threading.Event()
    stream = LiveStream(lambda: chess.engine.SimpleEngine.popen_uci(stockfish),
                        lambda name, d: seen.set() if d.get("final") else None, live14=live14)
    try:
        stream.request(chess.STARTING_FEN, 15)
        assert seen.wait(60)
        lines = live14.get(chess.STARTING_FEN)
        assert lines is not None and len(lines) == 3
        assert all(len(ln["uci"]) > 6 for ln in lines)       # the stored PV length, not the panel's six
    finally:
        stream.shutdown()


def _until(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


def test_user_rating_is_the_most_played():
    assert LR.user_rating([{"games": 3, "rating": 1500}, {"games": 40, "rating": 900}]) == 900
    assert LR.user_rating([]) is None


def test_a_drawn_position_with_moves_is_searched_as_the_analysis_loop_does(stockfish):  # noqa: F811
    """Only a position with no legal move goes unsearched (check-C round 1: insufficient material still has lines)."""
    engine = chess.engine.SimpleEngine.popen_uci(stockfish)
    try:
        fen = "4k3/8/8/1p6/8/2N5/8/4K3 w - - 0 1"
        moves = ["c3b5", "e8e7", "b5d4"]
        fens = ML.positions(fen, moves)
        searched = {f: ML.search_position(engine, f, depth=8) for f in fens}
    finally:
        engine.quit()
    assert all(searched[f] for f in fens)                       # every position scored, the drawn ones too

    def before(j, f):
        return {"lines": searched[f]} if j == len(moves) else ML.before_from_lines(searched[f])
    out = ML.label_line(fen, moves, 0, before)
    assert [o.index for o in out] == [0, 1, 2] and all(o.label for o in out)


def test_a_newer_line_under_the_same_key_replaces_the_older(monkeypatch):
    started = threading.Event()
    release = threading.Event()

    def slow_search(_engine, fen, depth=ML.DEPTH):
        started.set()
        release.wait(5)
        return [{"cp": 0, "mate": None, "uci": [], "san": []}]
    monkeypatch.setattr(ML, "search_position", slow_search)
    runner = LR.LabelRunner(lambda: object(), lambda name, d: None, lambda: None, lambda s, fn: None)
    try:
        job = lambda k, mv: LR.Job(key=k, screen="analysis", start_fen=chess.STARTING_FEN, moves=mv,   # noqa: E731
                                   from_index=0, rows=[], book_open=True, ratings=None)
        runner.request(job("r1:v1@1", ["e2e4"]))
        assert started.wait(5)
        runner.request(job("r1:v1@2", ["d2d4"]))
        runner.request(job("r1:v1@3", ["c2c4"]))
        with runner._lock:
            assert list(runner._jobs) == ["r1:v1@3"]               # @2 dropped, never served
        assert runner._newer_waiting("r1:v1@1")                      # the line in flight gives way
    finally:
        release.set()
        runner.shutdown()


# ---------------------------------------------------------------- EFFECTS-3 D: Analysis's "what the move does" line

E3 = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"]


def _e3_runner(monkeypatch, screen):
    fens = ML.positions(chess.STARTING_FEN, E3)
    monkeypatch.setattr(ML, "search_position", lambda _e, fen, depth=ML.DEPTH: _fake_lines(E3, fens.index(fen)))
    monkeypatch.setattr(labelling, "brilliant", lambda ma, after=None, *, rating=None, verify=None, declined=None, deep=None: False)
    events: list[dict] = []
    runner = LR.LabelRunner(lambda: object(), lambda name, d: events.append(d), lambda: None, lambda s, fn: None)
    runner.request(LR.Job(key="e3", screen=screen, start_fen=chess.STARTING_FEN, moves=E3, from_index=0,
                          rows=[], book_open=False, ratings=None))
    return runner, events, fens


def test_analysis_labels_carry_the_line_the_core_gives(monkeypatch):
    """EFFECTS-3 D: in Analysis a labelled move carries move_effects.line's line from its depth-14 search (the line after it,
    the top line of the position it leads to), the move before's capture square passed on; Review's labels carry none."""
    from zugzwang.core.move_effects.line import move_line
    from zugzwang.core.review_extras import phase_of_plies
    runner, events, fens = _e3_runner(monkeypatch, "analysis")
    try:
        _until(lambda: events and events[-1]["done"])
        labels = {la["index"]: la for la in events[-1]["labels"]}
        phases = phase_of_plies(fens[:-1])
        # no line while (or where) the position after has no searched line, as Review's (the game's last move here)
        want = {i: (move_line(fens[i], E3[i], after, phases[i], None, False) if (after := _fake_lines(E3, i + 1)[0]["uci"]) else None)
                for i in range(len(E3)) if i in labels}
        assert any(want.values())
        assert {i: la.get("line") for i, la in labels.items()} == want
        assert labels[3]["line"] == "defends your pawn and develops your knight"
    finally:
        runner.shutdown()
    runner, events, _ = _e3_runner(monkeypatch, "review")
    try:
        _until(lambda: events and events[-1]["done"])
        assert events[-1]["labels"] and not any("line" in la for la in events[-1]["labels"])
    finally:
        runner.shutdown()


def test_no_line_on_a_book_move_or_in_a_phase_not_shown(monkeypatch):
    from zugzwang.core.move_effects import line as L
    runner, events, _ = _e3_runner(monkeypatch, "analysis")
    try:
        _until(lambda: events and events[-1]["done"])
        j = LR.Job(key="e3b", screen="analysis", start_fen=chess.STARTING_FEN, moves=E3, from_index=0, rows=[],
                   book_open=False, ratings=None)
        book = type("La", (), {"label": "book", "checking": False})()
        good = type("La", (), {"label": "good", "checking": False})()
        assert runner._effects_line(j, 3, book) is None
        assert runner._effects_line(j, 3, good) == "defends your pawn and develops your knight"
        monkeypatch.setattr(L, "SHOWN_PHASES", frozenset())
        j.effects.clear()
        assert runner._effects_line(j, 3, good) is None
    finally:
        runner.shutdown()

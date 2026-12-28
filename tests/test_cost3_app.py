"""COST-3 C (EXPLANATIONS.md "COST-3"; owner, 2026-12-07: "go"): the move's cost in the
sidecar. With no set on, both methods answer "not available" (which build shows which set: test_cost6_app.py); with COST-3's sets on, a dev build
answers at once where no search is needed, else "pending" and then a `move_cost` event from the cost runner's own thread and engine
(here a stub: no Stockfish). Constructed positions only (the test is published)."""
from __future__ import annotations

import importlib.util
import time
from pathlib import Path

import chess
import chess.engine
import pytest

import zugzwang.config as C
from zugzwang.core.db.model import MoveAnalysis

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_cost3", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

from features import common  # noqa: E402
from features import cost as FC  # noqa: E402
from zugzwang.core.cost import cards as CA  # noqa: E402
from zugzwang.core.cost import events as EV  # noqa: E402
from zugzwang.core.cost import tactics as TA  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402

#: tests/test_cost3_core.py's position: 1. Qe3, his blunder, lets 1... Rae8 hit the queen; when it moves, the knight on c3 falls
ROOT = "r4rk1/pp3ppp/8/8/1b1Q4/2N5/P4PPP/6K1 w - - 0 1"
SENTENCE = "1. Qe3 lets Black hit your queen on the e-file (1... Rae8): when it moves, you lose your knight on c3 (2... Bxc3)."


@pytest.fixture(autouse=True)
def _switches(monkeypatch):
    monkeypatch.setattr(EV, "CAP", True)
    monkeypatch.setattr(TA, "TRIGGER", True)
    monkeypatch.setattr(CA, "NEAR", False)                   # COST-3's own texts; COST-6 F's rules: tests/test_cost6_cells.py


class FakeEngine:
    """Black six pawns up wherever it is asked (the side to move's view); counts its searches."""

    def __init__(self):
        self.searches = 0

    def configure(self, _opts):
        pass

    def analyse(self, board, limit, game=None):
        self.searches += 1
        return {"score": chess.engine.PovScore(chess.engine.Cp(-600 if board.turn == chess.WHITE else 600), board.turn)}

    def quit(self):
        pass


@pytest.fixture
def replies(monkeypatch):
    got = []
    monkeypatch.setattr(common, "_reply", lambda rid, result: got.append(("ok", rid, result)))
    monkeypatch.setattr(common, "_reply_error", lambda rid, msg: got.append(("error", rid, msg)))
    return got


@pytest.fixture
def server(tmp_path, monkeypatch):
    db = Database(tmp_path / "c.db")
    b = chess.Board(ROOT)
    pgn = f'[Event "t"]\n[SetUp "1"]\n[FEN "{ROOT}"]\n[Result "*"]\n\n1. Qe3 Rae8 *\n'
    gid = db.save_game(played_at="2026-12-07T00:00:00", player_color="white", skill_level=0, result="*",
                       termination="unterminated", move_count=2, pgn=pgn, final_fen=b.fen(), source="imported")
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    rows = [("d4e3", "blunder", "d4d3 a8e8 c3e4", (-150, None), (-500, None)), ("a8e8", "best", "a8e8 e3f4 b4c3", (500, None), (500, None))]
    plies = []
    for i, (mv, cls, pv, sb, sa) in enumerate(rows):
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=pv.split()[0], pv_uci=pv,
            score_before_cp=sb[0], score_before_mate=sb[1], score_after_cp=sa[0], score_after_mate=sa[1],
            second_best_uci=None, second_best_cp=None, second_best_mate=None, classification=cls, is_book=False,
            lines=[{"cp": sb[0], "mate": None, "uci": pv.split(), "san": []}]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies)
    s = object.__new__(sidecar.Server)
    s._db = db
    s._db_path = tmp_path / "c.db"
    events = []
    eng = FakeEngine()
    s._cost = FC.CostRunner(engine_starter=lambda: eng, emit=lambda name, data: events.append((name, data)))
    yield s, gid, events, eng
    s._cost.shutdown()
    db.close()


def _until(cond, s=5.0):
    t = time.monotonic() + s
    while time.monotonic() < t:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_the_switch_follows_the_build():
    """Every set is on in every build (SHIP-2 C; which build shows what: tests/test_cost6_app.py)."""
    assert C.COST_M is C.COST_L is True
    assert C.COST_ENABLED is True
    assert "export const SHOW_COST: boolean = true" in (_REPO / "desktop/src/lib/build.ts").read_text()


def test_the_methods_are_named_and_exist():
    names = {m[4:] for m in dir(sidecar.Server) if m.startswith("rpc_")}
    assert FC.COST_METHODS == {"move_cost", "move_cost_line"} <= names
    assert {m[4:] for m in vars(FC.CostMixin) if m.startswith("rpc_")} == FC.COST_METHODS


@pytest.mark.parametrize("method,params", [
    ("move_cost", {"gameId": 1, "ply": 0, "key": "k"}),
    ("move_cost_line", {"key": "k", "startFen": ROOT, "moves": ["d4e3"], "index": 0, "label": "blunder"}),
])
def test_the_switch_off_answers_not_available(monkeypatch, replies, server, method, params):
    srv, _gid, events, eng = server
    monkeypatch.setattr(C, "COST_ENABLED", False)
    srv._handle_request({"id": 7, "method": method, "params": params})
    assert replies == [("error", 7, "The move's cost is not available in this build of Zugzwang.")]
    assert events == [] and eng.searches == 0


def test_the_switch_off_leaves_explain_move_as_it_was(monkeypatch, server):
    """explain_move's answer is the same with the switch off or on (the cost is its own method)."""
    srv, gid, _events, _eng = server
    on = srv.rpc_explain_move(gid, 0)
    monkeypatch.setattr(C, "COST_ENABLED", False)
    assert srv.rpc_explain_move(gid, 0) == on


def test_a_dev_build_answers_pending_then_the_event(server):
    """No card waits on the engine: the answer is at once ("pending"), the texts come as an event from the runner's thread."""
    srv, gid, events, eng = server
    got = srv.rpc_move_cost(gid, 0, "r:1")
    assert got == {"key": "r:1", "pending": True}
    assert _until(lambda: events)
    name, data = events[0]
    assert name == "move_cost" and data["key"] == "r:1"
    assert data["sentence"] == SENTENCE
    assert data["line"] is None             # decided: the cost alone would repeat the card's sentence under it
    assert eng.searches == 1                 # the punishment's end read only
    # known now: at once, no search
    assert srv.rpc_move_cost(gid, 0, "r:2") == {"key": "r:2", **{k: data[k] for k in ("sentence", "line", "lineBody", "form", "marks", "instead")}}
    assert eng.searches == 1


def test_no_line_where_todays_card_names_a_mate():
    """Decided: where today's card names a mate, the good-and-bad line (read without today's card) is not said beside it."""
    from zugzwang.core.cost import item as IT
    from tests.test_cost3_core import black_up_six, game
    it = IT.fill(IT.read_item(game("inaccuracy"), 41, None, "white", None), end_search=black_up_six)
    assert IT.say(it)["line"]
    it = IT.fill(IT.read_item(game("inaccuracy"), 41, None, "white", "This allows mate in 6."), end_search=black_up_six)
    s = IT.say(it)
    assert s["line"] is None and s["form"] == "no cost (today's card names a mate)"


def test_the_opponents_move_says_nothing(server):
    srv, gid, events, eng = server
    assert srv.rpc_move_cost(gid, 1, "r:3") == {"key": "r:3", "none": True}
    assert events == [] and eng.searches == 0


def test_analysis_line_from_the_label_workers_searches(server):
    srv, _gid, events, _eng = server
    b = chess.Board(ROOT)
    after = b.copy()
    after.push_uci("d4e3")
    found = {b.fen(): [{"cp": -150, "mate": None, "uci": ["d4d3", "a8e8", "c3e4"]}],
             after.fen(): [{"cp": 500, "mate": None, "uci": ["a8e8", "e3f4", "b4c3"]}]}
    srv._labels = type("L", (), {"searched": staticmethod(lambda fen: found.get(fen))})()
    got = srv.rpc_move_cost_line("a:1", ROOT, ["d4e3"], 0, "blunder")
    assert got == {"key": "a:1", "pending": True}
    assert _until(lambda: events)
    data = events[0][1]
    assert data["line"] == ("1. Qe3 lets them hit your queen on the e-file (1... Rae8): when it moves, you lose your knight on c3 "
                            "(2... Bxc3).")
    assert data["lineBody"] == ("lets them hit your queen on the e-file (1... Rae8): when it moves, you lose your knight on c3 "
                                "(2... Bxc3)")
    assert srv.rpc_move_cost_line("a:2", ROOT, ["d4e3"], 0, "best") == {"key": "a:2", "none": True}


def test_analysis_without_its_searches_searches_them(server, monkeypatch):
    """Checker C: a saved board's labels come back final without their searches; the runner searches the positions itself (at
    the label worker's depth, on its own engine), then reads the line, and answers by the event."""
    from zugzwang.core import move_labels as ML
    srv, _gid, events, _eng = server
    b = chess.Board(ROOT)
    after = b.copy()
    after.push_uci("d4e3")
    lines = {b.fen(): [{"cp": -150, "mate": None, "uci": ["d4d3", "a8e8", "c3e4"]}],
             after.fen(): [{"cp": 500, "mate": None, "uci": ["a8e8", "e3f4", "b4c3"]}]}
    asked = []
    import threading

    def search(engine, fen, depth=ML.DEPTH):
        asked.append((fen, engine is srv._cost._engine, threading.current_thread().name, depth))
        return lines[fen]
    monkeypatch.setattr(ML, "search_position", search)
    # one searched by the label worker, the other not: only the missing one is searched, on the runner's thread and engine
    srv._labels = type("L", (), {"searched": staticmethod(lambda fen: lines[fen] if fen == b.fen() else None)})()
    assert srv.rpc_move_cost_line("a:3", ROOT, ["d4e3"], 0, "blunder") == {"key": "a:3", "pending": True}
    assert _until(lambda: events)
    assert asked == [(after.fen(), True, "move-cost", ML.DEPTH)]
    assert events[0][1]["lineBody"].startswith("lets them hit your queen")


def test_none_is_kept(server, monkeypatch):
    """A move with nothing to say, found by the runner after its searches, is answered "none" again without a search."""
    from zugzwang.core import move_labels as ML
    srv, gid, events, eng = server
    monkeypatch.setattr(ML, "search_position", lambda engine, fen, depth=ML.DEPTH: [])
    srv._labels = type("L", (), {"searched": staticmethod(lambda fen: None)})()
    assert srv.rpc_move_cost_line("a:5", ROOT, ["d4e3"], 0, "blunder")["pending"]
    assert _until(lambda: events)
    assert events[0][1] == {"key": "a:5", "none": True}
    assert srv.rpc_move_cost_line("a:6", ROOT, ["d4e3"], 0, "blunder") == {"key": "a:6", "none": True}
    assert srv.rpc_move_cost(gid, 1, "r:7") == {"key": "r:7", "none": True}       # the opponent's move
    assert len(events) == 1 and eng.searches == 0


def test_none_at_once_is_kept(server, monkeypatch):
    """Checker C round 3: a "none" found at once (`_cost_answer`: both searches there, nothing to say) is kept: asked again, the move
    is not read again."""
    from zugzwang.core.cost import item as IT
    srv, _gid, events, _eng = server
    b = chess.Board(ROOT)
    calls = []
    real = IT.line_item
    monkeypatch.setattr(IT, "line_item", lambda *a, **k: calls.append(1) or real(*a, **k))
    # the position after the move has no line to read: nothing to say
    srv._labels = type("L", (), {"searched": staticmethod(lambda fen: [{"cp": 0, "mate": None, "uci": [] if fen != b.fen() else ["d4d3"]}])})()
    assert srv.rpc_move_cost_line("a:8", ROOT, ["d4e3"], 0, "blunder") == {"key": "a:8", "none": True}
    assert srv.rpc_move_cost_line("a:9", ROOT, ["d4e3"], 0, "blunder") == {"key": "a:9", "none": True}
    assert calls == [1] and events == []


def test_analysis_a_good_label_asks_nothing(server):
    srv, _gid, events, eng = server
    srv._labels = type("L", (), {"searched": staticmethod(lambda fen: None)})()
    assert srv.rpc_move_cost_line("a:4", ROOT, ["d4e3"], 0, "best") == {"key": "a:4", "none": True}
    assert events == [] and eng.searches == 0


def test_a_failed_read_is_an_event_with_the_error(server):
    srv, gid, events, eng = server

    def boom(*_a, **_k):
        raise RuntimeError("engine gone")
    eng.analyse = boom
    assert srv.rpc_move_cost(gid, 0, "r:9")["pending"]
    assert _until(lambda: events)
    assert events[0][1] == {"key": "r:9", "error": "engine gone"}

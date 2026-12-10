"""WHY-NOW-2 E (EXPLANATIONS.md "WHY-NOW-2", Y7): "why it works now" in the sidecar. With the switch off (config.WHY_NOW_SETS empty;
on in every build since SHIP-1 Z4) it answers "not available"; on, it answers at once where the move has no item ("none"), else "pending" and then a `move_why_now` event
from the runner's own thread and engine (here a stub: no Stockfish). A constructed game (the test is published): their 30... Nc4 takes
the knight off the a-file, and 31. Ra8# is mate (illegal before their move: the knight on a5 blocked the file)."""
from __future__ import annotations

import importlib.util
import time
from pathlib import Path

import chess
import chess.engine
import pytest

import zugzwang.config as C
from zugzwang.core.db.model import MoveAnalysis

_REPO = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_whynow2", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

from features import common  # noqa: E402
from features import whynow as FW  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402
from zugzwang.core.why_now import item as IT  # noqa: E402

ROOT = "6k1/5ppp/8/n7/8/8/8/R5K1 b - - 0 30"
SENTENCE = "Their 30... Nc4 opened the a-file for your rook on a1, so 31. Ra8# is now mate on the back rank."


class FakeEngine:
    """Mate in 1 for the side to move wherever it is asked; counts its searches."""

    def __init__(self):
        self.searches = 0

    def configure(self, _opts):
        pass

    def analyse(self, board, limit, game=None, root_moves=None):
        self.searches += 1
        mv = root_moves[0] if root_moves else next(iter(board.legal_moves))
        return {"score": chess.engine.PovScore(chess.engine.Mate(1), board.turn), "pv": [mv]}

    def quit(self):
        pass


@pytest.fixture
def replies(monkeypatch):
    got = []
    monkeypatch.setattr(common, "_reply", lambda rid, result: got.append(("ok", rid, result)))
    monkeypatch.setattr(common, "_reply_error", lambda rid, msg: got.append(("error", rid, msg)))
    return got


@pytest.fixture
def server(tmp_path):
    db = Database(tmp_path / "w.db")
    b = chess.Board(ROOT)
    pgn = f'[Event "t"]\n[SetUp "1"]\n[FEN "{ROOT}"]\n[Result "1-0"]\n\n30... Nc4 31. Ra8# 1-0\n'
    gid = db.save_game(played_at="2026-12-09T00:00:00", player_color="white", skill_level=0, result="1-0",
                       termination="checkmate", move_count=2, pgn=pgn, final_fen=b.fen(), source="imported")
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    rows = [("a5c4", "blunder", "a5c6 a1a8", (-300, None), (None, -1)), ("a1a8", "best", "a1a8", (None, 1), (None, 0))]
    plies = []
    for i, (mv, cls, pv, sb, sa) in enumerate(rows):
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=pv.split()[0], pv_uci=pv,
            score_before_cp=sb[0], score_before_mate=sb[1], score_after_cp=sa[0], score_after_mate=sa[1],
            second_best_uci=None, second_best_cp=None, second_best_mate=None, classification=cls, is_book=False,
            lines=[{"cp": sb[0], "mate": sb[1], "uci": pv.split(), "san": []}]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies)
    s = object.__new__(sidecar.Server)
    s._db = db
    s._db_path = tmp_path / "w.db"
    events = []
    eng = FakeEngine()
    s._why_now = FW.WhyNowRunner(engine_starter=lambda: eng, emit=lambda name, data: events.append((name, data)))
    yield s, gid, events, eng
    s._why_now.shutdown()
    db.close()


def _until(cond, s=5.0):
    t = time.monotonic() + s
    while time.monotonic() < t:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_the_method_is_named_and_exists():
    names = {m[4:] for m in dir(sidecar.Server) if m.startswith("rpc_")}
    assert FW.WHY_NOW_METHODS == {"move_why_now"} <= names
    assert {m[4:] for m in vars(FW.WhyNowMixin) if m.startswith("rpc_")} == FW.WHY_NOW_METHODS
    assert "export const SHOW_WHY_NOW: boolean = true" in (_REPO / "desktop/src/lib/build.ts").read_text()     # SHIP-1 Z4


def test_with_the_switch_off_it_answers_not_available(monkeypatch, replies, server):
    srv, gid, events, eng = server
    monkeypatch.setattr(C, "WHY_NOW_SETS", frozenset())
    srv._handle_request({"id": 7, "method": "move_why_now", "params": {"gameId": gid, "ply": 1, "key": "k"}})
    assert replies == [("error", 7, "Why it works now is not available in this build of Zugzwang.")]
    assert events == [] and eng.searches == 0


def test_with_the_switch_on_it_answers_pending_then_the_event(server):
    """No card waits on the engine: "pending" at once, the sentence and its marks as an event; then known, with no search."""
    srv, gid, events, eng = server
    assert srv.rpc_move_why_now(gid, 1, "w:1") == {"key": "w:1", "pending": True}
    assert _until(lambda: events)
    name, data = events[0]
    assert name == "move_why_now" and data["key"] == "w:1"
    assert data["sentence"] == SENTENCE and data["kind"] == "G"
    assert data["marks"] == {"their": "a5c4", "red": [], "yellow": "a5", "check": [["a8", "g8"]]}
    n = eng.searches
    assert data["uci"] == "a1a8"
    assert srv.rpc_move_why_now(gid, 1, "w:2") == {"key": "w:2", "sentence": SENTENCE, "marks": data["marks"], "kind": "G", "uci": "a1a8"}
    assert eng.searches == n


def test_their_move_and_a_set_not_shown_say_nothing(server, monkeypatch):
    srv, gid, events, eng = server
    assert srv.rpc_move_why_now(gid, 0, "w:3") == {"key": "w:3", "none": True}
    monkeypatch.setattr(C, "WHY_NOW_SETS", frozenset({"C"}))
    srv._why_now.answers.clear()
    assert srv.rpc_move_why_now(gid, 1, "w:4") == {"key": "w:4", "none": True}
    assert events == [] and eng.searches == 0


def test_the_item_reads_the_stored_mate(server):
    srv, gid, _events, _eng = server
    run = srv._db.load_review_run(gid, None)
    by_ply = {ma.ply: ma for ma in srv._db.load_move_analyses(run.id)}
    it = IT.read_item(by_ply, 1, run.final_lines, "white", frozenset({"G", "C"}))
    assert it["kind"] == "G" and it["stored_mate"] == 1 and it["tactic"]["kind"] == "mate"


def test_a_missed_chance_carries_the_missed_moves_line():
    out = FW.present({"sentence": "s", "marks": {"their": "a5c4", "red": [], "yellow": None, "check": []}},
                     {"kind": "C", "uci": "a1a8", "fen": "6k1/5ppp/8/8/2n5/8/8/R5K1 w - - 0 31", "line": ["a1a8"]})
    assert out["line"] == {"root": "before", "startFen": "6k1/5ppp/8/8/2n5/8/8/R5K1 w - - 0 31", "ucis": ["a1a8"], "sans": ["Ra8#"],
                           "depth": None, "label": "Show the tactic"}
    assert "line" not in FW.present({"sentence": "s", "marks": {}}, {"kind": "G", "uci": "a1a8"})

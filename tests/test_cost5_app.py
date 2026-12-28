"""COST-5 E (EXPLANATIONS.md "COST-5"): a middlegame mistake's sentence in the app's builder and the sidecar's cost runner, in every build since COST-6 E.
Constructed positions, canned searches (no Stockfish; the test is published)."""
from __future__ import annotations

import time
from pathlib import Path

import chess
import chess.engine
import pytest

from tests.test_cost3_app import FC
from zugzwang.core import review_extras as RE
from zugzwang.core.cost import item as IT
from zugzwang.core.db.model import MoveAnalysis

_REPO = Path(__file__).resolve().parents[1]
#: test_cost5.py's position: from b4 the queen no longer guards d3
GUARD = "6k1/5ppp/1p6/2n5/8/2Q5/5PPP/4R1K1 w - - 0 1"
SENTENCE = "1. Qb4 stops guarding d3, which allows 1... Nd3, forking your queen and your rook."


@pytest.fixture(autouse=True)
def _middlegame(monkeypatch):
    monkeypatch.setattr(RE, "phase_of_plies", lambda fens: ["middlegame"] * len(fens))


def by_ply(label: str = "blunder", reply: str = "c5d3", reply_label: str = "best") -> dict:
    b = chess.Board(GUARD)
    out = {}
    for i, (mv, cls, pv, sb, sa) in enumerate([("c3b4", label, "c3d4 c5e6", 300, -300), (reply, reply_label, "c5d3 b4b3 d3e1", 300, 300)]):
        out[i] = MoveAnalysis(ply=i, fen_before=b.fen(), played_uci=mv, best_uci=pv.split()[0], pv_uci=pv, score_before_cp=sb,
                              score_before_mate=None, score_after_cp=sa, score_after_mate=None, second_best_uci=None, second_best_cp=None,
                              second_best_mate=None, classification=cls, is_book=False,
                              lines=[{"cp": sb, "mate": None, "uci": pv.split(), "san": []}])
        b.push_uci(mv)
    return out


def search(board: chess.Board, move=None) -> dict:
    """Black wins with the fork after Qb4 only; else White is up."""
    after = board.piece_type_at(chess.B4) == chess.QUEEN
    if after:
        return {"cp": 300, "mate": None, "pv": ["c5d3", "b4b3", "d3e1"]}
    return {"cp": -300, "mate": None, "pv": [move.uci() if move else next(iter(board.legal_moves)).uci()]}


def ends(board: chess.Board):
    return 0, None


def test_the_sentence_waits_for_its_test_then_is_said():
    it = IT.read_item(by_ply(), 0, None, "white", None)
    assert it["sets"] == ["M5", "L"]
    assert IT.needs_test(it) and IT.pending(it)
    assert IT.say(it)["sentence"] is None                    # without its test it says less, never more
    s = IT.say(IT.fill(it, ends, ends, search))
    assert s["sentence"] == SENTENCE
    assert s["marks"]["red"] == ["b4", "e1"] or sorted(s["marks"]["red"]) == ["b4", "e1"]
    assert not IT.needs_test(it)


def test_what_was_there_already_is_not_said():
    it = IT.read_item(by_ply(), 0, None, "white", None)
    s = IT.say(IT.fill(it, ends, ends, lambda b, m=None: {"cp": 300, "mate": None, "pv": ["c5d3", "g1f1", "d3e1"]}))
    assert s["sentence"] is None and s["marks"] is None


def test_who_and_when(monkeypatch):
    """Not an inaccuracy (I5 is measured, never shown), not an explained mistake, not another phase, not the opponent's move; an
    adjacent reply labelled an error says nothing and asks no engine."""
    assert "M5" not in IT.read_item(by_ply("inaccuracy"), 0, None, "white", None)["sets"]
    assert "M5" not in IT.read_item(by_ply(), 0, None, "white", "This drops the queen and the rook.")["sets"]
    assert IT.read_item(by_ply(), 0, None, "black", None) is None
    assert not IT.needs_test(IT.read_item(by_ply(reply_label="mistake"), 0, None, "white", None))
    monkeypatch.setattr(RE, "phase_of_plies", lambda fens: ["endgame"] * len(fens))
    assert "M5" not in IT.read_item(by_ply(), 0, None, "white", None)["sets"]


def test_the_set_off_leaves_the_item_as_it_was(monkeypatch):
    monkeypatch.setattr(IT, "SETS", frozenset({"M", "L"}))
    it = IT.read_item(by_ply(), 0, None, "white", None)
    assert it["sets"] == ["L"] and "m5" not in it and not IT.needs_test(it)


def test_analysis_says_it_after_the_moves_name():
    b = chess.Board(GUARD)
    before = [{"cp": 300, "mate": None, "uci": ["c3d4", "c5e6"]}]
    after = [{"cp": 300, "mate": None, "uci": ["c5d3", "b4b3", "d3e1"]}]
    it = IT.line_item(b.fen(), "c3b4", "blunder", before, after, "middlegame")
    out = FC.present({"item": it}, IT.say(IT.fill(it, ends, ends, search)))
    assert out["lineBody"] == SENTENCE[len("1. Qb4 "):-1]


@pytest.mark.parametrize("today, instead", [
    ("This allows Black to win a knight: 1...Qxd5.", True),
    ("This drops the knight on d5 — Qxd5 takes it.", True),
    ("This lets Black win your knight: 1...Qxd5.", True),
    ("Qxd5 would have won a knight.", False),
    ("This drops the knight on d5 — Qxd5 takes it, though the position was lost either way.", True),        # SHIP-2 C2: one sentence per capture
    ("Black now wins your knight, starting with 1...Qxd5.", True),
    ("This allows mate in 3.", False),
    (None, False)])
def test_a_capture_todays_card_names_is_said_once(today, instead):
    """Checker E: "This allows Black to win a knight: 1...Qxd5." then "1. Nd5 puts your knight where 1... Qxd5 wins it." says it twice; a card
    that says anything else keeps its place."""
    m5 = {"fen": "3qk3/pp3ppp/4p3/8/8/2N5/PPP2PPP/4K3 w - - 0 1", "uci": "c3d5", "after": ["d8d5", "a2a3", "e8f8"]}
    said = {"sentence": "1. Nd5 puts your knight where 1... Qxd5 wins it.", "won": {"type": chess.KNIGHT}}
    assert IT.restates({"today": today, "m5": m5, "m5_said": said}) is instead


def test_analysis_keeps_an_answer_per_phase(monkeypatch):
    """Checker E, 2: the same move reached by another path, in another phase, is not answered from the first path's text."""
    seen = []
    mixin = object.__new__(FC.CostMixin)
    mixin._cost = FC.CostRunner(engine_starter=Engine, emit=lambda *a: None)
    mixin._labels = type("L", (), {"searched": staticmethod(lambda fen: [{"cp": 300, "mate": None, "uci": ["c5d3", "b4b3", "d3e1"] if " b " in fen
                                                                         else ["c3d4", "c5e6"]}])})()
    monkeypatch.setattr(FC.CostMixin, "_cost_answer", lambda self, key, cache, item: seen.append((cache, item["sets"])) or {"key": key})
    for phase in ("middlegame", "endgame"):
        monkeypatch.setattr(RE, "phase_of_plies", lambda fens, p=phase: [p] * len(fens))
        mixin.rpc_move_cost_line("k", GUARD, ["c3b4"], 0, "blunder")
    assert [s for _c, s in seen] == [["L", "M5"], ["L"]] and seen[0][0] != seen[1][0]


class Engine:
    def configure(self, _o):
        pass

    def analyse(self, board, limit, game=None, root_moves=None):
        r = search(board, root_moves[0] if root_moves else None)
        return {"score": chess.engine.PovScore(chess.engine.Cp(r["cp"]), board.turn), "pv": [chess.Move.from_uci(u) for u in r["pv"]]}

    def quit(self):
        pass


def test_the_runner_makes_the_test_and_sends_the_marks():
    got = []
    run = FC.CostRunner(engine_starter=Engine, emit=lambda n, d: got.append((n, d)))
    try:
        run.submit({"key": "k", "cache": ("review", 1, 0, "white"), "item": IT.read_item(by_ply(), 0, None, "white", None)})
        t = time.monotonic() + 5
        while not got and time.monotonic() < t:
            time.sleep(0.01)
        name, d = got[0]
        assert name == "move_cost" and d["key"] == "k" and d["sentence"] == SENTENCE and set(d["marks"]) == {"red", "yellow", "check", "reply"}
    finally:
        run.shutdown()


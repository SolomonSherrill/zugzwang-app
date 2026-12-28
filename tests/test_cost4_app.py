"""COST-4 E (EXPLANATIONS.md "COST-4 E"): the sets that passed COST-4's bars (good moves, missed chances) in the app's builder
(`zugzwang/core/cost/item.py`), in dev builds only; middlegame mistakes stay silent. Constructed positions only (the test is published);
the reads come from a stub search (no Stockfish)."""
from __future__ import annotations

import chess
import pytest

import zugzwang.config as C
from zugzwang.core.cost import item as IT
from zugzwang.core.cost import reason as RS
from zugzwang.core.db.model import MoveAnalysis

FORK_FEN = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"

#: UX-2 D: COST4_SETS is empty on main (G and C off until a round passes his read); the rules' tests turn the two sets on
ON = frozenset({"G", "C"})


@pytest.fixture
def sets_on(monkeypatch):
    monkeypatch.setattr(IT, "COST4_SETS", ON)
PREV_FEN = "3qk3/8/8/3N4/8/8/8/4K3 b - - 0 1"


def white_up(board: chess.Board):
    """White a rook up wherever it is asked (the side to move's view)."""
    return (500 if board.turn == chess.WHITE else -500), None


def ma(ply, fen, uci, cls, pv, before=(0, None), after=(0, None), lines=None):
    return MoveAnalysis(ply=ply, fen_before=fen, played_uci=uci, best_uci=pv.split()[0], pv_uci=pv,
                        score_before_cp=before[0], score_before_mate=before[1], score_after_cp=after[0], score_after_mate=after[1],
                        second_best_uci=None, second_best_cp=None, second_best_mate=None, classification=cls, is_book=False,
                        lines=lines if lines is not None else [{"cp": before[0], "mate": None, "uci": pv.split(), "san": []}])


def game(fen, rows):
    b = chess.Board(fen)
    out = {}
    for i, (uci, cls, pv, before, after, lines) in enumerate(rows):
        out[i] = ma(i, b.fen(), uci, cls, pv, before, after, lines)
        b.push_uci(uci)
    return out


def good_game(second=True):
    lines = [{"cp": 500, "mate": None, "uci": ["d5c7", "e8d7", "c7a8", "d7c6"], "san": []}]
    if second:
        lines.append({"cp": 0, "mate": None, "uci": ["e1d2", "a8a2"], "san": []})
    # the opponent's reply has a second stored line too, so only "his moves only" keeps it out (checker E, round 1)
    reply = [{"cp": -500, "mate": None, "uci": ["e8d7", "c7a8"], "san": []}, {"cp": -600, "mate": None, "uci": ["e8f8", "c7a8"], "san": []}]
    return game(FORK_FEN, [("d5c7", "best", "d5c7 e8d7 c7a8 d7c6", (500, None), (500, None), lines),
                           ("e8d7", "best", "e8d7 c7a8 d7c6", (-500, None), (-500, None), reply)])


def test_a_good_move_says_what_it_does_against_the_next_best(sets_on):
    it = IT.read_item(good_game(), 0, None, "white", None)
    assert it["sets"] == ["G"]
    assert set(it["lines"]) == {"own"}                     # a good move alone reads its own line only
    assert it["second"]["ucis"] == ["e1d2", "a8a2"]
    assert IT.pending(it)
    s = IT.say(IT.fill(it, end_search=white_up))
    assert s["sentence"] == "1. Nc7+ forks their king and rook: it wins a rook (2. Nxa8); the next best, 1. Kd2, wins nothing."
    assert s["line"] is None


def test_a_good_move_with_no_second_line_is_in_no_set(sets_on):
    assert IT.read_item(good_game(second=False), 0, None, "white", None) is None


def test_the_opponents_good_move_says_nothing(sets_on):
    assert IT.read_item(good_game(), 1, None, "white", None) is None
    assert IT.read_item(good_game(), 1, None, "black", None)["sets"] == ["G"]     # the same move is in G for its own side


def chance_game(label="inaccuracy"):
    return game(PREV_FEN, [("d8a8", "blunder", "d8d7 d5c7", (0, None), (-900, None), None),
                           ("e1d2", label, "d5c7 e8d7 c7a8 d7c6", (900, None), (-300, None), None),
                           ("a8d5", "best", "a8d5 d2e3", (300, None), (300, None), None)])


def test_a_missed_chance_names_their_mistake(sets_on):
    it = IT.read_item(chance_game(), 1, None, "white", None)
    assert "C" in it["sets"] and "M" not in it["sets"]
    s = IT.say(IT.fill(it, end_search=white_up))
    assert s["sentence"] == ("Their 1... Qa8 put their queen on a8, and 2. Nc7+ would have forked their king and queen: it would have "
                             "won a queen (3. Nxa8).")


def _middlegame(monkeypatch):
    from zugzwang.core import review_extras as RE
    monkeypatch.setattr(RE, "phase_of_plies", lambda fens: ["middlegame"] * len(fens))


def test_a_middlegame_mistake_says_no_m_sentence(monkeypatch, sets_on):
    """M middlegame missed COST-4's bar (31/40 the real reason): no M sentence in the middlegame. Decided, for the owner to confirm:
    a middlegame mistake that is also a missed chance gets C's sentence (C passed in every phase); one that is not says nothing."""
    _middlegame(monkeypatch)
    monkeypatch.setattr(IT, "SETS", frozenset({"M", "L"}))       # COST-4's rules alone (COST-5's: tests/test_cost5_app.py)
    assert "middlegame" not in IT.M_PHASES and IT.COST4_SETS == ON
    it = IT.read_item(chance_game("mistake"), 1, None, "white", None)
    assert it["phase"] == "middlegame" and it["sets"] == ["L", "C"]
    assert IT.say(IT.fill(it, end_search=white_up))["sentence"].startswith("Their 1... Qa8 put their queen on a8")
    # the same mistake after a good move of theirs: no missed chance, no sentence
    by_ply = chance_game("mistake")
    by_ply[0].classification = "best"
    it = IT.read_item(by_ply, 1, None, "white", None)
    assert it["sets"] == ["L"]
    assert IT.say(IT.fill(it, end_search=white_up))["sentence"] is None


def test_the_line_is_on_in_every_build():
    assert C.COST_L is True
    assert RS.ALL == frozenset({"N", "I", "G", "C"})


def test_ux2_good_moves_and_missed_chances_are_off_by_default():
    """UX-2 D (DESIGN.md "UX-2"): COST4_SETS emptied: no good-move or missed-chance sentence, even in a dev build, until a round
    passes his read. The same items the rules' tests above read with the sets on."""
    assert IT.COST4_SETS == frozenset()
    assert IT.read_item(good_game(), 0, None, "white", None) is None
    it = IT.read_item(chance_game(), 1, None, "white", None)
    assert it is None or "C" not in it["sets"]

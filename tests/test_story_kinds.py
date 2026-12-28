"""STORY-1 (GAME_REPORT.md "STORY-1"): what kind of game it was, by constructed games. A study: nothing in the app calls it (tests/test_story.py holds that)."""
import re

import chess
import pytest

from zugzwang.core import story as ST
from zugzwang.core.database import MoveAnalysis

SHUFFLE = ["Nf3", "Nf6", "Ng1", "Ng8"]
SHUFFLE_ON = ["O-O", "d6", "d3", "Be7", "h3", "h6"]
MATE = ["e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6", "Qxf7#"]


def _game(sans, evals):
    """Rows for a line of moves; *evals* White's evaluation in centipawns of every position, one more than the moves."""
    b, rows = chess.Board(), []
    for ply, san in enumerate(sans):
        m = b.parse_san(san)
        sign = 1 if b.turn else -1
        rows.append(MoveAnalysis(
            ply=ply, fen_before=b.fen(), played_uci=m.uci(), best_uci=next(x for x in b.legal_moves if x != m).uci(), pv_uci="",
            score_before_cp=sign * evals[ply], score_before_mate=None, score_after_cp=sign * evals[ply + 1], score_after_mate=None, second_best_uci=None,
            second_best_cp=None, second_best_mate=None, classification="good", is_book=False, after_search_cp=sign * evals[ply + 1]))
        b.push(m)
    return rows


def _steps(n, *at):
    out, now, d = [], 0, dict(at)
    for j in range(n + 1):
        now = d.get(j, now)
        out.append(now)
    return out


def _tell(sans, evals, result, termination="resignation", you="white", cards=None, clocks=()):
    rows = _game(sans, evals)
    s, kinds = ST.telling(rows, game_plies=len(rows), result=result, termination=termination, you=you, cards=cards or {}, clocks=clocks)
    if s is not None and kinds:
        assert 2 <= len(s.sentences) <= ST.TOLD_SENTENCES and ST.words(s) <= ST.TOLD_WORDS
        assert all(c.field for c in s.clauses)
        assert not re.search(r"\bbecause\b|\d\.\d\d", s.text) and "  " not in s.text
    return s, kinds


def test_one_side_on_top_from_the_move_that_did_it():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (6, 700)), "1-0")
    assert kinds == ("one side",)
    assert s.sentences[0] == "A one-sided game once 3...Nf6 left Black losing."
    assert s.text.endswith("Black resigned at move 16.")


def test_level_until_the_move_that_tipped_it():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (27, -700)), "0-1")
    assert kinds[0] == "level"
    assert s.sentences[0].endswith("level game until 14.Ng1, which left you losing.")


def test_the_lead_changed_hands_is_told_by_the_last_move_that_let_it_go():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (4, 600), (21, -700)), "0-1")
    assert kinds == ("swing",)
    assert s.sentences[0] == "The game turned around: you were winning until 11.Nf3, which left you losing."


def test_a_lead_held_for_one_position_is_no_lead():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (5, -600), (10, 150), (11, -600)), "0-1")
    assert kinds == ("one side",)
    assert "winning until" not in s.text


def test_back_and_forth_needs_three_held_leads():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (3, -600), (12, 600), (21, -600)), "0-1")
    assert kinds == ("swing", "both ways")
    assert s.text.startswith("A back-and-forth game: both sides were winning at some point.")


def test_a_game_lost_on_the_clock_tells_the_board_first():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (4, 600), (21, 0), (27, -600)), "1-0", "timeout", you="white")
    assert kinds[0] == "let go"
    assert s.text.startswith("Both sides were winning at some point, and neither won it on the board. ")
    assert "You were winning until 11.Nf3 gave it back." in s.text
    assert s.text.endswith("Black was winning but ran out of time at move 16.")


def test_a_draw_after_a_won_game_names_the_move_that_let_it_go():
    s, kinds = _tell(SHUFFLE * 8, _steps(32, (4, 600), (21, 0)), "1/2-1/2", "agreement")
    assert kinds == ("let go",)
    assert s.sentences[0] == "You had a won game and did not win it."
    assert "until 11.Nf3 gave it back" in s.text and s.text.endswith("The game was drawn by agreement at move 16.")


def test_nothing_happened():
    s, kinds = _tell(SHUFFLE * 2, _steps(8), "0-1", "abandonment")
    assert kinds == ("undecided",)
    assert s.text == "Nothing had happened yet: the game was level all the way. You left the game at move 4."


def test_small_gains_are_counted_over_every_move_between():
    fall = [0] * 41 + [-40, -40, -85, -85, -130, -130, -180, -180, -240, -240, -300, -300, -370, -370, -450, -450, -540]
    sans = (SHUFFLE * 14)[: len(fall) - 1]
    s, kinds = _tell(sans, fall, "0-1")
    assert kinds[0] == "level"
    m = re.search(r"you gave a little away on (\d+) of (\d+) moves between (\d+) and (\d+)", s.text)
    assert m and int(m[3]) >= ST.BIT_FROM and int(m[2]) == int(m[4]) - int(m[3]) + 1 and int(m[1]) <= int(m[2])


def test_an_attack_on_the_king_says_the_material_only_where_it_is_level():
    rows = _game(MATE, _steps(7, (6, 9000)))
    s = ST.Shape(ST.View(rows, game_plies=7, result="1-0", termination="checkmate"))
    assert ST._Teller(s, "white", {}).attack(False).text == "the attack on Black's king decided it: 4.Qxf7# was mate with material about level"
    assert ST._Teller(s, "white", {}).attack(True).text == "the attack on Black's king decided it, with material about level"


def test_no_character_gives_story_0s_text_word_for_word():
    evals = _steps(10, (7, -600))
    sans = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5"]
    s, kinds = _tell(sans, evals, "0-1")
    rows = _game(sans, evals)
    old = ST.story(rows, game_plies=10, result="0-1", termination="resignation", you="white", cards={})
    assert kinds == () and s == old


def test_an_analysis_that_stops_short_has_no_story():
    rows = _game(SHUFFLE, _steps(4))
    assert ST.telling(rows, game_plies=9, result="0-1", termination="resignation", you="white", cards={}) == (None, ())


def test_the_game_s_last_move_is_named_where_it_let_the_lead_go():
    s, _ = _tell(SHUFFLE * 8 + ["Nf3"], _steps(33, (4, 250), (33, 0)), "0-1", "timeout", you="black")
    assert "White was better until 17.Nf3, which left the game level." in s.text
    assert "until the last moves" not in s.text


def test_a_lead_given_straight_back_is_not_over():
    s, _ = _tell(SHUFFLE * 8, _steps(32, (4, 250), (15, 0), (16, 250), (21, 0)), "1/2-1/2", "agreement")
    assert "until 11.Nf3, which left the game level" in s.text and "8.Nf3" not in s.text


FALLEN = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Bxf7+", "Kxf7"]


def test_a_piece_that_fell_is_told_at_its_price():
    v = ST.View(_game(FALLEN + SHUFFLE_ON, _steps(8 + len(SHUFFLE_ON), (7, -400))), game_plies=8 + len(SHUFFLE_ON), result="0-1", termination="resignation")
    assert [g[2] for g in ST.Shape(v).gains("black", 2)] == ["a bishop for a pawn, starting with 4...Kxf7"]
    assert ST.Shape(v).gains("black") == []      # two points, not three
    assert ST.Shape(v).gains("white", 2) == []


def test_a_trade_is_no_piece_won():
    sans = ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Bxc6", "dxc6", "O-O", "Bd6", "d3", "Ne7"]
    s = ST.Shape(ST.View(_game(sans, _steps(12)), game_plies=12, result="0-1", termination="resignation"))
    assert s.gains("white", 2) == s.gains("black", 2) == []


@pytest.mark.parametrize("fen, side, said", [
    ("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", "white", "a pawn up"),
    ("r3k3/8/8/8/8/8/8/3NK3 w - - 0 1", "black", "the exchange up"),
    ("4k3/pp6/8/8/8/8/P7/R3K3 w - - 0 1", "white", "a rook up for a pawn"),
    ("3qk3/8/8/8/8/8/8/R3K3 w - - 0 1", "black", "a queen up for a rook"),
    ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "white", None),
])
def test_what_a_side_is_ahead_by(fen, side, said):
    assert ST.lead(chess.Board(fen), side) == said


@pytest.mark.parametrize("text, points", [("a rook and a pawn for the knight", 3), ("two bishops", 6), ("the queen", 9), ("a pawn", 1)])
def test_what_a_gain_is_worth(text, points):
    assert ST._worth(text) == points

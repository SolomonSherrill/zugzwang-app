"""STORY-0 (GAME_REPORT.md "STORY-0"): the game's story, by kind of game. A study: nothing in the app calls it."""
import pathlib
import re

import chess
import pytest

from zugzwang.core import story as ST
from zugzwang.core.database import MoveAnalysis

LINE = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5"]
WAIT = ["Nf3", "Nf6", "Ng1", "Ng8"] * 3


def _game(sans, evals):
    """Rows for a line of moves, *evals* White's evaluation in centipawns of every position (one more than the moves). The best move is always another."""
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


def _tell(sans, evals, result, termination="resignation", you="white", cards=None):
    rows = _game(sans, evals)
    s = ST.story(rows, game_plies=len(rows), result=result, termination=termination, you=you, cards=cards or {})
    assert s is not None
    assert len(s.text.split()) <= ST.MAX_WORDS and len(s.sentences) <= ST.MAX_SENTENCES
    assert all(c.field for c in s.clauses)
    assert not re.search(r"\bbecause\b|\d\.\d\d|[+-]\d", re.sub(r"\d+\.(\.\.)?\S+", "", s.text))
    return s


def _steps(n, *at):
    """n + 1 evaluations: each (position, centipawns) holds from that position on."""
    out, now = [], 0
    d = dict(at)
    for j in range(n + 1):
        now = d.get(j, now)
        out.append(now)
    return out


def test_one_mistake_with_the_cards_reason_and_the_reply_that_was_played():
    s = _tell(LINE, _steps(10, (7, -600)), "0-1", cards={6: "This leaves your knight on g5 hanging: 4...d5."})
    assert s.moves == (6,) and s.silent == ()
    assert "4.Ng5 left your knight on g5 hanging, and Black took it with 4...d5" in s.text
    assert s.text.endswith("You resigned at move 5.")


def test_a_silent_card_gives_the_standing_and_no_reason():
    s = _tell(LINE, _steps(10, (7, -600)), "0-1")
    assert s.silent == (6,)
    assert s.sentences[0] == "The game was level before 4.Ng5, which left you losing."


def test_the_opponents_mistake_is_named_by_side():
    s = _tell(LINE, _steps(10, (8, 600)), "1-0", cards={7: "You can now win a pawn: 5.exd5."})
    assert s.moves == (7,) and s.silent == (7,)              # a pawn does not explain a move of this size
    assert "before 4...d5, which left Black losing" in s.text and s.text.endswith("Black resigned at move 5.")


@pytest.mark.parametrize("termination, words", [("timeout", "You lost on time at move 5."), ("abandonment", "You abandoned the game at move 5."), ("resignation", "You resigned at move 5.")])
def test_a_game_that_ended_off_the_board_names_no_move(termination, words):
    s = _tell(LINE, _steps(10, (4, 500)), "0-1", termination)
    assert s.moves == ()
    assert s.text == f"{words} No move on the board decided it: you were winning at the end."


def test_a_draw_names_the_move_that_let_the_win_go():
    s = _tell(WAIT, _steps(12, (4, 700), (7, 0)), "1/2-1/2", "repetition", you="black")
    assert s.moves == (6,)
    assert s.sentences[0] == "White was winning before 4.Ng1, which left the game level."
    assert s.sentences[-1].startswith("The game was drawn by ")


def test_a_draw_that_stayed_level_names_none():
    s = _tell(WAIT, _steps(12), "1/2-1/2", "agreement")
    assert s.moves == () and s.sentences[0] == "Neither side was ever winning."


def test_the_lead_given_back_and_lost_names_both_moves():
    s = _tell(WAIT, _steps(12, (2, 600), (5, 0), (9, -600)), "0-1")
    assert s.moves == (4, 8)
    assert s.text.startswith("You were winning before 3.Nf3, which left the game level. 5.Nf3 took you from level to losing.")


def test_a_slide_names_its_largest_step():
    s = _tell(WAIT, _steps(12, (1, -60), (3, -130), (5, -200), (7, -270), (9, -450)), "0-1")
    assert s.moves == (8,)


def test_mate_in_one_allowed_and_played_is_said_once():
    s = _tell(["f3", "e5", "g4", "Qh4#"], [0, -60, -60, -9000, -9000], "0-1", "checkmate", cards={2: "This allows mate in 1: 2...Qh4#."})
    assert s.text.endswith("2.g4 allowed mate in 1, and Black played it: 2...Qh4#.") and s.text.count("Qh4#") == 1


def _silent(sans, evals, result, termination="resignation"):
    rows = _game(sans, evals)
    return ST.story(rows, game_plies=len(rows), result=result, termination=termination, you="white", cards={}) is None


def test_a_story_that_would_stop_short_of_what_decided_the_game_is_not_told():
    assert _silent(WAIT, _steps(12, (1, -250), (5, -330), (10, -700)), "0-1")                  # only worse after the move named; lost much later
    assert _silent(WAIT, _steps(12, (4, 330), (7, 330), (9, 0)), "1/2-1/2", "repetition")      # far better, never won, drawn


def test_a_reply_the_game_did_not_play_is_said_to_be_so():
    s = _tell(LINE, _steps(10, (7, -600)), "0-1", cards={6: "This allows Black to win a knight: 4...h6."})
    assert "4.Ng5 let Black win a knight: 4...h6, but Black played 4...d5." in s.text


def test_the_same_piece_taken_another_way_is_not_a_chance_missed():
    s = _tell(["e4", "d5", "Nc3", "Nf6", "Nxd5", "Qxd5"], _steps(6, (5, -500)), "0-1", cards={4: "This drops the knight on d5 — Nxd5 takes it."})
    assert "3.Nxd5 dropped your knight on d5 (3...Nxd5), and Black took it with 3...Qxd5." in s.text


def test_a_mate_the_game_went_past_is_said_not_to_be_played():
    s = _tell(LINE, _steps(10, (4, 700)), "1-0", you="black", cards={3: "This allows mate in 2."})
    assert "2...Nc6 allowed mate in 2, which was not played." in s.text


def test_a_line_the_game_did_not_play_is_not_told_as_played():
    s = _tell(LINE, _steps(10, (7, -600)), "0-1", cards={6: "4. Ng5 lets Black fork your knight and bishop (4... d5): you lose a knight for the pawn (6... Nxc4)."})
    assert s.silent == (6,) and "you lose" not in s.text                # the game ended before 6...Nxc4


def test_until_is_said_only_of_a_game_level_from_the_start():
    assert _tell(LINE, _steps(10, (7, -600)), "0-1", cards={6: "This allows Black to win a knight: 4...d5."}).text.startswith("The game was level until move 4.")
    s = _tell(LINE, _steps(10, (2, 300), (4, 0), (7, -600)), "0-1", cards={6: "This allows Black to win a knight: 4...d5."})
    assert s.text.startswith("The game was level at move 4.")


def test_a_last_move_that_threw_it_away_is_not_told_as_the_end():
    s = _tell(LINE, _steps(10, (10, 700)), "1-0", you="black")
    assert s.text == "The game was level before the last move. White was winning at the end. You resigned at move 5."


def test_from_there_he_was_winning_only_where_the_move_itself_reached_it():
    s = _tell(WAIT, _steps(12, (5, -700)), "0-1")
    assert s.text == "The game was level before 3.Nf3, which left you losing. From there Black was winning, and you resigned at move 6."
    assert "From there" not in _tell(WAIT, _steps(12, (5, -300), (6, -700)), "0-1").text        # one half-move later: not said


def test_where_the_two_searches_disagree_the_smaller_change_is_said():
    rows = _game(LINE, _steps(10, (4, 100), (7, -600)))
    rows[6].score_before_cp = 160                              # 100 by one search, 160 by the other: level, or better
    s = ST.story(rows, game_plies=10, result="0-1", termination="resignation", you="white", cards={})
    assert s is not None and s.text.startswith("The game was level before 4.Ng5, which left you losing.")


def test_a_draw_on_time_against_a_bare_king_is_not_called_insufficient_material():
    assert _tell(WAIT, _steps(12), "1/2-1/2", "insufficient material").sentences[-1] == "The game was drawn at move 6."


def test_an_analysis_that_stops_short_has_no_story():
    rows = _game(LINE, _steps(10))
    assert ST.story(rows, game_plies=12, result="0-1", termination="resignation", you="white", cards={}) is None


FORMS = [
    ("You left the rook on e4 hanging — Qxe4 wins it.", "24...Rd8 left your rook on e4 hanging, and White took it with 25.Qxe4"),
    ("This drops the rook on e4 — Qxe4 takes it.", "24...Rd8 dropped your rook on e4, and White took it with 25.Qxe4"),
    ("This leaves your rook on e4 hanging: 25.Rxe4.", "24...Rd8 left your rook on e4 hanging (25.Rxe4)"),
    ("White now takes your rook: 25.Qxe4.", "24...Rd8 let White take your rook with 25.Qxe4"),
    ("This allows White to win a rook, starting with 25.Qxe4.", "24...Rd8 let White win a rook, starting with 25.Qxe4"),
    ("This does not stop White winning a rook: 25.Qxe4 Kh8.", "24...Rd8 did not stop White winning a rook: 25.Qxe4"),
    ("White now wins a rook for the bishop: 25.Qxe4.", "after 24...Rd8 White could win a rook for the bishop: 25.Qxe4"),
    ("This allows mate in 3 — a back-rank mate: the king on g8 is shut in by its own pawns on f7, g7 and h7.", "24...Rd8 allowed mate in 3"),
    ("Nf3+ was mate in 3.", "24...Rd8 missed 24...Nf3+, which was mate in 3"),
    ("Nf3+ would have won the queen.", "24...Rd8 missed 24...Nf3+, which would have won the queen"),
    ("25.Qxe4 wins a rook.", "after 24...Rd8, 25.Qxe4 wins a rook"),
    ("24... Rd8 lets White take your loose rook on e4 (25. Qxe4).", "24...Rd8 lets White take your loose rook on e4 (25.Qxe4)"),
    ("A sentence nobody wrote a form for.", None),
]


@pytest.mark.parametrize("card, clause", FORMS)
def test_a_reason_is_the_cards_own_words(card, clause):
    assert ST.fitted(card, "24...Rd8", "25.Qxe4", "24...Nf3+", "black", "black") == clause


def test_nothing_in_the_app_calls_it():
    root = pathlib.Path(__file__).resolve().parent.parent
    for folder in ("zugzwang", "sidecar"):
        for p in (root / folder).rglob("*.py"):
            if p.name != "story.py":
                assert not re.search(r"core\.story|core import .*\bstory\b|from \.story|import story\b", p.read_text(encoding="utf-8")), p

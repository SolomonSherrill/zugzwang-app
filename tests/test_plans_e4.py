"""EXPLAIN-4 E (POSITIONAL.md "EXPLAIN-4 E"): the plan line is also silent when the push gives up material, opens a line for
another piece, or takes a square an enemy piece wanted (the owner's Q8 and Q16, Q6, Q2 of review/reads/EXPLAIN-3-plans.md).
Positions by FEN only (the rows are keyed in review/scratch/explain3/plans_read.set.txt)."""
from __future__ import annotations

import chess

from zugzwang.positional import plans as PL


def mv(b: chess.Board, san: str) -> chess.Move:
    return b.parse_san(san)


def test_the_new_conditions_are_listed_last():
    # EXPLAIN-5 B's one-square silence comes after them
    assert PL.SILENCE[5:8] == ("the push gives up material", "the push opens a line for another piece",
                               "the push takes a square an enemy piece wanted")


def test_q16_the_pushed_pawn_falls_later_in_the_line():
    # f4 (the line: f4 Ra1+ Re1 Ra2 Re3+ Kxf4): no capture on the board nets a pawn (Kxf4 is met by Rxh5), but the line
    # takes the pawn five plies on and White never wins it back
    b = chess.Board("8/r7/8/4R2p/8/5PkP/6P1/5K2 w - - 3 52")
    assert PL.gives_up_material(b, mv(b, "f4"), ["a7a1", "e5e1", "a1a2", "e1e3", "g3f4"])
    # with the line stopping before the capture, nothing is given up
    assert not PL.gives_up_material(b, mv(b, "f4"), ["a7a1", "e5e1"])


def test_q8_a_push_whose_line_gives_up_material():
    # ...b5 (the line: b5 Qxc7+ Kf6 fxe5+ Kxe5): on the board each capture is answered (Qxb5 by ...Nxd2), so the board alone
    # says nothing; within four plies the line is a pawn down once Black has answered
    b = chess.Board("5b1r/2p1kppp/1pQp4/3Pp3/4nP2/8/3B2PP/4K2R b K - 0 22")
    assert not PL.gives_up_material(b, mv(b, "b5"), [])
    assert PL.gives_up_material(b, mv(b, "b5"), ["c6c7", "e7f6", "f4e5", "f6e5"])


def test_q6_a_push_that_opens_a_line_for_another_piece():
    # ...e4: the bishop on g7 now sees through e5 to the knight on d4, which the queen on c3 attacks (a discovered defence)
    b = chess.Board("1r3rk1/p4pbp/3p2p1/2p1p3/3n4/N1Q4R/PPP1q3/1K4R1 b - - 3 23")
    assert PL.opens_line(b, mv(b, "e4"))


def test_q2_a_push_that_takes_a_square_the_queen_wanted():
    # ...g6 covers h5: Qh5 would have set up a safe check (Qh8+)
    b = chess.Board("r3k3/p1p2pp1/p2p4/3Pp3/4P3/P6K/1PP5/R2Q4 b q - 0 19")
    assert PL.takes_square(b, mv(b, "g6"))


def test_a_plain_passed_pawn_push_is_none_of_them():
    # ...e4 with nothing hanging, no line opened, no square taken from a threatening piece
    b = chess.Board("6k1/4b3/N5p1/4p3/1P5p/8/P1P4P/3R3K b - - 1 32")
    m = mv(b, "e4")
    assert not PL.gives_up_material(b, m, [])
    assert not PL.opens_line(b, m)
    assert not PL.takes_square(b, m)

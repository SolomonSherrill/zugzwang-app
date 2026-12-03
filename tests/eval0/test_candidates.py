"""EVAL-0 D's candidate concepts: the cases the part-D checker raised."""
import chess

from tools.eval0 import candidates as CA
from tools.eval0 import concepts as K
from zugzwang.positional import features as F


def test_trapped_ignores_an_attacked_piece_that_can_escape_when_its_side_is_not_to_move():
    # The black knight on h8 is attacked by the rook and has g6 and f7; the old code counted it with White to move.
    assert CA.trapped(chess.Board("4k2n/8/8/8/8/8/8/4K2R w - - 0 1")) == 0
    assert CA.trapped(chess.Board("4k2n/8/8/8/8/8/8/4K2R b - - 0 1")) == 0


def test_trapped_counts_a_trapped_piece_for_either_side_to_move():
    # The white bishop on a7 is attacked by the rook on a8; b8 is the rook's, b6 is guarded by c7: trapped, whoever moves
    for turn in "wb":
        assert CA.trapped(chess.Board(f"r3k3/B1p5/1p6/8/8/8/8/4K3 {turn} - - 0 1")) == 1


def test_king_passer_race_is_zero_outside_the_endgame():
    start = chess.Board()
    assert CA.king_passer_race(start) == 0
    # Not the endgame (the board phase says opening), with a white passed pawn on d5 that the race would count:
    # the kings are 3 (g8) and 7 (g1) from d8, so without the endgame condition this would be -4
    b = chess.Board("r1bq1rk1/pp3ppp/2n2n2/3P4/8/2N2N2/PP3PPP/R1BQ1RK1 w - - 0 10")
    assert K.board_phase(b) != "endgame" and list(F.passed(b, chess.WHITE)) == [chess.D5]
    assert CA.king_passer_race(b) == 0


def test_king_passer_race_in_a_king_and_pawn_ending():
    # White's passed pawn on a5; Black's king on h8 is far from a8, White's king on b4 near it
    b = chess.Board("7k/8/8/P7/1K6/8/8/8 w - - 0 1")
    assert CA.king_passer_race(b) > 0

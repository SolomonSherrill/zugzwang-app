"""EXPLAIN-5 B (POSITIONAL.md "EXPLAIN-5 B"): the passed-pawn sentence is silent on a push one square from the pawn's starting
square (the owner's Q3 and Q13 of review/reads/EXPLAIN-4-plans.md). Positions by FEN only (the rows are keyed in
review/scratch/explain4/plans_read.set.txt)."""
from __future__ import annotations

import chess

from zugzwang.positional import plans as PL

#: Q3: 21.h3, the push in the engine's line ("to prevent the knight from getting to g4")
Q3 = "5rk1/pp3p2/2q2p2/4n2P/8/1P6/P1P1R1PP/R3Q2K w - - 0 21"
#: Q13: 27...a6 ("why not a5?")
Q13 = "4r3/p1k3bp/1pb2pp1/3p4/1R2PP1B/3B4/6PP/4K2R b K - 1 27"


def test_the_silence_is_listed_last():
    assert PL.SILENCE[-1] == "the push is one square from the pawn's starting square"
    assert PL.ONE_SQUARE_SILENT is True


def test_one_square_from_the_start():
    b = chess.Board()
    assert PL.one_square_from_start(b, chess.Move.from_uci("h2h3"))
    assert not PL.one_square_from_start(b, chess.Move.from_uci("h2h4"))       # two squares: the pawn's advance
    assert not PL.one_square_from_start(b, chess.Move.from_uci("g1f3"))       # not a pawn
    b = chess.Board(Q13)
    assert PL.one_square_from_start(b, chess.Move.from_uci("a7a6"))
    assert not PL.one_square_from_start(b, chess.Move.from_uci("a7a5"))
    # a pawn already off its starting square
    assert not PL.one_square_from_start(chess.Board("8/8/8/8/8/7P/8/K6k w - - 0 1"), chess.Move.from_uci("h3h4"))
    # a capture from the starting square is no push
    assert not PL.one_square_from_start(chess.Board("8/8/8/8/8/6p1/7P/K6k w - - 0 1"), chess.Move.from_uci("h2g3"))


def test_q3_and_q13_are_silent_for_the_passed_pawn_only():
    for fen, uci in ((Q3, "h2h3"), (Q13, "a7a6")):
        row = {"fen_before": fen}
        assert PL.tactical_moment(row, [uci], 0, rule="P") == PL.SILENCE[-1]
        assert PL.tactical_moment(row, [uci], 0, rule="Wa") is None     # another rule's line is not this silence's
        assert PL.tactical_moment(row, [uci], 0) is None

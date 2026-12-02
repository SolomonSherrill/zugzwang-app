"""EXPLAIN-5 C (TIMELINE.md "EXPLAIN-5 C"): "allowed by" is silent when the tactic already worked in the position before the move
(EXPLAIN-4's A027: a mate already there). Positions by FEN only (the case is keyed in review/scratch/explain4/c_setup.items.tsv)."""
from __future__ import annotations

from types import SimpleNamespace

import chess

from zugzwang.core import timeline as TL

#: A027, before 43...Rxf2 (Black to move): with the rook still on f7, White already had 44.Rb8+ Bc8 45.Rxc8+ Kd7 46.Qd8#
A027 = "4k3/pR1b1r2/4p3/3pP1Q1/8/b7/P4PPP/7K b - - 0 43"


def _game(fen: str, played: str, score_before_mate: int | None = None, after: tuple[str, int] | None = None) -> TL.Game:
    """A game of ply 85 (and, with *after*, ply 86: its stored best line and mate score)."""
    m = SimpleNamespace(ply=85, fen_before=fen, played_uci=played, score_before_mate=score_before_mate,
                        score_before_cp=None, pv_uci="", lines=[])
    plies = [m]
    if after is not None:
        b = chess.Board(fen)
        b.push_uci(played)
        pv, mate = after
        plies.append(SimpleNamespace(ply=86, fen_before=b.fen(), played_uci=pv.split()[0], score_before_mate=mate,
                                     score_before_cp=None, pv_uci=pv, best_uci=pv.split()[0], lines=[]))
    return TL.Game(plies, [], 0, 14)


def test_version_five():
    assert TL.TIMELINE_VERSION == 5
    assert TL.ALREADY_THERE_E5 is True


def test_a027_the_mate_by_checks_was_already_there():
    b = chess.Board(TL._side_board(chess.Board(A027), chess.WHITE))
    line = TL.mate_by_checks(b, TL.CHECK_MATE_MOVES)
    assert line == ["b7b8", "d7c8", "b8c8", "e8d7", "g5d8"]
    # 43...Rxf2 did not stop it: after it the king has f7, and the stored line still mates with 44.Rb8+ (mate in 5)
    stored = ("b7b8 e8f7 g5g8 f7e7 g8h7 f2f7 h7h4 f7f6 h4f6", 5)
    why = TL.already_there(_game(A027, "f7f2", after=stored), 0, ["b7b8"], chess.WHITE, 0.0, True)
    assert why is not None and why.startswith("a mate by checks was already there")
    assert "the stored line after it still mates with b7b8" in why
    # without the stored analysis after the move, the three-move mate by checks alone does not survive ...Rxf2 (Kf7)
    assert TL.already_there_e5(_game(A027, "f7f2"), 0, chess.WHITE, 0.0, True) is None


def test_a_move_that_stops_the_mate_there_is_not_silenced():
    # checker C round 1: a move that stopped the mate there and walked into another did allow the new one. 43...Rf8 guards
    # the back rank: Rb8+ no longer mates, and the stored line after it starts elsewhere
    why = TL.already_there_e5(_game(A027, "f7f8", after=("g5g7 f8f7 g7g8", 3)), 0, chess.WHITE, 0.0, True)
    assert why is None


def test_a_mate_needs_every_reply_answered_and_every_move_a_check():
    # a lone rook's checks do not mate in three; a back-rank mate is one
    assert TL.mate_by_checks(chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1"), 3) is None
    assert TL.mate_by_checks(chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"), 1) == ["a1a8"]


def test_the_stored_score_a_mate_already_forced():
    # the mover (Black) is mated by force before the move, as the stored score says: nothing the move does allowed it
    why = TL.already_there_e5(_game(chess.STARTING_FEN.replace(" w ", " b "), "e7e5", score_before_mate=-3), 0,
                              chess.WHITE, 0.0, True)
    assert why == "the stored score of the position before the move: that side already mated by force"


def test_nothing_there_in_a_quiet_position():
    assert TL.already_there_e5(_game(chess.STARTING_FEN.replace(" w ", " b "), "e7e5"), 0, chess.WHITE, 3.0, False) is None

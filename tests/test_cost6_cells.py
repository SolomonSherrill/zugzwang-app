"""COST-6 F (EXPLANATIONS.md "COST-6"): the rules COST-3's sets (M, L: dev builds only) passed the markers with, `cards.NEAR`: a cost is said where it comes at
once, or a move later for a piece already hit; not where it was there before his move, and never a verdict or a trade. Constructed positions; no engine."""
from __future__ import annotations

import chess
import pytest

from tests.test_cost3_core import black_up_six, game, row
from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import item as IT

#: 1. Ne4 puts the knight where the d-pawn takes it
KNIGHT = "6k1/pp3ppp/8/3p4/8/2N5/P4PPP/R5K1 w - - 0 1"
#: the knight on e4 is attacked by the d-pawn already; 1. h3 leaves it there
HUNG = "6k1/pp3ppp/8/3p4/4N3/8/P4PPP/R5K1 w - - 0 1"


def item(fen, uci, reply, monkeypatch):
    import zugzwang.core.review_extras as RX
    monkeypatch.setattr(RX, "phase_of_plies", lambda fens: ["endgame"] * len(fens))
    monkeypatch.setattr(IT, "SETS", frozenset({"M", "L"}))
    b = chess.Board(fen)
    b.push_uci(uci)
    by = {20: row(20, fen, uci, "blunder", "a1d1 g8f8", best="a1d1", sb=(300, None), sa=(-100, None)), 21: row(21, b.fen(), reply[0], "best", " ".join(reply))}
    return IT.read_item(by, 20, None, "white", None)


def search(worth):
    """The reply's worth to Black after his move 300; with the turn passed (White still to have moved) *worth*."""
    def go(board, move=None):
        passed = board.piece_at(chess.C3) is not None or board.piece_at(chess.H2) is not None and board.piece_at(chess.E4) is not None
        return {"cp": worth if passed else 300, "mate": None, "pv": [move.uci() if move else next(iter(board.legal_moves)).uci()]}
    return go


def said(it, worth=-300):
    IT.fill(it, black_up_six, black_up_six, search(worth))
    assert not IT.pending(it)
    return IT.say(it)


def test_a_piece_put_where_it_is_taken_is_said(monkeypatch):
    it = item(KNIGHT, "c3e4", ["d5e4", "a1d1", "g8f8"], monkeypatch)
    assert IT.pending(it)                                       # its test is still to make
    s = said(it)
    assert "knight" in s["sentence"] and "1... dxe4" in s["sentence"]


def test_a_cost_there_before_his_move_is_not(monkeypatch):
    it = item(KNIGHT, "c3e4", ["d5e4", "a1d1", "g8f8"], monkeypatch)
    s = said(it, worth=300)
    # the reply is not legal with the turn passed (no knight on e4 yet), so the cost is his move's
    assert s["sentence"] is not None
    s = said(item(HUNG, "h2h3", ["d5e4", "a1d1", "g8f8"], monkeypatch), worth=300)
    assert s["sentence"] is None and s["line"] is None


def test_a_piece_lost_when_the_queen_moves_away_is_not(monkeypatch):
    """COST-3's trigger ("hit your queen …: when it moves, you lose the knight"): not among what the cells passed with."""
    monkeypatch.setattr(CA, "NEAR", False)
    assert "when it moves" in IT.say(IT.fill(IT.read_item(game(), 41, None, "white", None), black_up_six))["sentence"]
    monkeypatch.setattr(CA, "NEAR", True)
    assert IT.say(IT.fill(IT.read_item(game(), 41, None, "white", None), black_up_six))["sentence"] is None


@pytest.mark.parametrize("effect, kept", [("develops your knight and attacks their queen", "attacks their queen"), ("frees your bishop", None), ("wins a pawn", "wins a pawn")])
def test_the_clauses_the_markers_found_false_are_left_out(effect, kept):
    assert CA.concrete(effect) == kept

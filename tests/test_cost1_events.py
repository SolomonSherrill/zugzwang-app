"""COST-1 B: the events of a line past its first move (EXPLANATIONS.md "COST-1", P5-P7), on constructed positions. No engine:
the end's score is a stub (cp from the side to move's view)."""
from __future__ import annotations

import chess
import pytest

from tools.cost1 import events as EV


def stub(cp=None, mate=None, calls=None):
    def f(board):
        if calls is not None:
            calls.append(board.fen())
        return cp, mate
    return f


def board_line(fen, sans):
    b = chess.Board(fen)
    out = []
    for s in sans:
        m = b.parse_san(s)
        out.append(m.uci())
        b.push(m)
    return out


TRADE = "3r4/pp2kppp/8/8/8/1P6/P4PPP/3R2K1 w - - 0 30"


def test_trade_into_a_pawn_ending_named_rooks_and_its_result_by_the_score_read():
    ucis = board_line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"])
    line = EV.make_line(TRADE, ucis, chess.WHITE)
    r = EV.read_line(line, stub(cp=250))          # the end: White to move, +2.50 for White
    e2 = [e for e in r.events if e.kind == "E2"]
    assert len(e2) == 1 and e2[0].index == 1
    assert e2[0].data == {"ending": "pawn", "trade": "rook", "move": "30... Kxd8", "result": "wins"}
    assert r.end.how == "search" and r.end.sc == 2.5


@pytest.mark.parametrize("cp,result", [(200, "wins"), (199, None), (-199, None), (-200, "loses"), (0, None)])
def test_the_result_is_said_only_beyond_the_band(cp, result):
    ucis = board_line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"])
    r = EV.read_line(EV.make_line(TRADE, ucis, chess.WHITE), stub(cp=cp))
    assert [e.data["result"] for e in r.events if e.kind == "E2"] == [result]


HANG = "6k1/pp1n1ppp/8/8/8/8/PPP2PPP/3R2K1 w - - 0 20"


def test_material_won_later_needs_the_score_read_to_hold():
    ucis = board_line(HANG, ["h3", "Kf8", "Rxd7"])
    line = EV.make_line(HANG, ucis, chess.WHITE)
    # root balance +3 (a rook and six pawns against a knight and five), the end +6: net 3; the score read must reach
    # root + 1 = +4.00
    r = EV.read_line(line, stub(cp=-400))         # the end: Black to move, so +4.00 for White
    e1 = [e for e in r.events if e.kind == "E1"]
    assert len(e1) == 1 and e1[0].index == 2 and e1[0].data["took"] == ["n"] and e1[0].data["later"] == 1
    assert e1[0].data["move"] == "21. Rxd7"
    r2 = EV.read_line(line, stub(cp=-399))
    assert not [e for e in r2.events if e.kind == "E1"]
    assert ("E1", "the score read does not hold") in r2.dropped


def test_material_won_by_the_first_move_alone_is_not_an_event():
    ucis = board_line(HANG, ["Rxd7", "h6", "h3"])
    r = EV.read_line(EV.make_line(HANG, ucis, chess.WHITE), stub(cp=900))
    assert not [e for e in r.events if e.kind == "E1"]
    assert ("E1", "at the line's first move") in r.dropped


def test_the_search_is_called_once_and_only_when_an_event_needs_it():
    calls = []
    quiet = "6k1/pp3ppp/8/8/8/8/PP3PPP/6K1 w - - 0 20"
    EV.read_line(EV.make_line(quiet, board_line(quiet, ["Kf1", "Kf8", "Ke2"]), chess.WHITE), stub(cp=0, calls=calls))
    assert calls == []
    EV.read_line(EV.make_line(HANG, board_line(HANG, ["h3", "Kf8", "Rxd7"]), chess.WHITE), stub(cp=-400, calls=calls))
    assert len(calls) == 1


def test_a_promotion_counts_only_where_its_piece_survives():
    fen = "7k/7p/P7/8/8/8/8/6K1 w - - 0 50"
    r = EV.read_line(EV.make_line(fen, board_line(fen, ["a7", "Kg8", "a8=Q+", "Kf7"]), chess.WHITE), stub(cp=900))
    e3 = [e for e in r.events if e.kind == "E3"]
    assert len(e3) == 1 and e3[0].data["how"] == "promotes" and e3[0].data["move"] == "51. a8=Q+" and e3[0].index == 2
    taken = "8/2k4p/P7/8/8/8/8/6K1 w - - 0 50"
    r2 = EV.read_line(EV.make_line(taken, board_line(taken, ["a7", "Kb7", "a8=Q+", "Kxa8"]), chess.WHITE), stub(cp=0))
    assert not [e for e in r2.events if e.kind == "E3"]


def test_a_pawn_that_cannot_be_stopped_by_the_rule_of_the_square_and_the_score_read():
    fen = "8/7p/6k1/P7/8/8/7K/8 w - - 0 50"
    ucis = board_line(fen, ["Kh1", "Kg5"])         # the end: White to move, the king on g5 six squares from a8, the pawn 3
    assert EV.unstoppable(EV.make_line(fen, ucis, chess.WHITE).end, chess.WHITE) == [chess.A5]
    r = EV.read_line(EV.make_line(fen, ucis, chess.WHITE), stub(cp=500))
    e3 = [e for e in r.events if e.kind == "E3"]
    assert len(e3) == 1 and e3[0].data["how"] == "unstoppable" and e3[0].data["file"] == "a"
    r2 = EV.read_line(EV.make_line(fen, ucis, chess.WHITE), stub(cp=150))
    assert not [e for e in r2.events if e.kind == "E3"]
    near = "8/7p/8/1k6/P7/8/7K/8 w - - 0 50"       # the king inside the square: no claim
    assert EV.unstoppable(chess.Board(near), chess.WHITE) == []


TRAP = "6k1/5ppp/8/8/8/8/b1P3PP/K7 w - - 0 25"


def test_a_trapped_piece_then_taken_with_the_material_holding():
    fen = TRAP.replace("b1P3PP", "bPP3PP")         # a pawn on b2 to play b3
    ucis = board_line(fen, ["b3", "h6", "Kxa2"])
    r = EV.read_line(EV.make_line(fen, ucis, chess.WHITE), stub(cp=-100))   # +1.00 for White; root -2 + 1 = -1 needed
    e4 = [e for e in r.events if e.kind == "E4"]
    assert len(e4) == 1 and e4[0].data["piece"] == "bishop" and e4[0].data["square"] == "a2" and e4[0].index == 2
    r2 = EV.read_line(EV.make_line(fen, ucis, chess.WHITE), stub(cp=300))   # -3.00 for White: the material does not hold
    assert not [e for e in r2.events if e.kind == "E4"]


def test_mate_at_the_line_s_end_and_a_mate_threat():
    fen = "6k1/5ppp/8/q7/8/8/5PPP/4R1K1 w - - 0 30"
    r = EV.read_line(EV.make_line(fen, board_line(fen, ["h3", "Qa6", "Re8#"]), chess.WHITE), None)
    assert [(e.kind, e.data["how"], e.data["n"]) for e in r.events] == [("E5", "mate", 2)]
    thr = "6k1/5ppp/1n6/8/8/8/5PPP/R5K1 w - - 0 30"
    r2 = EV.read_line(EV.make_line(thr, board_line(thr, ["h3", "Na4", "Re1", "h6"]), chess.WHITE), None)
    e5 = [e for e in r2.events if e.kind == "E5"]
    assert e5 and e5[0].data == {"how": "threat", "move": "31. Re1", "mate_move": "Re8#"}


def test_checker_b_round_1_fixes():
    # a promotion in the line keeps E1, its pieces from the counts (P5): White's pawn takes the rook and queens
    fen = "r6k/1P6/8/8/8/8/6PP/6K1 w - - 0 40"
    r = EV.read_line(EV.make_line(fen, board_line(fen, ["h3", "Kg8", "bxa8=Q+", "Kf7"]), chess.WHITE), stub(cp=900))
    e1 = [e for e in r.events if e.kind == "E1"]
    assert e1 and e1[0].data["took"] == ["q", "r"] and e1[0].data["gave"] == ["p"] and e1[0].data["net"] == 13
    # a gain that is a promotion alone is E1 too (checker B, round 2)
    pro = "7k/1P6/8/8/8/8/6PP/6K1 w - - 0 40"
    r3 = EV.read_line(EV.make_line(pro, board_line(pro, ["h3", "Kg8", "b8=Q+", "Kf7"]), chess.WHITE), stub(cp=900))
    assert [(e.kind, e.data.get("took")) for e in r3.events if e.kind in ("E1", "E3")] == [("E3", None), ("E1", ["q"])]
    # the trade named only for one rook each or one queen each: a knight each is the plain "trades into a pawn ending"
    kn = "8/pp2kppp/2n5/8/3N4/1P6/P4PPP/6K1 w - - 0 30"
    r2 = EV.read_line(EV.make_line(kn, board_line(kn, ["Nxc6+", "bxc6", "Kf1", "Kd6"]), chess.WHITE), stub(cp=0))
    assert [e.data["trade"] for e in r2.events if e.kind == "E2"] == [None]
    # words, not substrings
    assert not EV.named(EV.Event("E5", 3, {"how": "mate"}), "This wins material.")
    assert not EV.names_mate("It is stalemate.") and EV.names_mate("This forces checkmate.")
    assert not EV.named(EV.Event("E3", 3, {"how": "promotes"}), "This lets White trade queens.")
    assert EV.named(EV.Event("E3", 3, {"how": "promotes"}), "This lets White promote the a-pawn.")


def test_the_line_is_cut_at_its_first_illegal_move():
    line = EV.make_line(chess.STARTING_FEN, ["e2e4", "e7e5", "e4e5", "g1f3"], chess.WHITE)
    assert len(line.moves) == 2


def test_order_and_named_by_today_s_card():
    ucis = board_line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"])
    r = EV.read_line(EV.make_line(TRADE, ucis, chess.WHITE), stub(cp=250))
    e2 = r.events[0]
    assert EV.named(e2, "This trades into a pawn ending.") and not EV.named(e2, "Rxa4+ would have won the pawn on a4.")
    e1 = EV.Event("E1", 2, {"took": ["n"]})
    assert EV.named(e1, "Rxd7 wins the knight on d7.") and not EV.named(e1, "Rxd7 wins a pawn.")
    assert EV.named(EV.Event("E5", 3, {"how": "mate"}), "This allows mate in 2.")
    assert [e.kind for e in sorted([EV.Event("E1", 1), EV.Event("E5", 1), EV.Event("E2", 1)],
                                   key=lambda e: EV.ORDER.index(e.kind))] == ["E5", "E2", "E1"]

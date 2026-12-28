"""COST-6 C and D (EXPLANATIONS.md "COST-6"): the price and the cause of "what his move allowed", and the two kinds added. No engine: the searches are canned.

The three positions of COST-5's round 1 that a marker found wrong are kept by position and line."""
from __future__ import annotations

import chess
import pytest

from zugzwang.core.cost import allowed as A


def item(fen: str, uci: str, best: str, after: str, cp: int, drop: float) -> dict:
    return {"fen": fen, "uci": uci, "best": best, "after": after.split(), "score_after": [cp, None], "drop": drop, "reply": None, "reply_label": None,
            "reply_best": after.split()[0]}


#: "26... Rh2 … wins it for a pawn": the piece comes back and more by the end of the line
COMES_BACK = item("7r/ppp1ppk1/5q2/4n1p1/5N2/3BB3/PPP3Q1/R3K3 b - - 3 26", "h8h2", "g7f8",
                  "g2h2 e5f3 e1e2 f6b2 e2f3 b2a1 f4h5 g7f8 f3e2 a1c3 e2f2 g5g4", -643, 3.35)
#: "13... Bxd4 … winning it": he had just taken a bishop there
HAD_TAKEN = item("r1b2rk1/pp1n1ppp/1q2p3/2pn4/2BP4/1P2P1Q1/PB2NPPP/R4RK1 b - - 1 13", "c5d4", "b6c7",
                 "b2d4 e6e5 d4b6 d7b6 c4d5 b6d5 g3e5 c8g4 f2f3 g4e6 g2g4", -603, 3.7)
#: "17. f3 leaves your rook on e3 unguarded": what let the pin in is the diagonal to the king
DIAGONAL = item("r2bk2r/3b1pp1/p1p5/1p2p3/4P1p1/1BP1R3/PP1N1PP1/R1B3K1 w kq - 2 17", "f2f3", "e3d3",
                "d8b6 d2f1 g4f3 g1f2 b6e3 c1e3 f3g2 f2g2 e8c8 f1d2 h8h3 d2f1 h3h4 f1g3 d7h3 g2f2 d8d6 a1g1 d6g6", -38, 3.96)


def test_a_gain_that_comes_back_is_not_said():
    assert "silent" in A.draft(COMES_BACK)


def test_the_price_counts_what_he_had_just_taken():
    s = A.draft(HAD_TAKEN)["sentence"]
    assert "winning it" not in s.replace("winning it for a bishop", ""), s          # never without the bishop he had just taken
    assert s.endswith("which allows 14. Bxd4, hitting your queen on b6 and your pawn on g7."), s        # SHIP-2 D: everything it hits, no price


def test_the_switches_off_give_back_cost5s_words(monkeypatch):
    monkeypatch.setattr(A, "PRICE", False)
    monkeypatch.setattr(A, "CAUSE", False)
    monkeypatch.setattr(A, "NEW_KINDS", ())
    assert "leaves your rook on e3 unguarded" in A.draft(DIAGONAL)["sentence"]
    assert "sentence" in A.draft(COMES_BACK)


def _search(needs):
    """After his move the reply wins; with the turn passed and after the best move it does not; on a board with a change undone it wins unless *needs* says so."""
    it = DIAGONAL
    b0 = chess.Board(it["fen"])
    best = b0.copy()
    best.push(chess.Move.from_uci(it["best"]))

    def search(board, move=None):
        good = board.board_fen() not in (b0.board_fen(), best.board_fen()) and not needs(board)
        pv = it["after"] if good else [move.uci()] if move else [next(iter(board.legal_moves)).uci()]
        return {"cp": 300 if good else -300, "mate": None, "pv": pv}
    return search


def test_a_change_the_tactic_does_not_need_is_not_named(monkeypatch):
    """Every change undone in turn, and the tactic still there each time: nothing is said."""
    real = A.same_tactic
    elsewhere = {chess.Board(DIAGONAL["fen"]).board_fen()}
    b = chess.Board(DIAGONAL["fen"])
    b.push(chess.Move.from_uci(DIAGONAL["best"]))
    elsewhere.add(b.board_fen())
    monkeypatch.setattr(A, "same_tactic", lambda root, *a: root.board_fen() not in elsewhere or real(root, *a))
    got = A.judge(DIAGONAL, _search(lambda board: False))
    assert "sentence" not in got and got["silent"] == "the change is not the cause"
    assert all(c["test"] == "still works" for c in got["cause"])


def test_the_line_his_pawn_opened_to_his_king_is_the_change():
    """The rook's guard put back, the pin still wins it; a piece back on f2, it does not."""
    got = A.judge(DIAGONAL, _search(lambda b: b.piece_at(chess.F2) is not None))
    assert [c["test"] for c in got["cause"]][-1] == "stopped" and got["change"]["kind"] == "ray"
    assert got["sentence"] == "17. f3 opens the diagonal to your king on g1, which allows 17... Bb6, pinning your rook on e3 to your king."


#: "19. Qe2 blocks your bishop's guard of your rook": with the guard the knight takes the rook all the same
GUARD_NO_HELP = item("r1bq1r1k/1pb2pp1/p1p4p/3pN2n/1P1P1P2/P2BP2P/1BQ3P1/4RRK1 w - - 1 19", "c2e2", "g2g4",
                     "h5g3 e2c2 g3f1 e1f1 d8d6 f1f2 c7d8", -73, 1.83)
#: "11... Bb4 … winning it for a pawn": the line gives a second pawn back
SECOND_PAWN = item("2kr1b1r/ppp3pp/2n2p2/3qp2b/3P4/4BN1P/PPPQBPP1/2KR3R b - - 1 11", "f8b4", "d5a2",
                   "c2c3 d5a2 c3b4 d8d6 d2c2 c6b4 e2c4 a2a5 c2c3 b4a2 c4a2 a5a2 c3a3 a2c4 a3c3 c4b5 d4d5 h8d8 b2b3 b7b6", 60, 3.72)


def test_a_guard_that_would_not_have_helped_is_not_the_cause():
    assert "blocks your bishop's guard" not in (A.draft(GUARD_NO_HELP).get("sentence") or "")


def test_the_price_is_the_whole_lines_where_more_comes_back():
    assert "for a pawn." not in (A.draft(SECOND_PAWN).get("sentence") or "")


# E, round 1's faults (position and line)
#: the queen left f3, from where it kept the knight out of g3
LANDING = item("r2qk2r/2p2p1p/ppn1b1p1/2b1p1Pn/4P3/2P2Q1P/PP1PB3/RNB1K1NR w KQkq - 3 14", "f3f1", "d2d3",
               "h5g3 f1g2 g3h1 g2h1 d8g5 g1f3 g5g3 e1d1 f7f5", -430, 1.97)
#: the g-pawn guarded f3: the king could take there by the static count, and the line does not
LANDING_BY_THE_LINE = item("7r/pb2kppp/4p3/2p1P3/2Pr4/2NB1P2/P3K1PP/R6R w - - 2 18", "g2g4", "a1b1",
                           "b7f3 e2e3 f3h1 a1h1 d4g4 h1b1 h8d8 c3e4 g4h4 e4c5 h4h5 b1b7 e7e8 c5e4", 11, 4.41)


@pytest.mark.parametrize("it, square", [(LANDING, "stops guarding g3"), (LANDING_BY_THE_LINE, "takes a guard away from your pawn on f3")])
def test_the_square_their_piece_lands_on_comes_first(it, square):
    assert square in A.draft(it)["sentence"]


@pytest.mark.parametrize("it", [
    # the rook on e6 was attacked and lost before the pawn moved
    item("r3q1k1/4p3/ppn1r1pp/2pp4/5N2/2Q5/PPP2PPP/R4RK1 b - - 2 22", "d5d4", "e6d6", "c3b3 e8f7 f4e6 a8a7 b3h3 c6e5", -457, 5.68),
    # an even trade of bishops, and another piece falls later
    item("r1b4r/6kp/p2b1p2/2pP3Q/4P3/6PB/n4P1P/R5K1 b - - 1 25", "c8h3", "a2b4",
         "h5h3 a2c3 h3d7 g7g6 d7d6 c3e4 d6f4 e4g5 g1g2 h7h5 f4c4 h8d8 a1e1 g5f7 e1e7 f7d6 c4c2 d6f5", -379, 2.34),
    # the best move leaves f4 too
    item("r5k1/ppp2ppp/2b5/4r3/4Pb2/1NPB2P1/PP3P1P/1K2R2R b - - 0 20", "f4g5", "f4h6",
         "f2f4 a8d8 b3d4 e5e7 f4g5 c6a4 b2b3 c7c5 b3a4 c5d4 e1d1", -464, 2.07)])
def test_a_cause_the_move_did_not_make_is_not_said(it):
    assert "silent" in A.draft(it)


def test_the_price_is_said_beside_a_second_piece_hit():
    """The checker of E: "winning it and hitting your rook on a1" left out the pawn he had just taken."""
    it = item("6k1/2q2ppp/8/6p1/8/2N5/3B1PPP/R5K1 w - - 0 20", "d2g5", "a1c1", "c7c3 a1d1 h7h6 g5e3 g8h7 g2g3", -300, 3.0)
    assert A.draft(it)["sentence"].endswith("20... Qxc3, winning it for a pawn and hitting your rook on a1.")


#: the king steps between his rook and his queen, onto the file of the pin
KING = item("r1b1rk2/p1p2p2/2n3p1/1pNp4/1P1P2P1/P1PBqP2/6K1/2RQ3R b - - 0 22", "f8e7", "c8g4", "h1e1 e3e1 d1e1 e7f8", -502, 3.5)


def test_a_king_that_walks_into_a_pin_is_the_change_and_is_never_lifted_off():
    """The board with the change undone had no black king: Stockfish died on it."""
    boards = []

    def search(board, move=None):
        boards.append(board.copy())
        after = board.piece_type_at(chess.E7) == chess.KING
        return {"cp": 500 if after else 0, "mate": None, "pv": KING["after"] if after else [(move or next(iter(board.legal_moves))).uci()]}
    got = A.judge(KING, search)
    assert got["sentence"] == "22... Ke7 puts your king on e7, which allows 23. Re1, pinning your queen to your king."
    assert all(b.is_valid() for b in boards)


# ── D: the kinds added ──────────────────────────────────────────────────────────────────────────────────────────────────

#: the rook was h3's only guard: ...Qc8 hits the pawn and takes it
COUNT = item("4kr2/pqr3pp/p2p1bp1/2pPp2n/2P1P3/1PB3RP/P2N1P2/1R1Q2K1 w - - 4 22", "g3g2", "g3f3", "b7c8 b3b4 c8h3 b1b3 c5b4 c3b4", -120, 1.51)
#: a loose pawn taken
LOOSE = item("r1bqkb1r/pp3pp1/5n1p/n1ppp3/4P3/N1PP2QP/PP3PP1/R1B1KBNR b KQkq - 2 11", "f8d6", "a5c6", "g3g7 h8h7 g7g3 c8e6 a3b5 d6b8", -78, 1.78)
#: Qg7 threatens mate on f8; the queen has to give herself up on h6
MATE = item("r1bk1r2/p6R/1p2p1Q1/8/8/2Pp4/PP1N1qP1/R6K b - - 1 27", "f2d2", "c8b7", "g6g7 d2h6 g7h6 f8f7 h7f7 c8d7 h6h4 d8c7", -907, 4.38)


def test_a_square_attacked_by_more_than_guard_it():
    d = A.draft(COUNT)
    assert d["named"] == "count"
    assert d["sentence"] == "22. Rg2 leaves your pawn on h3 unguarded, which allows 22... Qc8, hitting your pawn on h3 and winning it."
    assert A.draft(LOOSE)["sentence"].startswith("11... Bd6 leaves your pawn on g7 unguarded, which allows 12. Qxg7, winning it")


def test_a_mate_threat_that_wins_a_piece():
    d = A.draft(MATE)
    assert d["named"] == "mate threat"
    assert "threatening mate on f8 and winning your queen for a knight." in d["sentence"]


def test_a_count_is_held_by_the_drop():
    assert A.draft({**COUNT, "drop": 0.7})["silent"] == "the drop does not hold the count"
    assert "silent" in A.draft({**COUNT, "drop": 3.0})


@pytest.mark.parametrize("it", [COUNT, LOOSE, MATE])
def test_the_kinds_off_say_nothing(monkeypatch, it):
    monkeypatch.setattr(A, "NEW_KINDS", ())
    assert A.punishment(it)["silent"] == "no tactic that wins"

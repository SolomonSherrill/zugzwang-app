"""POS-2 B: the tighter rules (zugzwang/positional/tight.py; POSITIONAL.md "POS-2", "The candidates"), on constructed cases."""
from __future__ import annotations

import chess

from zugzwang.positional import tight as T

W, B = chess.WHITE, chess.BLACK
# Black's d5 hole: Black pawns c6, e6 (moved past d6? no: they stand beside it on rank 6), White knight on f4 attacks d5
MID = "r2q1rk1/pp3ppp/2p1pn2/8/3P1N2/2N5/PP3PPP/R2Q1RK1 w - - 0 1"


def test_w0_counts_captures():
    # Black's d5: a pawn on b7 can reach c6 by one push (rank 6) and cover d5 from c6: not weak even by POS-1? POS-1 looks
    # at adjacent files only; W0 also sees a pawn two files away that can capture its way there
    b = chess.Board("4k3/1p6/8/8/8/8/8/4K3 w - - 0 1")
    assert not T.w0(b, B, chess.D5)          # b7 -> (b6) xc6? |b - c| = 1 <= 6 - 1 - ... reaches c6 by a capture
    b = chess.Board("4k3/p7/8/8/8/8/8/4K3 w - - 0 1")
    assert T.w0(b, B, chess.D5)              # a7 cannot reach c6 (two files over with one rank to go)
    b = chess.Board("4k3/7p/8/8/8/8/8/4K3 w - - 0 1")
    assert T.w0(b, B, chess.D5)              # h7 is too far from c6 / e6


def test_w1_needs_a_pawn_beside_the_square():
    b = chess.Board("4k3/8/2p5/8/8/8/8/4K3 w - - 0 1")
    assert T.w1(b, B, chess.D5)
    b = chess.Board("4k3/8/7p/8/8/8/8/4K3 w - - 0 1")
    assert not T.w1(b, B, chess.D5)


def test_w2_not_an_endgame():
    assert T.not_endgame(chess.Board(MID))
    assert not T.not_endgame(chess.Board("4k3/8/2p1p3/8/3N4/8/8/4K3 w - - 0 1"))


def test_wa_a_knight_on_the_hole_not_taken_next():
    b = chess.Board(MID)
    assert chess.D5 not in T.targets("Wa", b, W)[0]     # c6 and e6 pawns attack d5: covered, not weak
    # Black pawns on c5 and e5: d5 is not weak under W0 (b7 can still capture its way to c6); d6 is
    b = chess.Board("r2q1rk1/pp3ppp/5n2/1Np1p3/4P3/5N2/PP3PPP/R2Q1RK1 w - - 0 1")
    t = T.targets("Wa", b, W)[0]
    assert chess.D6 in t and chess.D5 not in t
    assert T.hit_at("Wa", b, ["b5d6", "a7a6"], W, chess.D6) == 0
    assert T.hit_at("Wa", b, ["b5d6", "d8d6"], W, chess.D6) == -1         # taken next ply
    assert T.hit_at("Wa", b, ["d1d3", "a7a6", "d3d6", "a6a5"], W, chess.D6) == -1  # a queen: only minor pieces in Wa
    assert T.hit_at("Wb", b, ["d1d3", "a7a6", "d3d6", "a6a5"], W, chess.D6) == 2
    assert T.sentence("Wa", b, ["b5d6", "a7a6"], W, chess.D6, 0) == (
        "The engine's line puts White's knight on d6 (Nd6), a square no Black pawn can ever cover.")

def test_wc_allows_endgames_wa_does_not():
    b = chess.Board("4k3/8/8/2p1p3/8/2N5/8/4K3 w - - 0 1")
    assert T.targets("Wa", b, W) == ([], [])
    assert chess.D5 in T.targets("Wc", b, W)[0]


def test_rook_rules():
    b = chess.Board("6k1/1R3ppp/8/8/8/8/5PPP/6K1 w - - 0 1")
    assert T.targets("Ra", b, W)[0] == [chess.B7]
    assert T.hit_at("Ra", b, ["b7f7", "g8h8"], W, chess.B7) == 0           # takes the f7 pawn along the seventh
    assert T.hit_at("Ra", b, ["b7b8"], W, chess.B7) == 0                   # mate from the seventh onto the eighth
    assert T.hit_at("Ra", b, ["b7b1", "g8f8", "b1b8"], W, chess.B7) == -1  # left the seventh first
    b = chess.Board("4k3/1R3ppp/5n2/8/8/8/5PPP/6K1 w - - 0 1")
    assert T.hit_at("Ra", b, ["b7f7", "e8f7"], W, chess.B7) == -1          # taken next ply


def test_king_rules():
    b = chess.Board("6k1/5ppp/8/6N1/8/3Q4/5PPP/6K1 w - - 0 1")            # the knight (f7, h7) and queen (g6) aim at the zone
    assert T.targets("Ka", b, W)[0] == [chess.G8]
    assert T.hit_at("Ka", b, ["d3d8"], W, chess.G8) == 0                    # a quiet check (mate here)
    assert T.hit_at("Kb", b, ["d3h7", "g8f8", "h7h8", "f8e7"], W, chess.G8) == 2   # Qxh7+ and Qh8+
    assert T.sentence("Kb", b, ["d3h7", "g8f8", "h7h8", "f8e7"], W, chess.G8, 2) == (
        "The engine's line goes after Black's king: Qxh7+ and Qh8+ give check.")
    nq = chess.Board("6k1/5ppp/8/6N1/8/3B4/5PPP/6K1 w - - 0 1")            # a bishop for the queen
    assert T.targets("Ka", nq, W) == ([], [])                               # K1: no queen
    assert T.targets("Kc", nq, W)[0] == [chess.G8]

def test_passed_push_not_capture():
    b = chess.Board("6k1/5ppp/8/2p5/1P6/8/5PPP/6K1 w - - 0 1")
    assert T.targets("P", b, W)[0] == []                                    # c5 stands ahead on the next file
    b = chess.Board("6k1/5ppp/8/8/1P6/8/5PPP/6K1 w - - 0 1")
    assert T.targets("P", b, W)[0] == [chess.B4]
    assert T.hit_at("P", b, ["b4b5"], W, chess.B4) == 0
    assert T.sentence("P", b, ["b4b5"], W, chess.B4, 0) == "The engine's line pushes the passed b-pawn (b5)."

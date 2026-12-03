"""EVAL-0 B: the concepts on constructed positions (no engine, no data)."""
import random

import chess

from tools.eval0 import concepts as K
from tools.eval0 import extract_db as X


def vals(fen):
    return {n: (w[0], b[0]) for n, (w, b) in K.compute(chess.Board(fen)).items()}


def names(fen, concept, colour):
    return K.describe(concept, K.FUNCS[concept](chess.Board(fen), colour)[1])


def test_thirty_nine_concepts_eighty_inputs():
    assert len(K.NAMES) == 39 and len(set(K.NAMES)) == 39
    assert len(K.INPUTS) == 80 and K.INPUTS[-2:] == ["stm", "phase"]
    assert set(K.FAMILY.values()) == set(K.FAMILY_NAMES)


def test_start_position():
    v = vals(chess.STARTING_FEN)
    expect = {"pawns": 8, "knights": 2, "bishops": 2, "rooks": 2, "queens": 1, "connected": 8, "islands": 1,
              "knight_mob": 4, "bishop_scope": 4, "bishop_pair": 1, "shield": 3, "space": 8, "loose": 2}
    for n in K.NAMES:
        assert v[n] == (expect.get(n, 0),) * 2, n
    assert K.phase(chess.Board()) == 1.0


def test_pawn_structure():
    fen = "6k1/5ppp/8/1P6/P7/4P3/4P3/6K1 w - - 0 1"
    v = vals(fen)
    assert v["passed"] == (2, 2)
    assert v["passed_rank"] == (5, 0)          # a4 counts 2, b5 counts 3; g7 and h7 count 0
    assert v["protected_passed"] == (1, 0)
    assert v["isolated"] == (2, 0) and v["doubled"] == (1, 0)
    assert names(fen, "connected", chess.WHITE) == "b5"   # a4 is ahead of no neighbour
    assert v["islands"] == (2, 1)
    assert v["holes"] == (0, 2)
    assert K.phase(chess.Board(fen)) == 0.0


def test_scope_and_rooks():
    fen = "4k3/8/8/3B4/8/1P3p2/8/R3K2R w - - 0 1"
    assert names(fen, "bishop_scope", chess.WHITE) == "from d5: e6 f7 g8 e4 f3 c6 b7 a8 c4 b3"
    v = vals(fen)
    assert v["bishop_scope"] == (10, 0)
    assert v["rook_open"] == (2, 0) and v["rook_half_open"] == (0, 0)
    assert v["rook_mob"] == (19, 0)
    assert v["king_stuck"] == (1, 1)
    b = chess.Board("4k3/p7/8/8/8/8/8/R3K3 w - - 0 1")
    assert K.rook_half_open(b, chess.WHITE)[0] == 1 and K.rook_open(b, chess.WHITE)[0] == 0


def test_king_safety():
    fen = "4k3/8/8/3B4/8/1P3p2/8/R3K2R w - - 0 1"
    assert names(fen, "king_free", chess.WHITE) == "d1, f1, d2, f2"     # e2 is attacked by the f3 pawn
    assert names(fen, "king_free", chess.BLACK) == "d7, e7, d8, f8"     # f7 is the bishop's
    assert names(fen, "zone_attacked", chess.BLACK) == "e6, f7"
    back = "6k1/5ppp/8/8/8/8/5PPP/3r2K1 w - - 0 1"
    assert K.king_free(chess.Board(back), chess.WHITE)[0] == 0         # h1 is behind the king on the rook's rank
    v = vals("6k1/5ppp/8/1P6/P7/4P3/4P3/6K1 w - - 0 1")
    assert v["shield"] == (0, 3) and v["king_open_files"] == (3, 0) and v["castled"] == (1, 1)


def test_threats():
    fen = "r3k2r/ppp2ppp/2n5/3q4/3P4/2N5/PP3PPP/R2QK2R b KQkq - 0 1"
    assert names(fen, "hanging", chess.WHITE) == "g2"
    assert names(fen, "hanging", chess.BLACK) == "d5"
    assert names(fen, "attacked_by_lesser", chess.BLACK) == "d5"
    assert names(fen, "loose", chess.WHITE) == "h1"
    assert names(fen, "loose", chess.BLACK) == "d5, a8, h8"


def test_centre_counts_attackers_per_square():
    b = chess.Board("4k3/8/8/8/8/4P3/8/4K3 w - - 0 1")
    assert K.centre(b, chess.WHITE)[0] == 1                 # e3 hits d4 (and f4, not a centre square)
    b = chess.Board("4k3/8/8/8/8/2N5/8/4K3 w - - 0 1")
    assert K.centre(b, chess.WHITE)[0] == 2                 # the knight hits d5 and e4


def test_mirror_swaps_the_sides():
    rnd = random.Random(20261202)
    for _ in range(40):
        b = chess.Board()
        for _ in range(rnd.randrange(4, 60)):
            moves = list(b.legal_moves)
            if not moves:
                break
            b.push(rnd.choice(moves))
        v, vm = K.vector(b), K.vector(b.mirror())
        for i in range(39):
            assert v[2 * i] == vm[2 * i + 1] and v[2 * i + 1] == vm[2 * i], (b.fen(), K.NAMES[i])
        assert v[-2] == 1 - vm[-2] and v[-1] == vm[-1]


def test_board_phase():
    assert K.board_phase(chess.Board()) == "opening"
    assert K.board_phase(chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")) == "endgame"


def test_database_label_takes_the_deepest():
    rec = {"fen": "8/8/8/8/8/8/8/K6k w - -", "evals": [
        {"pvs": [{"cp": 10, "line": "a1a2"}], "depth": 20, "knodes": 5},
        {"pvs": [{"cp": 30, "line": "a1b2 h1g1"}, {"cp": 5, "line": "a1b1"}], "depth": 30, "knodes": 1},
        {"pvs": [{"mate": 3, "line": "a1b1"}], "depth": 30, "knodes": 2}]}
    lab = X.label(rec)
    assert lab["mate"] == 3 and lab["cp"] is None and lab["depth"] == 30 and lab["first"] == ["a1b1"]
    assert X.label({"fen": "x", "evals": []}) is None


def test_the_concepts_only_tested_at_zero_above_zero():
    # Checker B's note: these nine were asserted only at 0 (the start position) and through the mirror test.
    one = [
        ("4k3/8/8/4p3/2P5/3P4/8/4K3 w - - 0 1", "backward", 1, "d3"),        # e5 hits d4; c4 is ahead of d3
        ("4k3/8/8/8/8/8/8/B3K3 w - - 0 1", "bishop_mob", 7, None),           # b2..h8
        ("4k3/8/8/8/8/8/8/Q3K3 w - - 0 1", "queen_mob", 17, None),           # b1-d1, a2-a8, b2-h8
        ("4k3/8/4p3/3pP3/3P4/2P5/8/2B1K3 w - - 0 1", "bad_bishop", 1, None),  # c3 d4 e5 dark, d4 e5 blocked
        ("4k3/R7/8/8/8/8/8/4K3 w - - 0 1", "rook_seventh", 1, None),
        ("4k3/8/8/8/8/2N5/8/1N2KB2 w - - 0 1", "developed", 1, None),        # Nc3 only
        ("4k3/8/8/8/8/8/2P5/N3K3 w - - 0 1", "restricted", 1, None),         # Na1: b3 only
        ("4k3/8/8/8/8/8/r7/4K3 w - - 0 1", "king_attackers", 1, None),       # Ra2 hits d2 e2 f2
        ("4k3/8/8/3N4/4P3/8/8/4K3 w - - 0 1", "outposts", 1, None),          # Nd5, no c/e pawn above, e4 defends
    ]
    for fen, concept, value, sq in one:
        b = chess.Board(fen)
        assert K.FUNCS[concept](b, chess.WHITE)[0] == value, concept
        assert K.FUNCS[concept](b.mirror(), chess.BLACK)[0] == value, concept
        if sq:
            assert names(fen, concept, chess.WHITE) == sq


def test_space_can_be_zero():
    # Checker B: the marks had no zero item for space (none in the pool); its zero needs all twelve squares
    # (c-f, ranks 2-4) filled by own pawns or hit by enemy pawns.
    fen = "4k3/8/8/1p1pp1p1/1p1pp3/8/2PPPP2/4K3 w - - 0 1"
    assert K.FUNCS["space"](chess.Board(fen), chess.WHITE)[0] == 0
    assert K.FUNCS["space"](chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1"), chess.WHITE)[0] == 12

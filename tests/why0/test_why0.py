"""WHY-0 B: the study's board helpers and decisions on constructed cases (no engine, no database)."""
import chess

from tools.why0 import decide as D
from tools.why0 import reasons as RS


def test_king_flights_counts_free_unattacked_squares():
    b = chess.Board("6k1/5ppp/8/8/8/B7/8/6K1 w - - 0 1")
    # the black king on g8: the bishop on a3 covers f8, so h8 is its one flight
    assert [chess.square_name(s) for s in RS.king_flights(b, chess.BLACK)] == ["h8"]
    b1 = chess.Board("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1")
    # in check along the back rank: h8 is behind the king on the rook's line, so it is no flight either
    assert RS.king_flights(b1, chess.BLACK) == []
    b2 = chess.Board("6k1/5ppp/8/8/8/8/8/6K1 w - - 0 1")
    assert sorted(chess.square_name(s) for s in RS.king_flights(b2, chess.BLACK)) == ["f8", "h8"]


def test_where_after_follows_the_moved_piece_and_the_castling_rook():
    b = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    assert RS.where_after(b, chess.Move.from_uci("e1g1"), chess.H1) == chess.F1
    assert RS.where_after(b, chess.Move.from_uci("e1c1"), chess.A1) == chess.D1
    assert RS.where_after(b, chess.Move.from_uci("a1a5"), chess.A1) == chess.A5
    assert RS.where_after(b, chess.Move.from_uci("a1a5"), chess.H1) == chess.H1


def test_numbered_moves():
    b = chess.Board()
    assert D.numbered(b, "e2e4") == "1.e4"
    b.push_uci("e2e4")
    assert D.numbered(b, "e7e5") == "1...e5"
    assert D.line_san(chess.Board(), ["e2e4", "e7e5", "g1f3"]) == "1.e4 e5 2.Nf3"


def _raw(V, improves, moves):
    """A raw record with no pass (so only 'improves' can fire) and given move values."""
    return {"uci": moves[0], "fen": chess.STARTING_FEN, "moves": moves, "V": V, "vbest": max(V.values()), "pass": None,
            "prevents": {}, "saves": [], "prepares": [], "frees": [], "f": chess.E2,
            "improves": {u: {"d": d, "det": {"passed_new": [], "katt_after": 0, "kfl_taken": []}} for u, d in improves.items()},
            "pv": {moves[0]: [moves[0]]}}


def test_main_point_is_the_largest_gap_to_a_near_minimal_alternative():
    moves = ["e2e4", "d2d4", "g1f3", "a2a3"]
    V = {"e2e4": 0.55, "d2d4": 0.54, "g1f3": 0.53, "a2a3": 0.40}
    imp = {"e2e4": {"mobility": 3, "restricts": 1}, "d2d4": {"mobility": 2, "restricts": 0},
           "g1f3": {"mobility": 0, "restricts": 1}, "a2a3": {"mobility": 0, "restricts": 0}}
    r = _raw(V, imp, moves)
    mp = D.main_point(r, 0.05, 0.10)
    # mobility: the best alternative without it keeping 'restricts' is g1f3 (0.02 worse); restricts: d2d4 (0.01 worse)
    assert mp["W"][("improves", "mobility")]["alt"] == "g1f3"
    assert mp["W"][("improves", "restricts")]["alt"] == "d2d4"
    assert mp["main"] is None                       # neither gap reaches theta 0.10
    mp2 = D.main_point(r, 0.05, 0.02)
    assert mp2["main"] == ("improves", "mobility")


def test_no_claim_without_an_alternative_lacking_the_reason():
    moves = ["e2e4", "d2d4"]
    r = _raw({"e2e4": 0.6, "d2d4": 0.4}, {"e2e4": {"mobility": 2}, "d2d4": {"mobility": 1}}, moves)
    mp = D.main_point(r, 0.05, 0.02)
    assert mp["W"][("improves", "mobility")] is None
    assert mp["main"] is None


def test_zugzwang_blocks_pass_claims():
    r = _raw({"e2e4": 0.5}, {"e2e4": {}}, ["e2e4"])
    r["pass"] = {"V": 0.53, "pv": ["e7e5"], "proven": True, "t_san": "e5"}
    r["prevents"] = {"e2e4": {"illegal": True}}
    assert D.zugzwang(r)
    assert not D.prevents_has(r, "e2e4", 0.05)
    r["pass"]["V"] = 0.30
    assert D.prevents_has(r, "e2e4", 0.05)


def test_specific_reason_wins_a_tie():
    assert D.pick({("improves", "mobility"): 0.20, ("saves", 12): 0.195}, 0.05) == ("saves", 12)
    assert D.pick({("improves", "mobility"): 0.20, ("saves", 12): 0.15}, 0.05) == ("improves", "mobility")

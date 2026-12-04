"""EFFECTS-2B B: his notes into the effects (EVAL.md "EFFECTS-2, part two", "B"), on his ticks page's moves (T...) and constructed
positions. No engine, no data: each case is its board and move."""
import chess

from tools.effects2 import board as G
from tools.effects2 import effects as EF
from tools.effects2 import wording as W
from tools.eval0 import concepts as K

# id: (FEN before the move, the move)
CASES = {
    "T015": ("r2qr1k1/pp1nbpp1/4pn1p/3pN1B1/3P4/2NQ4/PPP1RPPP/R5K1 w - - 0 13", "g5h4"),
    "T029": ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2e4"),
    "T032": ("2kr1b1r/ppp2pp1/2q2p1p/3p4/3P4/2N1P3/PPP1QPPP/2KR3R b - - 3 11", "f8b4"),
    "T034": ("b3r2k/3p2p1/p6p/1p4q1/3Bp3/1PQ4P/PP4P1/4R2K b - - 2 23", "e4e3"),
    "T045": ("5bk1/7p/2p3p1/p3Br2/P1q5/2P3Q1/5PPP/R3R1K1 b - - 0 29", "f8c5"),
    "T060": ("3r4/R1Np3k/3B4/3P4/7p/8/1P6/6K1 w - - 0 42", "d6e7"),
    "T063": ("8/R4p2/P3k3/5ppp/8/4K2P/2r2PP1/8 b - - 0 42", "f7f6"),
    "T067": ("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2", "b8c6"),
    "T105": ("rnbqkbnr/pp3ppp/8/1Bp1p3/3PN3/2P5/PP3PPP/R1BQK1NR b KQkq - 1 6", "b8c6"),
    "T113": ("rnb1k1n1/ppp5/8/4p1P1/4pPp1/N1P3N1/P7/Q3KB1r b q - 1 15", "h1h2"),
    "T130": ("1kr5/p6p/1p4p1/2pQ1p2/8/8/PPP2P1P/2K1R3 w - - 1 32", "e1e7"),
    # constructed
    "mate_threat": ("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3", "d1h5"),
    "mate_threat_kept": ("r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", "a2a3"),
    "check": ("rnbqkbnr/ppppp1pp/8/5p2/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "d1h5"),
    "mate": ("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2", "d8h4"),
    "knight_saved": ("rnbqkb1r/pppp1ppp/5n2/4P3/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 3", "f6d5"),
    "rook_not_lost": ("4r1k1/8/8/8/3r4/8/4N3/4K3 b - - 0 1", "d4a4"),
    "file_opened": ("4k3/8/8/3p4/4P3/8/8/4R1K1 w - - 0 1", "e4d5"),
    "file_closed": ("4k3/8/8/3n4/2P1P3/8/3r4/6K1 w - - 0 1", "e4d5"),
    # B6's round (marks3): the false classes, each now silent (EVAL.md "EFFECTS-2, part two", B6)
    "file_closed_lost": ("4k3/8/8/3n4/4P3/8/3r4/6K1 w - - 0 1", "e4d5"),
    "aimed_before": ("r6k/pp2r1pP/2p2pQ1/4p1P1/3pP3/q7/5P2/2R2RK1 b - - 0 31", "a3f3"),
    "check_save": ("3Q4/6pk/3R1p1p/p3p3/8/4q1P1/7P/7K b - - 6 35", "e3e1"),
    "opened_lost": ("r3k1nr/2p4b/p3pp2/1p1p2p1/3P2P1/3BP3/Pq1N2P1/R2QK2R b KQkq - 1 18", "h7d3"),
    "castle": ("5k2/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1"),
    "line_lost": ("r2q1rk1/4p1b1/5Pp1/pp6/2p5/5RPP/3B1P2/R1n3K1 w - - 0 25", "f6g7"),
}


def boards(k):
    fen, uci = CASES[k]
    b = chess.Board(fen)
    y = chess.Move.from_uci(uci)
    a = b.copy()
    a.push(y)
    return b, y, a


def test_b5_mate_threat_his_t130():
    a = boards("T130")[2]
    assert W.mate_threat(a) == [("M", "threatens mate in one", {"mate": "d5b7"})]


def test_b5_mate_threat_constructed():
    assert W.mate_threat(boards("mate_threat")[2])[0][1] == "threatens mate in one"
    assert W.mate_threat(boards("mate_threat_kept")[2])[0][1] == "threatens mate in one"   # literal: a threat already there is said
    assert W.mate_threat(boards("check")[2]) == []                                         # a check: never
    assert W.mate_threat(boards("mate")[2]) == []                                          # a mate: never
    assert W.mate_threat(boards("T029")[2]) == []


def test_b5_first_in_the_hand_order():
    effs = [{"tag": "N4", "phrase": "wins a pawn", "good": True, "size": None, "rank": EF.RANK["N4"]},
            {"tag": "M", "phrase": "threatens mate in one", "good": True, "size": None, "rank": EF.RANK["M"]}]
    assert EF.say(EF.combine(effs)) == "threatens mate in one and wins a pawn"


def test_b1_saves_from_a_cheaper_attacker_his_t015():
    b, y, a = boards("T015")
    units = W.saved_units(b, y, a, W.changed_down("attacked_by_lesser", b, a, y, b.turn))
    assert W.saves_phrase(units) == "saves your bishop"


def test_b1_both_concepts_one_effect_his_t113():
    b, y, a = boards("T113")
    s1 = W.saved_units(b, y, a, W.changed_down("attacked_by_lesser", b, a, y, b.turn))
    s2 = W.saved_units(b, y, a, W.changed_down("hanging", b, a, y, b.turn))
    assert s1 == s2 and W.saves_phrase(s1) == "saves your rook"
    out = EF._merge_saves([{"concept": "attacked_by_lesser", "phrase": "saves your rook", "size": 0.3, "saves": s1},
                           {"concept": "hanging", "phrase": "saves your rook", "size": 0.5, "saves": s2},
                           {"concept": "space", "phrase": "gains space", "size": 0.2}])
    assert [e["phrase"] for e in out] == ["saves your rook", "gains space"]
    assert out[0]["size"] == 0.5 and out[0]["concepts"] == ["attacked_by_lesser", "hanging"]


def test_b1_a_cheaper_attacker_unit_that_would_not_be_lost_keeps_its_phrase():
    b, y, a = boards("rook_not_lost")         # their knight attacks the rook but is pinned to its king: not lost
    assert W.changed_down("attacked_by_lesser", b, a, y, b.turn) == {chess.D4}
    assert W.saved_units(b, y, a, {chess.D4}) == []


def test_b1_a_knight_attacked_by_a_pawn_moves_away():
    b, y, a = boards("knight_saved")          # the e5 pawn attacks the f6 knight; it goes to d5
    assert W.saves_phrase(W.saved_units(b, y, a, {chess.F6})) == "saves your knight"


def test_b1_his_t105_pinned_defender_is_silent():
    b, y, a = boards("T105")                  # 6...Nc6 "defends" e5, but the knight is pinned to the king by Bb5
    assert W.saved_units(b, y, a, {chess.E5, chess.C5}) == []


def test_b2_mobility_by_what_happened():
    b, y, a = boards("T029")
    assert W.mobility_phrase(b, y, a, chess.QUEEN) == ("opens up your queen", "opened")
    assert W.mobility_phrase(b, y, a, chess.BISHOP) == ("opens up your bishop", "opened")
    b, y, a = boards("T067")
    assert W.mobility_phrase(b, y, a, chess.KNIGHT) == ("puts your knight on a more active square", "moved")
    b, y, a = boards("T032")
    assert W.mobility_phrase(b, y, a, chess.ROOK) == ("opens up your rooks", "opened")
    b, y, a = boards("T029")
    assert W.mobility_phrase(b, y, a, chess.ROOK) == (None, None)        # nothing grew: the old phrase stays


def test_b3_the_attack_on_their_king():
    b, y, a = boards("T045")
    assert W.attack_phrase(y, a, W.new_king_attackers(b, y, a)) == ("aims your bishop at their king", "moved")
    b, y, a = boards("T034")
    assert W.attack_phrase(y, a, W.new_king_attackers(b, y, a)) == ("opens your bishop's line to their king", "uncovered")
    assert W.joined_phrase(chess.KNIGHT) == "puts your knight on a more active square, aimed at their king"
    assert W.attack_phrase(y, a, []) == (None, None)


def test_b3_effects1s_count_his_t060():
    b, y, a = boards("T060")
    new = W.new_zone_attackers(b, y, a, b)
    assert W.attack_phrase(y, a, new)[0] == "aims your bishop at their king"


def test_b4_pawn_moves_and_ranks_and_files():
    b, y, a = boards("T063")                  # 42...f6: "takes their rook off your second rank" (his note): silent
    assert W.pawn_line(b, y, a, b, "rook_seventh", not b.turn) == ("c", None, None)
    b, y, a = boards("file_opened")
    assert W.pawn_line(b, y, a, b, "rook_open", b.turn) == ("b", "opens the e-file for your rook", True)
    b, y, a = boards("file_closed")
    p0 = b.copy()
    p0.remove_piece_at(chess.D5)
    assert W.pawn_line(b, y, a, p0, "rook_open", not b.turn) == ("a", "closes the d-file on their rook", True)


def test_b_switches_and_part_one():
    assert EF.PART1 | set(EF.B_SWITCHES) == EF.ALL and not EF.PART1 & set(EF.B_SWITCHES)
    assert K.FUNCS["king_attackers"]                                     # EFFECTS-1's count is the one B3 reads for its phrase
    assert G.king_attack(*boards("T045")[:3])[0][2]["new"] == [chess.C5]


def test_b6_round_false_classes_silent():
    """marks3's false classes (B070, B126, B356, B340, B039's kind): none says its old claim now."""
    b, y, a = boards("file_closed_lost")
    p0 = b.copy()
    p0.remove_piece_at(chess.D5)
    assert W.pawn_line(b, y, a, p0, "rook_open", not b.turn)[0] == "c"          # the pawn on the file is lost to the rook
    b, y, a = boards("aimed_before")
    assert W.zone_new(y, a, b, [y.to_square]) == []                            # the queen hit their broad zone already
    b, y, a = boards("check_save")
    assert W.check_delays(a, y, chess.A5, b.turn)                             # the check only delays Qxa5
    b, y, a = boards("opened_lost")
    assert W.mobility_phrase(b, y, a, chess.ROOK) == (None, None)               # Rh8 opened onto Rh1xh8
    b, y, a = boards("line_lost")
    assert W.attack_phrase(y, a, [chess.F3]) == (None, None)                  # Rf3 opened onto Rf8xf3


def test_b_checker_castling_rook_moved():
    """B's checker (round 1): the castled rook is the moved piece ("aims"), not a piece the move uncovered."""
    b, y, a = boards("castle")
    assert W.zone_new(y, a, b, [chess.F1]) == [chess.F1]
    assert W.attack_phrase(y, a, [chess.F1]) == ("aims your rook at their king", "moved")

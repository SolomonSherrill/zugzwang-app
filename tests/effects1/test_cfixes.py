"""EFFECTS-1 C: the fixes from C's markers (F13-F22) on constructed positions (no engine, no data)."""
import chess

from tools.effects1 import fixes as X
from .test_fixes import QUIET, SPLITS, FakeEffects, after, names


def test_f13_the_moved_piece_taken_in_the_line():
    b, y, a = after("4k3/8/3p4/8/8/5N2/8/4K3 w - - 0 1", "f3e5")
    assert X.taken_in_line(a, y, ["d6e5"])                                     # the first reply takes it
    assert X.taken_in_line(a, y, ["e8e7", "e1e2", "d6e5"])                     # the second reply
    assert not X.taken_in_line(a, y, ["e8e7", "e1e2", "e7e8", "e2e1", "d6e5"])  # the third: too late
    assert not X.taken_in_line(a, y, ["e8e7", "e5c6", "d6d5"])                 # it moved on first
    assert not X.taken_in_line(a, y, ["e8d8"])
    eff = [("knight_mob", True, 2, 0.2, 0.2, 2)]
    fen = "4k3/8/3p4/8/8/5N2/8/4K3 w - - 0 1"
    assert names(FakeEffects(fen, "f3e5", eff, stored_after=["d6e5"]), frozenset({"F13"})) == []
    assert names(FakeEffects(fen, "f3e5", eff, stored_after=["e8d8"]), frozenset({"F13"})) == [("knight_mob", True, True)]


def test_f14_pawn_or_piece_and_f15_the_cost_happens():
    b, y, a = after("3qk3/8/8/3p4/8/8/8/3QK3 b - - 0 1", "d8b6")           # Qb6 lets go of d5, which Qd1 attacks
    assert X.hanging_change(b, a, y, chess.BLACK, True) == ({chess.D5}, True)
    b, y, a = after("3qk3/8/8/3n4/8/8/8/3QK3 b - - 0 1", "d8b6")
    assert X.hanging_change(b, a, y, chess.BLACK, True) == ({chess.D5}, False)
    assert X.hanging_phrase(True, True, True) == "leaves a pawn of yours hanging"
    assert X.hanging_phrase(False, True, False) == "attacks an undefended piece of theirs"
    assert X.hanging_phrase(False, False, True) == "lets them off with a hanging pawn"
    assert X.takes_on(a, ["d1d5"], {chess.D5}) and not X.takes_on(a, ["e1e2"], {chess.D5})
    fen, eff = "3qk3/8/8/3p4/8/8/8/3QK3 b - - 0 1", [("hanging", False, 1, -0.1, -0.1, 1)]   # Black moves: Black's column is own
    fx = FakeEffects(fen, "d8b6", eff, stored_after=["d1d5"])
    assert [e["phrase"] for e in fx.effects(0, frozenset({"F14", "F15"}))] == ["leaves a pawn of yours hanging"]
    assert [e["phrase"] for e in fx.effects(0, X.NONE)] == ["leaves something of yours hanging"]
    fx = FakeEffects(fen, "d8b6", eff, stored_after=["e1e2"])               # the line does not take it
    assert names(fx, frozenset({"F15"})) == [] and names(fx, X.NONE) == [("hanging", True, True)]


def test_f16_castled_in_check_f17_seventh_on_a_king_move():
    eff = [("castled", True, -1, -0.1, -0.1, -1), ("rook_seventh", False, 1, -0.1, -0.1, 1)]
    fx = FakeEffects(*QUIET, eff, facts={"in_check": True, "king_move": True})
    assert names(fx, frozenset({"F16", "F17"})) == []
    assert len(names(fx, X.NONE)) == 2
    fx = FakeEffects(*QUIET, eff)                                           # not in check, not a king move: both said
    assert len(names(fx, frozenset({"F16", "F17"}))) == 2


def test_f18_half_open_to_open_f19_backward_to_isolated():
    fen = "4k3/5p2/8/8/8/8/8/5R1K w - - 0 1"                                # Rf1 (half-open) to e1 (open)
    b, y, a = after(fen, "f1e1")
    assert X.count_up("rook_open", b, a, chess.WHITE)
    fx = FakeEffects(fen, "f1e1", [("rook_half_open", True, -1, -0.1, -0.1, -1)])
    assert names(fx, frozenset({"F18"})) == [] and names(fx, X.NONE) == [("rook_half_open", True, False)]
    fen = "4k3/8/8/8/8/1p1P4/2P5/4K3 w - - 0 1"                             # cxb3 leaves d3 with no c- or e-pawn
    b, y, a = after(fen, "c2b3")
    assert X.count_up("isolated", b, a, chess.WHITE)
    fx = FakeEffects(fen, "c2b3", [("backward", True, -1, 0.1, 0.1, -1)], facts={"capture": True})
    assert names(fx, frozenset({"F19"})) == [] and names(fx, X.NONE) == [("backward", True, False)]


def test_f20_a_bishops_own_move():
    eff = [("bishop_scope", True, 3, 0.1, 0.1, 3)]
    assert [e["phrase"] for e in FakeEffects(*QUIET, eff).effects(0, frozenset({"F20"}))] == ["puts your bishop on longer diagonals"]
    assert [e["phrase"] for e in FakeEffects(QUIET[0], "d2d3", eff).effects(0, frozenset({"F20"}))] == ["opens lines for your bishop"]
    assert X.bishop_scope_phrase(True, False) == "puts your bishop on shorter diagonals"


def test_f21_the_witness_by_file():
    # ...gxf6 with e4 and f5 in touch: the f-file keeps a pawn in touch (f5), so only the h-pawn is separated
    b, y, a = after("4k3/6pp/5N2/5p2/4p3/8/8/4K3 b - - 0 1", "g7f6")
    p0 = X.baseline(b, y)
    assert X.connected_witness(p0, a, y, chess.BLACK, False) == ["f", "h"]
    assert X.connected_witness(p0, a, y, chess.BLACK, False, by_file=True) == ["h"]
    for case, fen, uci, want in SPLITS:                                     # EVAL-0's nine: unchanged by F21
        b, y, a = after(fen, uci)
        assert X.connected_witness(X.baseline(b, y), a, y, b.turn, False, by_file=True) == want, case


def test_f22_the_king_attack_count():
    assert X.king_attackers_phrase(False, True, 1) == "adds a piece to the attack on their king"
    assert X.king_attackers_phrase(True, False, 2) == "takes 2 pieces of theirs out of the attack on your king"
    assert X.king_attackers_phrase(False, False, 1) == "takes a piece of yours out of the attack on their king"
    fx = FakeEffects(*QUIET, [("king_attackers", False, 1, 0.1, 0.1, 1)])
    assert [e["phrase"] for e in fx.effects(0, frozenset({"F22"}))] == ["adds a piece to the attack on their king"]
    assert [e["phrase"] for e in fx.effects(0, X.NONE)] == ["brings another piece into the attack on their king"]

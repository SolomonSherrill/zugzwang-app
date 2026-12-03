"""EFFECTS-1 B: the fixes on constructed positions and on EVAL-0's hand-checked cases (no engine, no data)."""
import chess
import numpy as np

from tools.effects1 import fixes as X


def after(fen, uci):
    b = chess.Board(fen)
    y = chess.Move.from_uci(uci)
    a = b.copy()
    a.push(y)
    return b, y, a


def test_baseline_takes_the_captured_piece_off():
    b, y, _ = after("rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "e4d5")
    p0 = X.baseline(b, y)
    assert p0.piece_at(chess.D5) is None and p0.piece_at(chess.E4) == chess.Piece(chess.PAWN, chess.WHITE)
    assert p0.turn == chess.WHITE


def test_baseline_en_passant_and_quiet_move():
    b, y, _ = after("rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3", "e5f6")
    assert b.is_en_passant(y)
    p0 = X.baseline(b, y)
    assert p0.piece_at(chess.F5) is None and p0.piece_at(chess.E5) is not None
    b, y, _ = after(chess.STARTING_FEN, "g1f3")
    assert X.baseline(b, y).fen() == b.fen()


def test_shield_only_behind_a_shield():
    # castled with the pawns in place
    assert X.behind_shield(chess.Board("r1bq1rk1/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQ1RK1 w - - 6 6"), chess.WHITE)
    # the start: the king in the centre (EVAL-0's 1.e4 "loosens your king's pawn shield", E154, E177)
    assert not X.behind_shield(chess.Board(chess.STARTING_FEN), chess.WHITE)
    assert not X.behind_shield(chess.Board(chess.STARTING_FEN), chess.BLACK)
    # on g1 with no rook on h1: castled as the board reads it (features.castled)
    assert X.behind_shield(chess.Board("6k1/8/8/8/8/8/6PP/R5K1 w - - 0 1"), chess.WHITE)
    # on g2 (not castled) with g3 and h3 in front: a shield of 2, behind it
    assert X.behind_shield(chess.Board("6k1/8/8/8/8/6PP/6K1/R7 w - - 0 1"), chess.WHITE)
    # on g2 with one pawn of cover: not; on e2 with three: not (the centre)
    assert not X.behind_shield(chess.Board("6k1/8/8/8/8/7P/6K1/R7 w - - 0 1"), chess.WHITE)
    assert not X.behind_shield(chess.Board("6k1/8/8/8/8/3PPP2/4K3/R7 w - - 0 1"), chess.WHITE)


# EVAL-0's nine "splits your pawns apart" items (all nine judged false by its markers), checked by hand:
# the rebuilt witness is silent where the pawns stay in touch, and names the pawn where one is left with no pawn of its side on a
# neighbouring file within one rank.
SPLITS = [
    ("E034", "8/8/B1nkp3/5p2/P7/4P2P/5PP1/6K1 w - - 2 35", "h3h4", ["h"]),       # h4 leaves g2: true, said of the h-pawn
    ("E041", "2nrk2r/3b4/4p1p1/Q2pPp1p/3N4/B2B4/P4PPP/6K1 w k f6 0 21", "g2g3", []),  # g3 held by f2 and h2
    ("E045", "K7/7p/6p1/5kp1/8/7P/5PP1/8 w - - 1 49", "h3h4", ["h"]),
    ("E046", "8/5kpp/p7/6PP/b7/5PK1/r7/8 w - - 0 41", "g5g6", []),            # g6 held by h5
    ("E047", "8/2B2p1p/p1p5/5k2/2p5/2P5/PP2rPPP/R5K1 w - - 1 27", "b2b3", []),  # b3 beside c3, held by a2
    ("E048", "8/8/5k2/PP1Q4/8/6P1/5P1P/6K1 w - - 1 44", "a5a6", []),          # a6 held by b5
    ("E051", "5b1r/3Bk2p/5p1p/p3p3/P3b3/5N2/1PPR1PPP/5RK1 w - - 0 21", "c2c4", ["b", "c"]),
    ("E052", "3kr3/1p1b2p1/p3p3/3p1p2/3P3p/2P1R2P/PP3PP1/4R1K1 w - - 0 25", "g2g4", ["f"]),
    ("E060", "r4rk1/1p2bppp/p2p1n2/2pP2B1/3n4/2N5/PP3PPP/1R2NRK1 w - - 0 17", "b2b4", ["a", "b"]),
]


def test_connected_witness_on_eval0_items():
    for case, fen, uci, want in SPLITS:
        b, y, a = after(fen, uci)
        assert X.connected_witness(X.baseline(b, y), a, y, b.turn, False) == want, case


def test_connected_witness_up_and_the_phrase():
    # a2-a3 with a pawn already on b3: a2 touched b3 before
    b, y, a = after("4k3/8/8/8/8/1P6/P7/4K3 w - - 0 1", "a2a3")
    assert X.connected_witness(b, a, y, chess.WHITE, True) == []          # a2 already touched b3
    b, y, a = after("4k3/8/8/8/8/2P5/P7/4K3 w - - 0 1", "a2a3")
    assert X.connected_witness(b, a, y, chess.WHITE, True) == []          # a3 and c3: not neighbouring files
    b, y, a = after("4k3/8/8/8/2P5/8/P7/4K3 w - - 0 1", "a2a3")
    assert X.connected_witness(b, a, y, chess.WHITE, True) == []          # a3 and c4: two files apart
    b, y, a = after("4k3/8/8/8/1P6/8/P7/4K3 w - - 0 1", "a2a3")
    assert X.connected_witness(b, a, y, chess.WHITE, True) == ["a", "b"]  # a3 now defends b4
    assert X.connected_phrase(True, True, ["a", "b"]) == "links your a- and b-pawns with your other pawns"
    assert X.connected_phrase(False, False, ["h"]) == "separates their h-pawn from their other pawns"


def test_phrases_reworded_only_with_f10():
    assert X.phrase("zone_attacked", True, False) == "leaves fewer squares around your king under fire"
    assert X.phrase("zone_attacked", True, False, X.NONE) == "covers squares around your king"
    assert X.phrase("knight_mob", True, True) == "gives your knights more safe squares"


def test_tapered_contributions_are_the_two_tapers_summed():
    rng = np.random.default_rng(1)
    cols = list(range(78))
    d = {"b": 0.0, "w": rng.normal(size=157), "mu": np.zeros(157), "sd": np.ones(157), "cols": np.array(cols), "phase": 79,
         "stm": 78}
    t = X.Tapered(d)
    Xm = rng.normal(size=(3, 80))
    Xm[:, 79] = [0.0, 0.5, 1.0]
    c = t.contrib(Xm)
    for r, p in enumerate((0.0, 0.5, 1.0)):
        want = Xm[r, :78] * p * d["w"][:78] + Xm[r, :78] * (1 - p) * d["w"][78:156]
        assert np.allclose(c[r], want)


def test_exchange_and_mate_in_the_line_facts():
    # 1.e4 d5 2.exd5 Qxd5: the capture is answered at once on the same square (F11)
    it = {"fen": "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "uci": "e4d5", "stored_after": ["d8d5", "b1c3"]}
    _, f = X._move_boards(it)
    assert f["capture"] and f["exchange"] and not f["mated_in_line"]
    # the same capture answered elsewhere: not an exchange
    _, f = X._move_boards({**it, "stored_after": ["g8f6", "b1c3"]})
    assert f["capture"] and not f["exchange"]
    # 1.f3 e5 2.g4 Qh4#: after 2.g4 the line mates the mover (F12)
    it = {"fen": "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2", "uci": "g2g4", "stored_after": ["d8h4"]}
    _, f = X._move_boards(it)
    assert f["mated_in_line"] and not f["capture"] and not f["exchange"]


def test_capturer_threat_state_is_not_an_effect():
    # 1...Nxe4 with the bishop on g2 able to take back: the knight hangs on e4 only as the exchange's capturer
    b, y, a = after("rnbqkb1r/pppppppp/5n2/8/4N3/6P1/PPPPPPBP/R1BQK1NR b KQkq - 0 3", "f6e4")
    p0 = X.baseline(b, y)
    assert not X.threat_beyond_capturer("hanging", p0, a, y, True)
    # a capture that leaves another of the mover's pieces hanging: Black's Bxg4 lets go of the d5 knight it defended from f3
    b, y, a = after("4k3/8/8/3n4/2B3P1/5b2/8/4K3 b - - 0 1", "f3g4")
    assert b.is_capture(y)
    p0 = X.baseline(b, y)
    assert X.threat_beyond_capturer("hanging", p0, a, y, True)          # the d5 knight, defended from f3 before, hangs to c4


class FakeEffects(X.Effects):
    """One move with chosen candidate effects (no data): fen and move, the effects as (concept, white side?, raw, ds, dl, raw_end)."""

    def __init__(self, fen, uci, effs, card=None, facts=None, stored_after=()):
        import collections
        b = chess.Board(fen)
        self.items = [{"fen": fen, "uci": uci, "stored_after": list(stored_after), "key": "k", "ply": 1, "form": "played"}]
        f = {"capture": False, "promotion": False, "mate": False, "king_move": False, "in_check": False, "legal": 20,
             "shield": [True, True], "exchange": False, "mated_in_line": False}
        f.update(facts or {})
        self.facts = [f]
        self.sign = np.array([1.0 if b.turn == chess.WHITE else -1.0])
        cols = [X.K.NAMES.index(c) * 2 + (0 if white else 1) for c, white, *_ in effs]
        arr = {"i": np.zeros(len(effs), np.int32), "j": np.array(cols, np.int16),
               "raw": np.array([e[2] for e in effs], np.float32), "ds": np.array([e[3] for e in effs], np.float32),
               "dl": np.array([e[4] for e in effs], np.float32), "raw_end": np.array([e[5] for e in effs], np.float32)}
        self.d = {"P": arr, "P0": arr, "card": [card], "keys": [("k", 1, "played")]}
        self._by = {t: collections.defaultdict(list, {0: list(range(len(effs)))}) for t in ("P", "P0")}
        self.index = {("k", 1, "played"): 0}
        self._boards = {}


QUIET = ("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f1c4")   # White to move: White's columns are "own"


def names(fx, fixes):
    return [(e["concept"], e["own"], e["up"]) for e in fx.effects(0, fixes)]


def test_f1_a_cost_must_last_in_full():
    # a cost (ds < 0) whose raw value is back at the line's end: kept without F1, silent with it; a gain is not held to it
    fx = FakeEffects(*QUIET, [("bishop_scope", True, -2, -0.2, -0.1, 0), ("knight_mob", True, 2, 0.2, 0.1, 0)])
    assert ("bishop_scope", True, False) in names(fx, X.NONE)
    assert ("bishop_scope", True, False) not in names(fx, frozenset({"F1"}))
    assert ("knight_mob", True, True) in names(fx, frozenset({"F1"}))
    # the cost still there at the end, by at least tau: kept
    fx = FakeEffects(*QUIET, [("bishop_scope", True, -2, -0.2, -0.1, -2)])
    assert names(fx, frozenset({"F1"})) == [("bishop_scope", True, False)]


def test_f5_sign_and_f7_families():
    # zone_attacked of their king going up is good for the mover by convention; a negative ds disagrees (F5)
    fx = FakeEffects(*QUIET, [("zone_attacked", False, 1, -0.1, -0.1, 1), ("pawns", False, -1, 1.0, 1.0, -1),
                              ("holes", False, 1, 0.1, 0.1, 1)])
    assert ("zone_attacked", False, True) in names(fx, X.NONE)
    assert ("zone_attacked", False, True) not in names(fx, frozenset({"F5"}))
    assert {c for c, *_ in names(fx, frozenset({"F7"}))} == {"zone_attacked"}     # material and outposts never named


def test_f6_mate_f2_promotion_f8_card_f9_king_move():
    eff = [("loose", False, 1, 0.1, 0.1, 1), ("king_open_files", True, 1, -0.1, -0.1, 1)]
    assert names(FakeEffects(*QUIET, eff, facts={"mate": True}), frozenset({"F6"})) == []
    assert names(FakeEffects(*QUIET, eff, facts={"promotion": True}), frozenset({"F2"})) == []
    fx = FakeEffects(*QUIET, eff, card="This wins the knight on c6.")
    assert ("loose", False, True) in names(fx, X.NONE) and ("loose", False, True) not in names(fx, frozenset({"F8"}))
    fx = FakeEffects(*QUIET, eff, facts={"king_move": True})
    assert ("king_open_files", True, True) not in names(fx, frozenset({"F9"}))
    assert ("loose", False, True) in names(fx, frozenset({"F9"}))

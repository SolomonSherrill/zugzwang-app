"""BRIL-5 (owner, 2026-12-26; BRILLIANT.md "BRIL-5"): D `CONFIRMED_BETTER`, a move the depth-22 search confirms better than the engine's best is
never below best; M `BRILLIANT_MATE_THREAT`, a piece left hanging to threaten mate; X `BRILLIANT_EXCHANGE_ATTACK`, the exchange with a follow-up
on the king. All three on since BRIL-6 (version 16). Positions as FEN + move. The real cases (Reti, Rd1, Rxf2, Rxh5, Rxh2) carry their stored depth-14 lines, cut
short; every other row, line and depth-22 answer is made up for its test. No engine here."""
import chess
import pytest

from zugzwang import config as C
from zugzwang.core import classification as K
from zugzwang.core import labelling as L
from zugzwang.core.database import MoveAnalysis


def row(ply, fen, uci, lines, after=(None, None), book=False):
    lines = [{"cp": cp, "mate": mate, "uci": pv.split(), "san": []} for cp, mate, pv in lines]
    top, sec = lines[0], lines[1] if len(lines) > 1 else None
    return MoveAnalysis(ply=ply, fen_before=fen, played_uci=uci, best_uci=top["uci"][0], pv_uci=" ".join(top["uci"]),
                        score_before_cp=top["cp"], score_before_mate=top["mate"], score_after_cp=after[0], score_after_mate=after[1],
                        second_best_uci=sec["uci"][0] if sec else None, second_best_cp=sec["cp"] if sec else None,
                        second_best_mate=sec["mate"] if sec else None, classification="", is_book=book, lines=lines)


class Deep:
    """The depth-22 answers a test gives, as the mover's score after each move (or line of moves) from *fen*."""

    def __init__(self, fen, answers):
        self.by_fen, self.asked = {}, []
        for ucis, (cp, mate) in answers.items():
            b = chess.Board(fen)
            for u in ucis.split():
                b.push(chess.Move.from_uci(u))
            self.by_fen[b.fen()] = (cp, mate) if b.turn == chess.Board(fen).turn else L._neg(cp, mate)

    def __call__(self, fen):
        self.asked.append(fen)
        return self.by_fen.get(fen)


# ── D: Reti's 9. Qd8+ (Vienna 1910): depth 14 said +0.89 for 9. Re1; the move is mate in 3 ──
RETI = "rnb1kb1r/pp3ppp/2p5/4q3/4n3/3Q4/PPPB1PPP/2KR1BNR w kq - 0 9"
RETI_LINES = [(89, None, "d1e1 c8f5 g2g4 f5e6 e1e4 e5d6"), (-95, None, "g1f3 e5d5 d3e2 d5a2 e2e4 c8e6"),
              (-266, None, "d3e2 e5e7 d1e1 e4d2 e2d2 c8e6")]


def reti():
    b = chess.Board(RETI)
    b.push(chess.Move.from_uci("d3d8"))
    return [row(0, RETI, "d3d8", RETI_LINES), row(1, b.fen(), "e8d8", [(None, -2, "e8d8 d2g5 d8c7 g5d8")])]


# a quiet move, 1. Nf3 from the start position, with scores a test chooses
def quiet(before, after):
    b = chess.Board()
    b.push(chess.Move.from_uci("g1f3"))
    return [row(0, chess.STARTING_FEN, "g1f3", [(before, None, "e2e4 e7e5"), (before - 5, None, "d2d4 d7d5")]),
            row(1, b.fen(), "d7d5", [(-after, None, "d7d5 d2d4")])]


def label(plies, deep):
    return L.label_game(plies, [], deep=deep)[0]


@pytest.fixture
def on(monkeypatch):
    def set_(*names):
        for n in names:
            monkeypatch.setattr(K if n == "CONFIRMED_BETTER" else C, n, True)
    return set_


@pytest.fixture(autouse=True)
def off(monkeypatch):
    """Each test turns on the rule it is about (BRIL-6 turned all three on: tests/test_bril6.py)."""
    for mod, name in ((K, "CONFIRMED_BETTER"), (C, "BRILLIANT_MATE_THREAT"), (C, "BRILLIANT_EXCHANGE_ATTACK")):
        monkeypatch.setattr(mod, name, False)


def test_reti_is_excellent_with_the_switch_off_and_nothing_is_asked():
    deep = Deep(RETI, {"d3d8": (None, 2), "d1e1": (113, None)})
    assert label(reti(), deep).classification == "excellent"
    assert deep.asked == []


def test_reti_confirmed_is_brilliant_and_its_stored_scores_stay(on):
    on("CONFIRMED_BETTER")
    ma = label(reti(), Deep(RETI, {"d3d8": (None, 2), "d1e1": (113, None)}))
    assert ma.classification == "brilliant"
    assert (ma.score_before_cp, ma.score_before_mate, ma.best_uci) == (89, None, "d1e1")
    assert (ma.score_after_cp, ma.score_after_mate) == (None, 2)


def test_a_candidate_nobody_searched_keeps_its_label(on):
    on("CONFIRMED_BETTER")
    assert label(reti(), None).classification == "excellent"
    assert label(reti(), Deep(RETI, {})).classification == "excellent"
    assert label(reti(), Deep(RETI, {"d3d8": (None, 2)})).classification == "excellent"


def test_a_confirmed_quiet_move_is_best_or_great_never_below(on):
    on("CONFIRMED_BETTER")
    fen = chess.STARTING_FEN
    assert label(quiet(20, 60), Deep(fen, {"g1f3": (60, None), "e2e4": (20, None)})).classification == "best"
    # 0.15 above every other move: great, as for any engine's move
    assert label(quiet(20, 300), Deep(fen, {"g1f3": (300, None), "e2e4": (20, None)})).classification == "great"


def test_search_noise_changes_nothing(on):
    on("CONFIRMED_BETTER")
    fen = chess.STARTING_FEN
    # depth 22 puts the engine's move level with it, or ahead
    assert label(quiet(20, 60), Deep(fen, {"g1f3": (60, None), "e2e4": (55, None)})).classification == "excellent"
    assert label(quiet(20, 60), Deep(fen, {"g1f3": (15, None), "e2e4": (40, None)})).classification == "excellent"


def test_a_gain_under_002_is_not_a_candidate(on):
    on("CONFIRMED_BETTER")
    deep = Deep(chess.STARTING_FEN, {"g1f3": (300, None), "e2e4": (0, None)})
    assert label(quiet(20, 30), deep).classification == "excellent"
    assert deep.asked == []


def test_confirmed_reads_the_clamp_and_a_mate():
    assert L.confirmed_better((None, 3), (950, None))            # a mate the other move does not have
    assert not L.confirmed_better((None, 3), (None, 9))          # both mate: the distance is not a better move
    assert not L.confirmed_better((1400, None), (1000, None))    # both at the clamp
    assert L.confirmed_better((60, None), (20, None)) and not L.confirmed_better((30, None), (20, None))


# ── M: 25...Rd1 leaves the bishop on b7 to Rxb7 and threatens ...Rg1# ──
RD1 = "3r2k1/pbR2pp1/5q1p/5N2/4p1Q1/2P1PnPB/P4PKP/8 b - - 0 25"
RD1_LINES = [(522, None, "d8d1 f5h6 f6h6 c7c8 g8h7 g4f5"), (198, None, "f3e1 g2h1 e1f3 f5e7"), (115, None, "h6h5 g4g7 f6g7 f5g7")]


def path(ma, after, deep=None, verify=None, rating=1200):
    return L.brilliant_path(ma, after, rating=rating, deep=deep, verify=verify)


def test_rd1_fires_m_only_with_the_switch_on(on):
    ma, deep = row(49, RD1, "d8d1", RD1_LINES), Deep(RD1, {"d8d1": (777, None)})
    assert path(ma, (527, None), deep) is None
    on("BRILLIANT_MATE_THREAT")
    assert path(ma, (527, None), deep) == "threat"
    assert path(ma, (527, None), None) is None                               # no searches given: nothing fires
    assert path(ma, (527, None), Deep(RD1, {"d8d1": (100, None)})) is None   # the move does not hold at depth 22


def test_rd1_the_conditions_on_the_board():
    b, m = chess.Board(RD1), chess.Move.from_uci("d8d1")
    assert L.net_on_landing(b, m) >= 0                                       # B3: the rook itself is not offered
    assert L.threatens_mate(b, m)
    assert [x.uci() for x in L.left_hanging(b, m)] == ["c7b7"]


def test_a_piece_left_hanging_while_only_the_queen_is_attacked_is_not_m(on):
    # 12...Nxe4 hits the queen on d2 and leaves the bishop on g7 to Bxg7: BR-E's shape, his "immediately attacks queen"
    on("BRILLIANT_MATE_THREAT")
    fen = "r2qk2r/3np1bp/b1pp1npB/p7/1p1PP3/5N2/PPPQNPP1/2KR1B1R b kq - 3 12"
    b, m = chess.Board(fen), chess.Move.from_uci("f6e4")
    assert b.piece_at(chess.D2).piece_type == chess.QUEEN and L.left_hanging(b, m)
    assert not L.threatens_mate(b, m)
    b.push(m)
    assert chess.D2 in b.attacks(chess.E4)
    ma = row(23, fen, "f6e4", [(-25, None, "f6e4 h6g7"), (-300, None, "g7h6 d2h6")])
    assert path(ma, (-25, None), lambda _fen: (500, None), lambda _m: (500, None), rating=None) is None


def test_m_reads_an_en_passant_capture_of_the_attacker():
    # 1. exd6 e.p. takes the d5 pawn, the attacker of the bishop on c4, and the rook on c5 attacks it too: not left hanging by the move
    b, m = chess.Board("6k1/5ppp/8/2rpP3/2B5/8/5PPP/4R1K1 w - d6 0 1"), chess.Move.from_uci("e5d6")
    assert b.is_en_passant(m) and L.threatens_mate(b, m)
    assert L.left_hanging(b, m) == []


def test_m_a_capture_that_mates_the_mover_does_not_fail():
    fen = "4r1k1/5ppp/8/8/8/8/5PPP/R3R1K1 w - - 0 1"
    ma = row(0, fen, "a1a2", [(0, None, "a1a2 e8e1")])
    assert not L.taking_fails(ma, chess.Move.from_uci("e8e1"), lambda _fen: (None, 0))


# ── X: the exchange ──
RXF2 = "rn2kb1r/1p3ppp/pq1p4/4PR2/2B5/2N5/PPP2nPP/R1BQ3K w kq - 3 13"
RXF2_LINES = [(337, None, "f5f2 b6f2 c3e4 f2f5 e4g5 f8e7 c4f7 e8f8"), (-388, None, "h1g1 f2d1 g1f1 d1c3")]


def test_an_exchange_that_goes_after_the_king_fires_x_only_with_the_switch_on(on):
    ma = row(24, RXF2, "f5f2", RXF2_LINES)
    b, m = chess.Board(RXF2), chess.Move.from_uci("f5f2")
    assert L.failure_shape(b, m) == "exchange"
    assert path(ma, (340, None), verify=lambda _m: (340, None)) is None
    on("BRILLIANT_EXCHANGE_ATTACK")
    assert path(ma, (340, None), verify=lambda _m: (340, None)) == "eval"
    assert path(ma, (340, None), verify=lambda _m: None) is None             # BR-F's depth-22 check stays
    assert path(ma, (340, None), verify=lambda _m: (100, None)) is None


def test_an_exchange_whose_follow_up_leaves_the_king_alone_is_not_x(on):
    on("BRILLIANT_EXCHANGE_ATTACK")
    fen = "r2qr1k1/1bpnppbp/1p1p1np1/3P4/N1P1P3/1P1QBN2/P4PPP/1K1R1B1R b - - 0 12"
    quiet_line = "a8a4 b3a4 h7h6 a4a5 h6h5"
    ma = row(23, fen, "a8a4", [(181, None, quiet_line), (150, None, "d7c5 e3c5")])
    assert L.down_along_line(fen, quiet_line.split()) and not L.goes_after_king(fen, quiet_line.split())
    assert path(ma, (181, None), verify=lambda _m: (181, None)) is None


def test_x_a_the_moves_own_line_mates():
    ma = row(24, RXF2, "f5f2", [(None, 6, "f5f2 b6f2 a2a3 h7h6 a3a4"), (337, None, "h1g1 f2d1")])
    assert L.exchange_attack(ma, ma.pv_uci.split()) == "mate"


def test_goes_after_king_reads_a_line_opened_by_a_pawn():
    # 2. e5 attacks d6 and f6, outside the zone of the king on h8; it opens the bishop's line d3-g6-h7
    fen = "7k/6pp/8/8/4P3/3B4/8/R3K3 w - - 0 1"
    assert L.goes_after_king(fen, "a1a2 h7h6 e4e5".split())
    assert not L.goes_after_king(fen.replace("3B4", "8"), "a1a2 h7h6 e4e5".split())


def test_goes_after_king_asks_every_move_of_the_first_five_plies():
    # 19. Rxh5 gxh5 20. e5 goes after the king; 21. cxd3 after ...Qxd3 is only a recapture
    line = "h1h5 g6h5 e4e5 d8d3 c2d3".split()
    assert L.goes_after_king(RXH5, line, 3) and not L.goes_after_king(RXH5, line)


# 19. Rxh5: Black gives the queen back to stop the mate (19...gxh5 20.e5 Qxd3 21.cxd3), so White is not a piece down five plies in
RXH5 = "r1bq1rk1/p4p1p/2p3pQ/6Pn/4P3/2pB1N2/P1P2PP1/1R2K2R w K - 1 19"
RXH5_LINES = [(465, None, "h1h5 g6h5 e4e5 d8d3 c2d3 c8f5 b1c1 f8b8"), (327, None, "h1h4 c8g4 h4g4 d8a5"), (247, None, "b1b4 c8g4 f3e5 d8c8")]


def test_rxh5_passes_read_three_plies_in(on):
    # BRIL-6 R2: his second read. Five plies in nothing is missing (BRIL-5's reading, which stopped it); three plies in the rook is
    on("BRILLIANT_EXCHANGE_ATTACK")
    ma = row(36, RXH5, "h1h5", RXH5_LINES)
    line = L.nearly_best_line(ma)
    assert L.failure_shape(chess.Board(RXH5), chess.Move.from_uci("h1h5")) == "exchange"
    assert not L.down_along_line(RXH5, line) and L.down_along_line(RXH5, line, 3)
    assert path(ma, (452, None), verify=lambda _m: (489, None)) == "eval"
    assert path(ma, (452, None), verify=lambda _m: (300, None)) is None      # the depth-22 check stays


def test_rxh2_is_stopped_by_its_cost():
    # 24...Rxh2+: 0.035 behind 24...Qxc2+ in the stored lines, and 0.026 by the after-score
    fen = "2kr3r/5B2/2ppb3/p1q5/5Q2/5PP1/P1P3KP/R3R3 b - - 0 24"
    ma = row(47, fen, "h8h2", [(651, None, "c5c2 e1e2 c2e2 g2g1"), (546, None, "h8h2 g2h2 c5f2 h2h1"), (227, None, "e6f7 a1d1 f7c4")])
    assert L.nearly_best_line(ma) is None

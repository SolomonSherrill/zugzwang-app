"""EFFECTS-2 B: the new effects, the wording and the fixes, on his EFFECTS-1 read's items (F1-F20), EFFECTS-1 D's 15 false items
(J...) and constructed positions (no engine, no data: each case is its board, move and stored line)."""
import chess

from tools.effects2 import board as G
from tools.effects2 import effects as EF
from tools.eval0 import concepts as K

# id: (FEN before the move, the move, the stored engine line after it, the ply's phase)
CASES = {
    "F1": ("rnbq1rk1/pp3pbp/2p2np1/3pN3/3P4/2NBP3/PPP3PP/R2QK2R b KQ - 3 10", "b8d7", ["e5f7","f8f7","e1g1","d7f8","g1h1","c8e6","d1e1","e6d7"], "opening"),
    "F10": ("rnb1k1nr/1ppp1ppp/pb2q3/4N3/1P1P4/2PBB3/P2N1PPP/R2Q1RK1 w kq - 0 11", "d2f3", ["f7f6","d4d5","e6e7","e3b6","f6e5","f3e5","c7b6","d1h5","e8f8","a1e1","d7d6","e5c4","e7f6","c4b6"], "opening"),
    "F11": ("r5k1/p1p2q1p/2p3p1/8/3pp3/P2P4/2P2PPP/R1B2RK1 w - - 0 19", "d3e4", ["f7c4","c1g5","a8e8","h2h4","c6c5"], "endgame"),
    "F12": ("r1b1k2r/p1pp1p1p/1p3n2/2b3B1/4P3/2N5/PPP2PPP/R3KB1R b KQkq - 1 9", "f6h5", ["c3b5","f7f6","g5h6","e8f7","b5c7","a8b8","f2f3","c8b7","e1c1","f7g6","h6d2","b8c8","c7d5","b7d5","e4d5"], "middlegame"),
    "F13": ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2e4", ["e7e6","d2d4","d7d5","b1c3","g8f6","c1g5","d5e4","c3e4","f8e7","g5f6","e7f6","g1f3","b8c6"], "opening"),
    "F14": ("r1bqkb1r/ppp3pp/5p2/n2np3/2B1N3/3P1Q2/PPP2PPP/RNB1K2R b KQkq - 1 8", "c8e6", ["c4d5","d8d5","f3h5","e6f7","h5h3","d5d7","h3d7","e8d7","f2f4","e5f4","c1f4","a5c6","e1g1"], "opening"),
    "F15": ("rnbqkbQ1/pppp1p1p/8/6p1/4P3/2N5/PPPP1PPP/R1B1KBNR b KQq - 2 6", "e8e7", ["f1c4","d7d5","c4d5","c8e6","d5e6","e7e6","g8h7","b8c6"], "opening"),
    "F16": ("r1bq1rk1/pp3pb1/2np2pp/6N1/4Pp1Q/3B4/PPP3PP/RN3RK1 w - - 0 14", "g5f3", ["g7d4","g1h1","d8h4","f3h4","d4b2","b1d2","b2a1","f1a1","f8d8","a1b1","c8e6","b1b7","e6a2","d3a6"], "opening"),
    "F17": ("rnbq1bnr/pp4pp/4kp2/3ppN1Q/2BpP3/8/PPP2PPP/RNB1K2R w KQ - 0 8", "e4d5", ["e6d7","h5f7","g8e7","f7e6","d7e8","c4b5","b8c6","f5d6","d8d6","e6d6","a7a6","b5a4","b7b5","d5c6","b5a4","h1g1"], "opening"),
    "F18": ("r1b1k2r/ppp2ppp/5n2/3Q4/4P3/5P2/P1PBK1PP/q4B1R w kq - 2 12", "d5b5", ["f6d7","b5b3","a1f6","d2c3","f6h6","b3b2","e8g8","h2h4","h6g6","e2e1","f8e8","f1d3","h7h6"], "middlegame"),
    "F19": ("r2q3k/1pp3pp/1nn3b1/6N1/p2p3P/5Q2/PPP2PP1/4RRK1 b - - 9 19", "d8f6", ["f3h3","b6d5","f2f4","d5e3","f4f5","e3f1","f5g6","f1e3","g5f7","h8g8","g6h7","g8h7"], "middlegame"),
    "F2": ("rn2kb1r/p3pppp/2p5/2nq4/1p6/5P2/PPbPN1PP/R1B1K2R w KQkq - 0 12", "d2d4", ["c5e6","c1e3","b8a6","e1f2","f7f6","a2a3"], "opening"),
    "F20": ("r1b2rk1/ppb2ppp/2p5/7q/2PQ4/1PN2N2/P4PKP/R1B1R3 b - - 0 17", "c8h3", ["g2g1","h5f3","d4e4","a8e8","a2a4","f3g2","e4g2","e8e1","g2f1","e1f1"], "middlegame"),
    "F3": ("rnb2k2/3pn1pp/p2p4/1p6/2BP4/2P5/PP2KPPP/RNB1R3 w - - 0 14", "c4d3", ["c8b7","e2f1","e7d5","h2h4","b8c6","c1g5","h7h6"], "middlegame"),
    "F4": ("r2q1rk1/ppp2pp1/2npbn1p/2b1p3/2B1P3/1PNP1N2/PBPQ1PPP/R3K2R w KQ - 2 9", "e1c1", ["e6g4","c3e2","c5f2","h1f1","f2c5","h2h3","g4e6","g2g4","e6c4","b3c4","f6h7","c1b1","f7f6"], "middlegame"),
    "F5": ("r2qkbnr/ppp2ppp/2np4/1B2p3/3PP1b1/5N2/PPP2PPP/RNBQK2R w KQkq - 1 5", "d4d5", ["a7a6","b5e2","c6b8","a2a4","g4f3","e2f3","g7g6","a4a5","h7h5","b1c3","f8h6","c1h6","g8h6","d1d2","b8d7"], "opening"),
    "F6": ("r1b1kbnr/pppp1ppp/2n5/4P3/1q6/5N2/PPPBPPPP/RN1QKB1R b KQkq - 6 5", "b4b2", ["b1c3","f8b4","a1b1","b2a3","c3d5","b4d2","d1d2","a3a2","b1d1","a8b8","d5c7","e8d8","c7b5","a2a5","e2e3"], "opening"),
    "F7": ("4k2r/ppR4p/5n2/4p3/2P4P/1b2bP2/3r4/2K5 b - - 0 24", "d2h2", ["c1b1","b3a2","b1a1","e3d4"], "endgame"),
    "F8": ("7r/pp2bk1p/4R3/8/8/2P5/P4PPP/4R1K1 b - - 2 22", "e7a3", ["e6e3","h8c8","e1d1","f7g6","g2g4","c8c4","d1d4","c4c8","e3d3","g6g5"], "endgame"),
    "F9": ("6k1/p4ppp/1p6/4PP2/7P/r3BK2/8/8 b - - 0 33", "a3a4", ["h4h5","h7h6","e5e6","f7e6","f5e6","a4c4","e3f4","a7a5","e6e7","g8f7","f4e5","c4c6","e7e8n"], "endgame"),
    "J011": ("8/p6R/k7/1p5P/5p2/P7/5rPK/8 b - - 0 36", "f4f3", ["h7g7","f3g2","h5h6","f2f5","h2g2","f5h5","h6h7","a6b6","g2g3","a7a5","g3g4","h5h2","g4g5","h2g2","g5f6","g2h2","f6g6","b5b4","a3b4","a5b4"], None),
    "J012": ("r3k2r/ppqnnpbp/6p1/3pp3/3P1B2/2N2NP1/PPP2P1P/R2Q1RK1 w kq - 0 12", "d4e5", ["c7c5","f4g5","e8g8","g5e7","c5e7","c3d5","e7c5"], None),
    "J043": ("r2qkbnr/1b1n1p1p/p5p1/2ppP3/NpP2P2/1P6/P3B1PP/RNBQK2R b KQkq - 0 12", "d5c4", ["e2f3","b7f3","d1f3","c4c3","b1c3","b4c3","a4c3","g8e7","c3e4"], None),
    "J068": ("2k2b2/ppB4p/2n2p2/P5p1/1PP5/2Pr1P2/7P/2K4R w - - 2 24", "c1c2", ["d3f3","c7g3","h7h5","a5a6","h5h4","h1e1","b7a6"], None),
    "J112": ("6k1/7p/6p1/6P1/3p3P/5K2/pr1r2P1/R7 b - - 9 42", "b2b1", ["a1a2","d2a2","f3e4","b1e1","e4d4","a2a8","h4h5","a8d8","d4c3","g6h5","c3c2"], None),
    "J164": ("8/1p6/8/1kp4p/5BP1/3P3P/PPP5/4R1K1 b - - 0 27", "h5h4", ["e1e7","c5c4","g1f2","c4c3","e7e5","b5a4","e5e4","a4b5","b2c3","b5c6"], None),
    "J292": ("6k1/5p2/1Q4p1/2p5/p3q3/2n3KP/3r2P1/8 b - - 4 46", "c3e2", ["g3h2","e4f4","g2g3","f4g3","h2h1","g3h3"], None),
    "J304": ("2kr4/7R/2p2n2/8/8/8/PPP2PPP/3r1RK1 b - - 0 23", "f6h7", ["g2g3","d1d7","g3g4","h7f6","g4g5","f6h5"], None),
    "J318": ("r2q1r2/p2n1pkp/1p3np1/2pbp3/4P3/3B1N2/PPPQ1PPP/R3R1K1 w - - 0 14", "e4d5", ["f8e8","d3b5","e5e4","f3g5","h7h6","g5h3","d8c7","c2c4","c7d6","d2f4","d6e5","b2b3","a8d8","f4e5","e8e5"], None),
    "J334": ("3r2k1/pb5p/6p1/4p3/2PPB3/2B3P1/Pr5P/1N2K3 w - - 4 27", "d4d5", ["b2h2","b1d2","b7c8","c4c5","c8g4","e1f1","d8f8","f1g1","h2e2","c3b4","e2e1","g1g2","e1e3"], None),
    "J359": ("2krr3/pppq1p1p/5p2/3p4/3Q4/2N5/PPP2PPP/3R1K1R w - - 2 15", "d4a7", ["c7c6","a7d4","e8e6","h2h3","d7e8","g2g3","c6c5","d4c5","c8b8","d1d5","d8d5","c5d5"], None),
    "J377": ("r1b1k2r/ppppb2p/6p1/4p3/3n1P2/3Q4/q2B2PP/1R2K1NR b Kkq - 0 17", "e5f4", ["b1c1","a2e6","e1f2","d4f5","g1f3","e6b6","f2f1"], None),
    "J380": ("r6r/pp1kp2p/4ppp1/4P3/6P1/P1N4P/1P6/4B1K1 b - - 0 21", "f6e5", ["g1f2","g6g5","c3e4","h7h5","e1c3","h5g4"], None),
    "J393": ("r5k1/1R3ppp/p1p2n2/8/5P2/3K1P2/PPr4P/RN6 b - - 1 18", "c2c1", ["d3d2","c1h1","a2a4","f6d5","a4a5","h7h5","d2c2","h1h2","b1d2","a8d8","a1a4","d5e3","c2b3","d8d2","a4a2","d2d8","b3a4","h2d2"], None),
    "J411": ("r1bk2nr/ppp3pp/8/4n3/2p2P2/6P1/PP1NP2P/R3KB1R w KQ - 0 11", "f4e5", ["c4c3","b2c3","c7c6","d2e4","d8c7","f1g2","g8h6","e4d6","c8e6","e1g1","h6g4","d6f5","h8g8","f5d4","e6c4","e5e6","a8f8","g2e4","c6c5","e4h7"], None),
}


def boards(k):
    fen, uci, line, phase = CASES[k]
    b = chess.Board(fen)
    y = chess.Move.from_uci(uci)
    a = b.copy()
    a.push(y)
    return b, y, a, line, phase


def new(k, prev=None):
    b, y, a, line, phase = boards(k)
    return {t: ph for t, ph, _ in G.new_effects(b, y, phase, prev)}


def fen_new(fen, uci, phase=None, prev=None):
    b = chess.Board(fen)
    return {t: ph for t, ph, _ in G.new_effects(b, chess.Move.from_uci(uci), phase, prev)}


# ---------------------------------------------------------------- his read's notes (EFFECTS-1 E)

def test_threats_his_f5_f6():
    assert new("F5")["N1"] == "threatens their knight"          # 5.d5: "threatens the knight"
    f6 = new("F6")                                              # 5...Qxb2: "threatens rook"
    assert f6["N1"] == "threatens their rook" and f6["N4"] == "wins a pawn"


def test_development_his_f10_f14_f1():
    assert new("F10")["N2"] == "develops your knight"           # 11.Ndf3 from d2: "this also develops a knight"
    assert new("F14")["N2"] == "develops your bishop"           # 8...Be6: "develops bishop would likely be better"
    assert new("F1")["N2"] == "develops your knight"


def test_king_attack_his_f17_f20():
    assert new("F17")["N3"] == "checks their king"              # 8.exd5+: "attacks king more"
    assert new("F20")["N3"] == "checks their king"              # 17...Bh3+: "this attacks a king much more"


def test_capture_his_f11():
    assert new("F11")["N4"] == "wins a pawn"                    # 19.dxe4: "wins a pawn"


def test_defends_his_f16_and_not_f15():
    assert new("F16")["N5"] == "protects your queen"            # 14.Nf3: "protects queen too"
    assert "N5" not in new("F15")                               # 6...Ke7: the king guarded f8 from e8 already


def test_trade_offer_his_f19():
    assert new("F19")["N6"] == "offers a queen trade"           # 19...Qf6: "also offers a queen trade"


def test_space_in_the_centre_his_f13():
    b, y, a, line, phase = boards("F13")                       # 1.e4: "takes center space could be better"
    assert G.space_phrase(b, a, False, False, "takes space from them") == "takes space in the centre"


# ---------------------------------------------------------------- constructed positions

def test_see():
    assert G.see(chess.Board("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1"), chess.D5, chess.WHITE) == 3
    assert G.see(chess.Board("4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1"), chess.D5, chess.WHITE) == -2
    assert G.see(chess.Board("4k3/8/4p3/3n4/2P5/8/8/4K3 w - - 0 1"), chess.D5, chess.WHITE) == 2


def test_see_counts_a_promoting_capture():
    # B's checker, round 3: exd8=Q Rxd8 wins White a queen for a pawn
    assert G.see(chess.Board("3q3r/4P3/8/8/8/8/8/K5k1 w - - 0 1"), chess.D8, chess.WHITE) == 8


def test_threat_trade_guard():
    assert "N1" not in fen_new("4k3/8/4p3/3n4/8/8/8/R3K3 w Q - 0 1", "a1d1")   # the rook on a knight a pawn guards: even for them
    assert fen_new("4k3/8/8/3n4/8/8/8/R3K3 w Q - 0 1", "a1d1")["N1"] == "threatens their knight"


def test_capture_kinds():
    assert fen_new("4k3/8/4p3/3n4/5N2/8/8/4K3 w - - 0 1", "f4d5")["N4"] == "trades knights"
    assert fen_new("4k3/8/4p3/3n4/5N2/8/8/4K3 w - - 0 1", "f4d5", prev="d5")["N4"] == "takes back the knight"
    assert fen_new("4k3/8/2p5/3p4/8/8/8/3QK3 w - - 0 1", "d1d5")["N4"] == "takes their pawn (they can take back)"
    assert fen_new("4k3/8/8/3p4/8/8/8/3QK3 w - - 0 1", "d1d5")["N4"] == "wins a pawn"
    assert "N4" not in fen_new("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1", "b7b8q")     # a promotion: the card's


def test_pins_and_checks_in_the_exchange_count():
    # B's checker, round 1: the e4 pawn is pinned by the e6 queen, so 17...Rxf5 cannot be taken back
    assert fen_new("rn2kr2/ppp1p2p/3pq2B/5R2/1P2P3/3P1P2/P1P5/RN1QK3 b Qq - 0 17", "f8f5")["N4"] == "wins a rook"
    # 19...Nxc2+ is a double check: only the king may move, and c2 is not next to it
    assert fen_new("4k2r/1pp1qppp/2bb4/1p6/PP6/2P1nP2/2P2QPP/R3K1NR b k - 4 19", "e3c2")["N4"] == "wins a pawn"
    # 10.c3 with c3 pinned by the a5 queen: no threat to the d4 knight
    assert "N1" not in fen_new("r1b1kbnr/1p1p1ppp/p1p5/q7/B2nPBQ1/3P4/PPP3PP/RN2K2R w KQkq - 2 10", "c2c3")


def test_rook_trade_offer():
    assert fen_new("3rk3/8/8/8/8/8/8/R3K3 w Q - 0 1", "a1d1")["N6"] == "offers a rook trade"


def test_queen_joins_the_attack():
    assert fen_new("6k1/5ppp/8/8/8/8/8/3QK3 w - - 0 1", "d1d5")["N3"] == "adds your queen to the attack on their king"


def test_development_only_in_the_opening():
    assert "N2" not in fen_new(chess.STARTING_FEN, "g1f3", phase="middlegame")
    assert fen_new(chess.STARTING_FEN, "g1f3", phase="opening")["N2"] == "develops your knight"


# ---------------------------------------------------------------- D's false classes

def test_g1_passed_pawns():
    for k in ("J318", "J411", "J380"):                         # a capture that makes a pawn passed: never "pushes"
        b, y, a, *_ = boards(k)
        assert G.passed_phrase(b, y, a, True, True) == "makes a passed pawn", k
    b, y, a, *_ = boards("J334")                               # 27.d5: d4 becomes passed, and their e5 too
    assert G.passed_phrase(b, y, a, True, True) == "makes a passed pawn"
    assert G.passed_phrase(b, y, a, False, True) == "gives them a passed pawn"
    b, y, a, *_ = boards("J164")                               # 27...h4 lets g4 become passed
    assert G.passed_phrase(b, y, a, False, True) == "gives them a passed pawn"
    for k in ("J043", "J377"):                                 # "further from queening": silent
        b, y, a, *_ = boards(k)
        assert G.passed_phrase(b, y, a, True, False) is None, k


def test_g2_the_board_as_it_is():
    b, y, a, *_ = boards("J012")                               # 12.dxe5: the e5 pawn already blocked Bf4-c7
    p0 = b.copy()
    p0.remove_piece_at(y.to_square)
    assert not G.same_way_from_board(lambda bb, s: K.FUNCS["attacked_by_lesser"](bb, s)[0], b, p0, a, not b.turn)


def test_g3_winning_lines():
    for k in ("J292", "J304", "J359", "J393", "J112"):         # mate, or material won on the line: no cost said
        b, y, a, line, _ = boards(k)
        assert G.winning_line(b, a, line), k


def test_g5_frees_an_attacked_pawn():
    b, y, a, *_ = boards("J011")                               # 36...f3: g2 stops being backward because f3 attacks it
    assert G.frees_attacked(b, y, a, not b.turn)


def _it(k):
    fen, uci, line, phase = CASES[k]
    return {"fen": fen, "uci": uci, "stored_after": line, "phase": phase}


FACTS = {"mate": False, "capture": False, "king_move": False}


def _old(concept, family, own, up, ds, phrase):
    return {"concept": concept, "family": family, "own": own, "up": up, "ds": ds, "dl": ds, "phrase": phrase}


def test_g4_a_kings_own_move_through_move_effects():
    e = _old("king_attackers", "K", True, True, -0.3, "adds 2 pieces of theirs to the attack on your king")
    said = EF.move_effects(_it("J068"), [e], {**FACTS, "king_move": True}, None)
    assert all(x["phrase"] != e["phrase"] for x in said)
    said = EF.move_effects(_it("J068"), [e], {**FACTS, "king_move": True}, None, EF.ALL - {"G4"})
    assert any(x["phrase"] == e["phrase"] for x in said)


def test_g3_through_move_effects():
    cost = _old("rook_mob", "A", True, False, -0.2, "takes safe squares from your rooks")
    said = EF.move_effects(_it("J292"), [cost], FACTS, None)        # 46...Ne2+ starts a mate
    assert [x["phrase"] for x in said] == ["checks their king"]


def test_c_rule_per_effect():
    small = _old("knight_mob", "A", True, True, 0.07, "gives your knights more safe squares")
    assert EF.move_effects(_it("F13"), [small], FACTS, None) == []


# ---------------------------------------------------------------- the line

def _e(ph, good=True, rank=0, size=None):
    return {"phrase": ph, "good": good, "rank": rank, "size": size}


def test_combine_and_say():
    effs = [_e("gains space", rank=10, size=0.3), _e("develops your knight", rank=5), _e("checks their king", rank=1),
            _e("takes safe squares from your rooks", good=False, size=0.2), _e("takes their pawn (they can take back)", rank=0)]
    named = EF.combine(effs)
    assert EF.say(named) == "takes their pawn (they can take back) and checks their king but takes safe squares from your rooks"
    named = EF.combine([e for e in effs if e["good"]])
    assert EF.say(named) == "takes their pawn (they can take back), checks their king and develops your knight"
    assert EF.say(EF.combine([_e("castles your king", rank=7, size=0.2)])) == "castles your king"
    assert EF.say(EF.combine([_e("loosens your king's pawn shield", good=False, size=0.2)])) == "loosens your king's pawn shield"


# C's round 1: the markers' false classes and their fixes (H1-H3), each a case from the round (FEN, move), and a true one kept.
def _eff(fen, uci, fn):
    from tools.effects1 import fixes as X
    b = chess.Board(fen)
    y = chess.Move.from_uci(uci)
    a = b.copy(stack=False)
    a.push(y)
    return [e[1] for e in fn(b, y, a, X.baseline(b, y))]


def test_h1_a_threat_by_a_piece_they_take_back_is_not_said():
    # a queen trade with check; a queen recapture that the bishop takes; queens facing (they move first); a rook trade with check
    assert _eff("r1b2rk1/p2p1p1p/1p1qp1p1/4R2n/4N3/5N2/P4PPP/R2Q2K1 b - - 3 19", "d6d1", G.threats) == []
    assert _eff("Q2q1bnr/2r2kpp/2B2p2/2p1p3/P1N1P3/2P3P1/4KP1P/R6R b - - 1 22", "d8a8", G.threats) == []
    assert _eff("r1q1kb1r/2p1pppp/p1Q5/1p6/8/2N5/PPn2PPP/2BR2K1 b kq - 1 15", "c8d7", G.threats) == []
    assert _eff("q3rk2/2p2ppp/p2p4/3P4/8/5Q2/PbBB1PPP/R3R1K1 w - - 0 20", "e1e8", G.threats) == []


def test_h1_a_king_attacker_they_take_back_is_not_counted():
    assert _eff("8/6pp/2R2pk1/3Q4/5Rr1/1P4Pq/P4P2/6K1 b - - 4 37", "g4f4", G.king_attack) == []
    assert _eff("r2qk2r/pp3ppp/2nbpn2/3p4/6b1/2P1PNB1/PP1N1PPP/R2QKB1R b KQkq - 2 9", "d6g3", G.king_attack) == []
    assert _eff("r1bqBk2/ppp3bp/1n4p1/4P1N1/5P2/8/PPP3PP/R1BQ1RK1 b - - 0 14", "d8d1", G.king_attack) == []


def test_h2_a_capture_is_read_with_the_captured_piece_off_too():
    # the capturing bishop / queen already hit the king's squares (or the queen) once the captured piece is off
    assert _eff("rn2kbnr/ppp1qppp/3pb3/4p3/2B1P3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 2 5", "c4e6", G.king_attack) == []
    assert _eff("r1bq1k1r/ppp3pp/2n5/2bnp3/2B5/1QP2N2/P2P1PPP/RNB1K2R w KQ - 0 10", "c4d5", G.king_attack) == []
    assert _eff("r4rk1/p1pqbppp/8/8/3pR3/8/PPP2PPP/R1BQ2K1 w - - 1 15", "d1d4", G.threats) == []


def test_h3_no_protects_for_a_defence_handed_over():
    # a defence handed from the queen to the uncovered rook; from the king to the castled rook; from the queen to the rook behind it
    assert _eff("r4bkr/pp5p/2p2p2/6p1/5B2/8/PqP2PPP/R2Q1RK1 w - - 0 16", "d1g4", G.defends) == []
    assert _eff("r1bqk2r/p3ppbp/2p2np1/4p3/2B5/2N5/PPP2PPP/R1BQR1K1 b kq - 1 10", "e8g8", G.defends) == []
    assert _eff("rq3r1k/p3p1bp/1pQ3p1/1N1p4/2pP1P2/2P5/PP3PPP/R3R1K1 b - - 0 17", "b8f4", G.defends) == []


def test_h1_h3_keep_the_true_ones():
    assert _eff("r1bn1rk1/p3ppbp/1p3np1/1Np5/2B1P3/5N2/PPP2PPP/R1BR2K1 b - - 1 11", "f6e4", G.king_attack) == [
        "adds your knight to the attack on their king"]
    assert _eff("r5k1/p4pb1/4rnpp/1Np1p3/4P2B/8/PPPR1PPP/3R2K1 b - - 0 17", "f6e4", G.threats) == ["threatens their rook"]
    assert _eff("r1bqk2r/pp1p1ppp/2n1pn2/2b5/3NPP2/2N5/PPP3PP/R1BQKB1R w KQkq - 1 7", "c1e3", G.defends) == ["protects your knight"]


def test_w2_develops_only_in_the_opening():
    # C's rounds: 19.Bf4 "develops your bishop" in an endgame (2R+B against 2R+N) was false; the same move in the opening keeps it
    it = {"fen": "r6r/ppk2ppp/2nR4/8/2p5/8/PPP3PP/R1B4K w - - 1 19", "uci": "c1f4", "stored_after": [], "phase": "endgame"}
    dev = _old("developed", "L", True, True, 0.3, "develops a piece")
    assert all("develops" not in x["phrase"] for x in EF.move_effects(it, [dev], FACTS, None))
    said = EF.move_effects({**it, "phase": "opening"}, [dev], FACTS, None)
    assert any(x["phrase"] == "develops your bishop" for x in said)


def test_h1_does_not_bring_back_effects1s_like_phrase():
    # C's checker: once H1 silences N1 (19...Qxd1+, a queen trade), EFFECTS-1's "attacks one of their pieces with a cheaper one" for the
    # same unit stays de-duplicated against N1 as B had it
    it = {"fen": "r1b2rk1/p2p1p1p/1p1qp1p1/4R2n/4N3/5N2/P4PPP/R2Q2K1 b - - 3 19", "uci": "d6d1", "stored_after": [], "phase": "middlegame"}
    t = _old("hanging", "T", False, True, 0.3, "attacks an undefended piece of theirs")
    said = [x["phrase"] for x in EF.move_effects(it, [t], {**FACTS, "capture": True}, None)]
    assert "threatens their rook" not in said and "attacks an undefended piece of theirs" not in said

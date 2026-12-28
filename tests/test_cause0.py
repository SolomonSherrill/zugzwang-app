"""CAUSE-0's board code on constructed positions (EXPLANATIONS.md "CAUSE-0", U4, U5). No engine, no data."""
import chess

from tools.cause0 import changes as CH
from tools.cause0 import edits as E


def atoms(fen, played, line):
    p0 = chess.Board(fen)
    return p0, chess.Move.from_uci(played), CH.atoms(p0, chess.Move.from_uci(played), line)


def kinds(ats):
    return {(t["kind"], chess.square_name(t.get("s", t.get("z", 0)))): t for t in ats}


#: the orchestrator's illustration: 14.c4 gives up d4, and ...Bg4, ...Bxf3 and ...Nd4 use it
C4 = "r2q1rk1/2pb1pp1/2np1b1p/p2Np3/Pp2P3/1B1P1N2/1PP2PPP/R2QR1K1 w - - 0 14"
C4_LINE = ["d7g4", "d5e3", "g4f3", "d1f3", "c6d4"]


def test_a_pawn_move_gives_up_a_square():
    _, _, ats = atoms(C4, "c2c4", C4_LINE)
    t = kinds(ats)[("hole", "d4")]
    assert t["used"] == 4


def test_a_knight_in_front_of_the_pawn_gives_it_up_too():
    _, _, ats = atoms("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/3P1N2/PPP2PPP/RNBQKB1R w KQkq - 0 4", "b1c3", ["c6d4"])
    assert ("hole", "d4") in kinds(ats)


def test_a_guard_given_up_and_used():
    # the bishop leaves e2, where it guarded the knight on f3; the bishop on g4 takes it
    fen = "rn1qkb1r/ppp1pppp/5n2/3p4/3P2b1/5N2/PPP1BPPP/RNB1K2R w KQkq - 0 5"
    _, _, ats = atoms(fen, "e2b5", ["c7c6", "b5d3", "g4f3"])
    assert kinds(ats)[("guard", "f3")]["used"] == 2


def test_no_guard_is_lost_where_another_man_takes_over():
    # the same with the queen on d1 behind the bishop: she guards f3 as soon as it leaves
    _, _, ats = atoms("rn1qkb1r/ppp1pppp/5n2/3p4/3P2b1/5N2/PPP1BPPP/RNBQK2R w KQkq - 0 5", "e2b5", ["c7c6"])
    assert ("guard", "f3") not in kinds(ats)


def test_a_line_opened():
    # the pawn leaves f7: the bishop on c4 sees g8
    fen = "r1bq1rk1/pppp1ppp/2n2n2/4p3/2B1P3/2N2N2/PPPP1PPP/R1BQ1RK1 b - - 0 6"
    p0 = chess.Board(fen)
    bp = CH.after(p0, chess.Move.from_uci("f7f6")) if chess.Move.from_uci("f7f6") in p0.legal_moves else None
    assert bp is None                                # the knight stands there: the case below is the one tested
    _, _, ats = atoms("r1bq1rk1/pppp1ppp/2n5/4p3/2B1P3/2N2N2/PPPP1PPP/R1BQ1RK1 b - - 0 6", "f7f6", ["c4g8"])
    assert ("line_open", "g8") in kinds(ats)


def test_the_edits_never_give_back_the_position_or_the_best_move():
    p0, u, ats = atoms(C4, "c2c4", C4_LINE)
    best = chess.Move.from_uci("c2c3")
    es = E.pool(p0, u, best)
    boards = {e["b"].board_fen() for e in es}
    assert p0.board_fen() not in boards
    assert CH.after(p0, best).board_fen() not in boards
    assert CH.after(p0, u).board_fen() not in boards


def test_every_edit_is_legal_and_keeps_the_material():
    p0, u, ats = atoms(C4, "c2c4", C4_LINE)
    bp = CH.after(p0, u)

    def men(b):
        return sorted(p.symbol() for p in b.piece_map().values())
    for e in E.pool(p0, u, chess.Move.from_uci("c2c3")):
        b = e["b"]
        assert b.is_valid() and not b.is_check() and b.turn == (not p0.turn)
        assert men(b) == men(bp)
        assert E.wins(b) <= E.wins(bp)


def test_a_placebo_undoes_nothing():
    p0, u, ats = atoms(C4, "c2c4", C4_LINE)
    got, placebo = E.plan(p0, u, chess.Move.from_uci("c2c3"), ats, C4_LINE, "t")
    assert len(got) == len(ats)
    for es in placebo.values():
        for e in es:
            assert e["atoms"] == 0
            assert not any(CH.gone(t, p0, u, chess.Board(e["fen"]), C4_LINE) for t in ats)


def test_a_lost_castling_right():
    _, _, ats = atoms("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R w KQkq - 0 5", "e1e2", ["d7d6"])
    assert ("castle", "e2") in kinds(ats)


def test_castling_is_read():
    _, _, ats = atoms("r1bqkbnr/pp2ppp1/2n4p/1N6/2Bp4/5N2/PPPP1PPP/R1BQK2R w KQkq - 0 7", "e1g1", ["a7a6", "b5a3"])
    assert all(t["kind"] != "castle" for t in ats)


def test_a_hit_gains_a_move():
    # 9.Qe2 Nd4: the knight hits the queen, which must move
    fen = "r2qkb1r/2p2ppp/p1np1n2/1p2p3/4P1b1/1BNP1N2/PPP2PPP/R1BQ1RK1 w kq - 2 9"
    _, _, ats = atoms(fen, "d1e2", ["c6d4", "e2e3"])
    t = kinds(ats)[("tempo", "e2")]
    assert t["own"] and t["moves"]


def test_a_hit_that_was_there_before_is_no_change():
    from tools.cause0 import strict as ST

    # black bishop g5, white pawn h2: h2-h4 hits it whatever Black plays; a queen already looking at g5 changes nothing
    for fen in ("6k1/pp6/8/6b1/8/8/PP5P/6K1 b - - 0 1", "6k1/pp6/8/6b1/6Q1/8/PP5P/6K1 b - - 0 1"):
        p0, u, r = chess.Board(fen), chess.Move.from_uci("a7a6"), chess.Move.from_uci("h2h4")
        assert ST.there_before(p0, u, r, chess.G5)
    # the bishop came to g5 with the move itself: now the hit is new
    p0 = chess.Board("6k1/pp6/7b/8/8/8/PP5P/6K1 b - - 0 1")
    assert not ST.there_before(p0, chess.Move.from_uci("h6g5"), chess.Move.from_uci("h2h4"), chess.G5)

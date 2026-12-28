"""SHIP-2 (owner, 2026-12-27; EXPLANATIONS.md "SHIP-2"): the counting sentences by the move that wins, whose piece, everything a move hits with the reply's arrow,
one sentence per capture, and why a brilliant by M or X is one. Positions with their stored lines, no ids, no engine."""
from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import chess
import pytest

from tests.test_xfix2 import _card, _loss
from zugzwang.core import claim_truth as T
from zugzwang.core import explain_brilliant as EB
from zugzwang.core import explain_loss as L
from zugzwang.core.card import build_card
from zugzwang.core.compose import explain_ply_full
from zugzwang.core.cost import allowed as A
from zugzwang.core.cost import item as IT
from zugzwang.core.database import MoveAnalysis
from zugzwang.core.explain import stored_ply_row
from zugzwang.core.explain_text import UNKNOWN_SIDE


def _uci(fen: str, sans: str) -> list[str]:
    b = chess.Board(fen)
    return [b.push_san(s).uci() for s in sans.split()]


# ── B: a counted gain, by the move that wins it ──────────────────────────────────────────────────────────────────────

def _case(fen, played, best, after, sb, sa, side, label="blunder"):
    b = chess.Board(fen)
    m = b.push_san(played)
    return {"fen": fen, "played": m.uci(), "pv": _uci(fen, best), "after": _uci(b.fen(), after), "sb": sb, "sa": sa, "side": side, "label": label}


QD7 = _case("rn2kb1r/ppp1pppp/8/1Q6/3qn1b1/5N2/PPP3PP/RNB1KB1R b KQkq - 1 7", "Qd7", "c6 Nxd4 cxb5 Nxb5 Na6 Nd2 Nf6 Nc4",
            "Qxb7 c6 Qxa8 Qd8 Qxa7 Bxf3 gxf3 e6 fxe4 Qh4+ Qf2", [-310, None], [420, None], "black")


def test_his_7_qd7_has_a_card():
    """His D9: "7...Qd7 should have one": 8.Qxb7 takes a pawn at once and forks the rook, which falls next, and the knight."""
    card = _card(QD7)
    assert card is not None and card["source"] == "loss"
    assert card["sentence"] == "8.Qxb7 wins a pawn and forks your rook and knight, and the rook falls next: 9.Qxa8."


def test_the_switch_off_leaves_it_silent(monkeypatch):
    monkeypatch.setattr(L, "SETTLED", False)
    assert _card(QD7) is None


def test_no_sentence_counts_moves_or_worth():
    from tests.test_xfix2 import CASES
    for c in CASES:
        s = _card(c)["sentence"]
        assert "at least" not in s and "worth" not in s and " by move " not in s, s


def test_a_hit_is_by_the_piece_that_moved():
    """Round 2 of the markers: "Nxf4 would have taken the bishop and hit the knight on e5": the knight only took the guard, the queen hits e5."""
    fen = "4k3/8/8/4n3/3Q1b2/3N4/8/4K3 w - - 0 1"
    r = T.replay(fen, _uci(fen, "Nxf4 Kf7 Qxe5"))
    assert L._how(r, chess.WHITE, 0, 2) is None
    fen = "4k3/8/8/8/3p4/5N2/2n5/7K w - - 0 1"                             # Nxd4 does hit c2
    assert L._how(T.replay(fen, _uci(fen, "Nxd4 Kd7 Nxc2")), chess.WHITE, 0, 2)[0] == "hits"


# ── E: whose piece ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_piece_left_hanging_is_said_as_such():
    """His 34...b2: the bishop on e4 was hanging already."""
    fen = "6k1/2p2p1p/p7/P7/3pbK2/1p5P/3N1P2/8 b - - 1 34"
    c = _case(fen, "b2", "Bc2 Ke5 b2 Kxd4 b1=R Nxb1 Bxb1 h4", "Kxe4 c5 Kd3", [-420, None], [150, None], "black")
    assert _card(c)["sentence"] == "This leaves your bishop on e4 hanging: 35.Kxe4."


def test_a_trade_first_names_the_piece_that_falls():
    got = _loss("N2k1b1r/pQ2ppp1/4bn1p/1B1p4/3n4/5P2/PPq3PP/R1B1K1NR w KQ - 3 18",
                "Qc7+ Qxc7 Nxc7 Kxc7 Bf4+ Kd8 Bd3 Bd7 Rc1 Nc6 Bb5 Nb4 Bc7+ Ke8",
                "Bd2 Nxb5 Rc1 Qxc1+ Bxc1 Nd6 Qxa7 Bf5 Bd2 e5 Qc7+ Ke8 Bb4 Nc8 Bxf8", side="white")
    assert got.text == "Black now wins your knight, starting with 18...Qxc7."


# ── D: everything the move hits, and its arrow ───────────────────────────────────────────────────────────────────────

QH4 = {"fen": "r3r1k1/1b3pnp/1p3qp1/p1pPp3/P1P1N3/2QB3P/1P3PP1/R3R1K1 b - - 1 19", "uci": "f6h4", "best": "f6d8",
       "after": "e4d6 e8e7 e1e5 e7d7 d6e4 a8f8 e5g5 g7e8 e4f6 e8f6 c3f6 h4d4 f6d4 c5d4 g5e5 d7d8 a1e1 b7c8 f2f3 c8d7".split(),
       "score_after": [-252, None], "drop": 1.56, "reply": None, "reply_label": None, "reply_best": "e4d6"}


def test_his_19_qh4_names_the_rook_the_bishop_and_the_pawn():
    got = A.draft(QH4)
    assert got["sentence"] == ("19... Qh4 stops guarding d6, which allows 20. Nd6, hitting your rook on e8 and your bishop on b7 and uncovering an attack on "
                               "your pawn on e5.")
    assert got["marks"]["reply"] == ["e4", "d6"]
    assert set(got["marks"]["red"]) == {"e8", "b7", "e5"}


# ── C: one sentence per capture ──────────────────────────────────────────────────────────────────────────────────────

def _after(fen, uci):
    b = chess.Board(fen)
    b.push_uci(uci)
    return b


@pytest.mark.parametrize("today, same", [
    ("This allows Black to win a rook: 41...Kxf6.", True), ("Black now wins your knight, starting with 41...Kxf6.", True),
    ("This allows mate in 4.", False), (None, False)])
def test_his_41_ng5_is_said_once(today, same):
    b = _after("8/8/5Nk1/7N/8/8/8/K7 w - - 0 41", "h5f4")            # any board where ...Kxf6 is the reply
    text = "41. Nf4 lets Black fork your two knights (41... Kxf6): you lose a rook and a knight for the pawn (42... Kxf5)."
    assert IT.same_loss(today, text, b, chess.Move.from_uci("g6f6"), "rook") is same


# ── F: why the move is brilliant ─────────────────────────────────────────────────────────────────────────────────────

def _brilliant(fen, played, cp, **kw):
    uci = _uci(fen, played)[0]
    return MoveAnalysis(ply=50, fen_before=fen, played_uci=uci, best_uci=uci, pv_uci=kw.pop("pv", uci), score_before_cp=cp, score_before_mate=None,
                        score_after_cp=cp, score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None, classification="brilliant",
                        is_book=False, **kw)


RD1 = ("3r2k1/pbR2pp1/5q1p/5N2/4p1Q1/2P1PnPB/P4PKP/8 b - - 0 25", "Rd1", 522)


@pytest.mark.parametrize("voice, text", [
    ("black", "Leaves your bishop on b7 hanging: if 26.Rxb7, Rg1 is mate."),
    ("white", "Black leaves the bishop on b7 hanging: if 26.Rxb7, Rg1 is mate."),
    (UNKNOWN_SIDE, "Black leaves the bishop on b7 hanging: if 26.Rxb7, Rg1 is mate.")])
def test_m_says_the_piece_and_the_mate(voice, text):
    got = EB.why(_brilliant(*RD1), [], voice)
    assert (got.text, got.kind, got.square, got.capture, got.mate) == (text, "M", "b7", "c7b7", "d1g1")


QE7 = ("2kr1b1r/p1p1qppp/2p5/3p4/4n3/3P1Q2/PPP2PPP/RNB1R1K1 b - - 0 11", "Ng5")


def test_m_where_taking_does_not_mate_at_once_reads_the_stored_answer():
    fen, played = QE7
    ma = _brilliant(fen, played, 60)
    assert EB.why(ma, [], "black") is None                                   # no stored answer: nothing proven, nothing said
    t = _after(fen, ma.played_uci)
    t.push_san("Rxe7")
    good = replace(ma, deep_json=json.dumps({t.fen(): [90, None, 22]}))
    assert EB.why(good, [], "black").text == "Leaves your queen on e7 hanging and threatens Qxe1 mate."
    assert EB.why(replace(ma, deep_json=json.dumps({t.fen(): [-300, None, 22]})), [], "black") is None      # taking it is fine: nothing said


def test_a_move_that_is_not_brilliant_says_nothing():
    assert EB.why(replace(_brilliant(*RD1), classification="best"), [], "black") is None


def _card_of(ma, reply, voice):
    after = _after(ma.fen_before, ma.played_uci)
    nxt = replace(ma, ply=ma.ply + 1, fen_before=after.fen(), played_uci=reply[0], best_uci=reply[0], pv_uci=" ".join(reply), classification="best",
                  score_before_cp=-(ma.score_before_cp or 0))
    by = {ma.ply: ma, ma.ply + 1: nxt}
    rows = {p: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": [], "hard_only_move": None} for p, m in by.items()}
    return build_card(rows, ma.ply, voice, explain_ply_full(rows, ma.ply, voice), depth=14, brilliant=EB.of(by, ma.ply, [], voice))


def test_the_board_marks_the_hanging_piece_and_the_mate():
    ma = _brilliant(*RD1)
    card = _card_of(ma, _uci(_after(ma.fen_before, ma.played_uci).fen(), "Nxh6+ Qxh6"), "black")
    assert card["source"] == "brilliant" and card["sentence"].startswith("Leaves your bishop on b7 hanging")
    drawn = [(m["kind"], m.get("sq") or m["from"] + m["to"], m["color"]) for m in card["marks"]]
    assert drawn == [("square", "b7", "red"), ("arrow", "d1g1", "green")]
    assert card["line"]["sans"] == ["Rxb7", "Rg1#"] and card["why"]["groups"]


RXC4 = ("7b/3k3p/p2p2p1/Pp2p1B1/2n5/1R6/5PPP/2R3K1 w - - 6 30", "Rxc4", "Rxc4 bxc4 Rb8 Bg7 Rb7+ Kc6 Rxg7 d5")


def test_x_gives_up_the_rook_only_where_the_reply_takes_it(monkeypatch):
    fen, played, line = RXC4
    ma = _brilliant(fen, played, 300, pv=" ".join(_uci(fen, line)))
    monkeypatch.setattr(EB, "by_x", lambda *a: True)
    after = _after(fen, ma.played_uci)
    assert EB.why(ma, _uci(after.fen(), "bxc4 Rb8"), "white").text == "This gives up the rook on c4 — bxc4 takes it, and that is the point."
    assert EB.why(ma, _uci(after.fen(), "Bg7"), "white") is None
    monkeypatch.setattr(EB, "by_x", lambda *a: False)                      # every other brilliant keeps its card
    assert EB.why(ma, _uci(after.fen(), "bxc4 Rb8"), "white") is None


def test_the_switch_off_says_nothing(monkeypatch):
    monkeypatch.setattr(EB, "WHY", False)
    assert EB.why(_brilliant(*RD1), [], "black") is None


def _row(fen, uci, pv, before, after, label, ply):
    return SimpleNamespace(ply=ply, fen_before=fen, played_uci=uci, best_uci=pv.split()[0], pv_uci=pv, score_before_cp=before, score_before_mate=None,
                           score_after_cp=after, score_after_mate=None, classification=label, is_book=False)


def test_an_opening_mistake_marks_the_pawn_the_reply_takes():
    """His C7: 7.e4 exd4: the red arrow ends on the pawn it wins, marked as WHY-NOW marks a piece won."""
    fen = "r1bqk1nr/pp1n1pbp/2p3p1/3pp3/3P4/2N1PN2/PPPB1PPP/R1Q1KB1R w KQkq - 0 7"
    pv = "d4e5 d7e5 f1e2 d8e7 f3e5 e7e5 e2f3 c8f5 e1g1 e8c8 f1e1 g8f6 c3e2 f6e4"
    after = "e5d4 c3e2 d5e4 f3d4 d7e5 h2h3 a7a5 d2e3 a5a4 e2c3 f7f5 c1d2 a4a3 e1c1 a3b2 c1b1 g8f6"
    b = chess.Board(fen)
    b.push_uci("e3e4")
    prev = _row("r1bqk1nr/pp1nppbp/2p3p1/3p4/3P4/2N1PN2/PPPB1PPP/R1Q1KB1R b KQkq - 3 6", "e7e5", "e7e5", 54, 54, "best", 11)
    by = {11: prev, 12: _row(fen, "e3e4", pv, -54, -207, "mistake", 12), 13: _row(b.fen(), "e5d4", after, 207, 207, "best", 13)}
    it = IT.read_item(by, 12, None, "white", None)
    said = IT.say(IT.fill(it, lambda board: (207 if board.turn == chess.BLACK else -207, None), None))
    assert said["sentence"] == "7. e4 lets Black win a pawn at once (7... exd4)."
    assert said["marks"]["reply"] == ["e5", "d4"] and said["marks"]["red"] == ["d4"]


def test_a_move_in_brackets_is_printed_once_and_the_piece_is_his():
    assert IT.once("20... f5 lets White give a discovered check (21. Rxd8+): you lose a rook (21. Rxd8+).") == "20... f5 lets White give a discovered check (21. Rxd8+): you lose a rook."
    assert IT.once("41. Ng5 lets Black fork your two knights (41... Kxf6): you lose a rook and a knight for the pawn (42... Kxf5).").count("(") == 2
    b = chess.Board("2r1qrk1/2p1nppp/p1np4/1pb1p1B1/4P1Q1/1BPP3P/PP3PP1/R4RK1 w - - 2 15")
    assert IT.yours("14... Nce7 lets White trap the rook on f8 and win it.", b, chess.WHITE) == "14... Nce7 lets White trap your rook on f8 and win it."
    assert IT.yours("misses 15. Nd5, which hits the rook on f1.", b, chess.WHITE) == "misses 15. Nd5, which hits the rook on f1."


def _line(fen, sans):
    from zugzwang.core.cost import events1 as EV1
    b = chess.Board(fen)
    x, moves, boards_ = b.turn, [], [b.copy(stack=False)]
    for s in sans.split():
        moves.append(b.push_san(s))
        boards_.append(b.copy(stack=False))
    return SimpleNamespace(x=x, moves=moves, boards=boards_, EV1=EV1)


def test_a_discovered_check_says_what_it_hits():
    from zugzwang.core.cost import hits as HI
    line = _line("3rkb1r/2p3pp/p1p2nb1/4N3/8/2N5/PP3PPP/R1B1RK2 w k - 1 14", "Nxg6+")
    words, more = HI.name_all("discovered", {"check": True, "i": 0}, None, line, "a discovered check")
    assert words == "a discovered check that takes your bishop and hits your rook on h8" and [chess.square_name(s) for s in more] == ["g6", "h8"]


def test_a_capture_names_everything_it_hits_too():
    from zugzwang.core.cost import hits as HI
    line = _line("r1bqr1k1/5p1p/p1pp1bp1/1p6/N1P5/1P2PQ2/P3BPPP/3R1RK1 w - - 0 15", "Qxc6")
    words, more = HI.name_all("hanging", {"i": 0}, {"sq": chess.C6, "type": chess.PAWN, "j": 0}, line, "winning it and hitting your rook on a8", chess.A8)
    assert words == "winning it and hitting your rook on a8, your pawn on b5 and your pawn on d6" and len(more) == 2


@pytest.mark.parametrize("fen,sans,text", [
    ("r1bqkb1r/1ppp1ppp/p1n2n2/4N3/B7/8/PPPP1PPP/RNBQR1K1 b kq - 0 7", "d6 Nxc6+ Be7 Nxd8+ Kxd8 d3 Bd7 Nc3", "White now wins your queen, starting with 8.Nxc6+."),
    ("r1b1kb2/ppppqp1Q/2n3p1/8/8/5N2/PP3PPP/RNB1R1K1 b q - 1 13", "Ne5 Rxe5 d6 Rxe7+ Bxe7 Nc3 Be6 Bh6", "White now wins your queen and a knight for a rook, starting with 14.Rxe5."),
    ("r3kb1r/pppbqppp/5n2/3P2B1/1n6/P1NP1N2/1P2BPPP/R2QK2R b KQkq - 0 11", "N4xd5 Nxd5 Nxd5 Bxe7 Bxe7 O-O O-O Re1",
     "The knights come off and you lose your queen for a bishop and a pawn: 12.Nxd5."),
])
def test_a_queen_that_falls_next_is_named_and_what_comes_back(fen, sans, text):
    """The check of B, E and F: the card named the knight taken first, or "a rook down" for a queen given for a bishop."""
    assert _loss(fen, sans, "Kd8" if " Ne5 " in f" {sans} " and "Rxe5" in sans else "h6").text == text


def test_whose_piece_and_what_came_back():
    from zugzwang.core.explain_text import owned_phrase
    assert owned_phrase(("q",), ("r",), "your") == "your queen for a rook"
    assert owned_phrase(("q", "p"), ("r", "n"), "the") == "the queen and a pawn for a rook and a knight"
    assert owned_phrase(("q", "n", "p", "p"), ("r", "r"), "your") == "your queen, a knight and two pawns for two rooks"
    assert owned_phrase(("n", "n"), ("r",), "your") == "two knights for the rook"


def test_the_price_is_said_only_where_it_lowers_the_win():
    from zugzwang.core.explain_text import price_said
    assert price_said(("q",), ("r",)) and price_said(("q", "p"), ("r", "n"))
    assert not price_said(("b", "n"), ("r",)) and price_said(("q",), ("r", "n"))
    assert not price_said(("q", "r", "n", "p"), ("b",)) and not price_said(("q",), ("p", "p"))


@pytest.mark.parametrize("fen,sans,text", [
    ("rn1qk2r/p1ppp2p/1p3np1/6BP/3P1Q2/8/PPP2PbR/RN2K3 b Q - 1 12", "Be4 Bxf6 exf6 Qxe4+ Qe7 Nc3 Qxe4+ Nxe4 g5 Nxf6+", "White now wins your bishop, starting with 13.Bxf6."),
    ("r2k1b1r/p2bq1pp/1pn5/5pN1/3p1P2/3RBQ2/P2N2PP/2R3K1 b - - 3 23", "dxe3 Qxc6 Qd6 Qxa8+ Ke7 Rxd6 Kxd6 Nc4+", "White now wins your rook, starting with 24.Qxc6."),
])
def test_the_piece_that_is_lost_not_the_one_traded_first(fen, sans, text):
    """The second check of B, E and F: a like piece given for the first capture, or later for something else, does not cancel the one that falls."""
    assert _loss(fen, sans, "h6").text == text


def test_a_side_that_is_ahead_is_not_called_a_piece_down():
    got = _loss("r3r1k1/1p3pB1/p5pp/2qPp3/P1P1P3/2NBQ2P/R3n1P1/5RK1 w - - 1 22", "Kf2 Qxe3+ Kxe3 Nxc3 Ra3 Nxa4 Rxa4 Kxg7 Rc1 b5", "Kh1 Qxe3", side="black")
    assert "down" not in got.text, got.text


def test_a_rook_given_for_a_bishop_is_not_a_rook_won():
    """The third check: 12.Rxe6+ fxe6 13.Bxa8 wins a bishop in all; a rook lost for two bishops by a side that was ahead leaves him no rook down."""
    got = _loss("r2qkb1r/2p2ppp/p3b3/1p1BR3/8/8/PPPP1PPP/RNBQ2K1 b kq - 0 11", "Qd6 Rxe6+ fxe6 Bxa8 Qd4 Bc6+ Kd8 c3 Qc4 Bf3", "c6")
    assert "rook" not in got.text, got.text
    got = _loss("2r3k1/pb3ppp/1q2pb2/8/2Q1P3/2N5/P4PPP/R3R1K1 w - - 1 20", "Rab1 Rxc4 Rxb6 axb6 Nb5 Be7 e5 Ba6 Nd6 Rc6", "Qa4", side="white")
    assert got.text == "The queens come off and you lose a rook: 20...Rxc4."

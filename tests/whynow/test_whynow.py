"""WHY-NOW (EXPLANATIONS.md "WHY-NOW"): the halves, P_before, the verdicts, the tactic reader, the change kinds and the sentences, on
constructed positions only (no engine, no database)."""
from __future__ import annotations

import chess

from tools.whynow import change as CH
from tools.whynow import common as C
from tools.whynow import sentences as SE
from tools.whynow import tactic as TC
from tools.whynow.test import null_board, verdict
from zugzwang.core.cost import events1 as EV1


def _after(fen: str, uci: str) -> chess.Board:
    b = chess.Board(fen)
    b.push(chess.Move.from_uci(uci))
    return b


def _read(b0_fen: str, u: str, line: list[str], sc: float = 50.0):
    b0 = chess.Board(b0_fen)
    p_now = _after(b0_fen, u)
    ln = EV1.make_line(p_now.fen(), line, p_now.turn)
    t, g = TC.winning(ln, sc)
    return b0, chess.Move.from_uci(u), p_now, ln, t, g


# R15's shape: their knight leaves f6, where it guarded h7; the queen and bishop battery now mates on h7.
DEFENDER = "5rk1/5ppp/5n2/8/8/3Q4/8/1B4K1 b - - 0 17"
# their knight leaves d1 and opens the first rank: the rook on a1 takes the rook on h1.
LINE = "K6k/8/8/8/8/8/8/R2n3r b - - 0 30"
# their queen goes to a8, where the knight on b5 forks it with the king.
PUT = "3qk3/8/8/1N6/8/8/8/4K3 b - - 0 20"


def test_halves_are_by_game_and_stable():
    assert C.half("abc") == C.half("abc")
    assert {C.half(str(i)) for i in range(50)} == {0, 1}
    assert C.item_order("g", 3, "G") != C.item_order("g", 3, "C")


def test_null_board_gives_him_the_move_and_refuses_a_check():
    b = null_board(DEFENDER)
    assert b is not None and b.turn == chess.WHITE and b.ep_square is None
    assert null_board("4k3/8/8/8/8/8/8/R3K3 b - - 0 1") is None or not chess.Board("4k3/8/8/8/8/8/8/R3K3 b - - 0 1").is_check()
    assert null_board("4k3/8/8/8/8/8/8/4RK2 b - - 0 1") is None          # they are in check: passing is not legal


def test_verdicts_follow_the_ladder():
    assert verdict(0.30, 0.0, False, False, 0, 0) == "fails"
    assert verdict(0.30, 0.28, False, False, 0, 0) == "already"          # as bad now as before: not their move's doing
    assert verdict(0.08, 0.0, False, False, 0, 0) == "less"
    assert verdict(0.0, 0.0, True, False, 0, 0) == "less"                # mates now, not before
    assert verdict(0.0, 0.0, False, False, 5, 3) == "less"               # wins 2 more now
    assert verdict(0.0, 0.0, False, False, 4, 3) == "already"


def test_the_tactic_reader_counts_the_move_itself():
    _, _, _, _, t, g = _read(LINE, "d1b2", ["a1h1"])
    assert t is not None and t["kind"] == "hanging" and t["i"] == 0       # COST-2's index-0 filter is not applied (W2)
    assert g is not None and g["net"] == 5


def test_defender_moved_away_r15_shape():
    b0, u, p_now, ln, t, g = _read(DEFENDER, "f6d7", ["d3h7"])
    assert t["kind"] == "mate" and t["n"] == 1
    fits = CH.name(b0, u, ln, t)
    assert fits[0]["kind"] == "defender" and fits[0]["s"] == chess.H7
    s = SE.sentence(b0, u, p_now, ln.moves[0], fits[0], t, ln, g, past=False)
    assert s == "Their 17... Nd7 took the knight off f6, where it guarded the pawn on h7, so 18. Qxh7# is now mate."
    assert SE.sentence(b0, u, p_now, ln.moves[0], fits[0], t, ln, g, past=True).endswith("so 18. Qxh7# would have been mate.")


def test_a_line_opened():
    b0, u, p_now, ln, t, g = _read(LINE, "d1b2", ["a1h1"])
    fits = CH.name(b0, u, ln, t)
    assert [f["kind"] for f in fits] == ["line"]
    assert SE.sentence(b0, u, p_now, ln.moves[0], fits[0], t, ln, g, past=False) == \
        "Their 30... Nb2 opened the first rank for your rook on a1, so 31. Rxh1+ now wins the rook on h1."


def test_a_piece_put_where_it_can_be_forked_round_1(monkeypatch):
    monkeypatch.setattr(CH, "ROUND2", False)
    monkeypatch.setattr(SE, "ROUND2", False)
    b0, u, p_now, ln, t, g = _read(PUT, "d8a8", ["b5c7", "e8d7", "c7a8"])
    assert t["kind"] == "fork"
    fits = CH.name(b0, u, ln, t)
    assert fits[0]["kind"] == "put" and fits[0]["b"] == chess.A8
    assert SE.sentence(b0, u, p_now, ln.moves[0], fits[0], t, ln, g, past=False) == \
        "Their 20... Qa8 put the queen on a8, so 21. Nc7+ now forks the king and the queen, winning the queen."


def test_round_2_names_the_guard_given_up_first_and_drops_the_gain():
    b0, u, p_now, ln, t, g = _read(PUT, "d8a8", ["b5c7", "e8d7", "c7a8"])
    fits = CH.name(b0, u, ln, t)
    assert [f["kind"] for f in fits] == ["defender", "put"]        # the queen on d8 guarded c7, where the knight lands
    assert SE.sentence(b0, u, p_now, ln.moves[0], fits[0], t, ln, g, past=False) == \
        "Their 20... Qa8 took the queen off d8, where it guarded c7, so 21. Nc7+ now forks the king and the queen."


def test_round_2_says_a_later_tactic_only_when_it_mates_and_uses_the_fresh_mate_length():
    b0, u, p_now, ln, t, g = _read(DEFENDER, "f6d7", ["d3h7"])
    assert SE.tactic_clause({**t, "i": 2}, ln, None, False, mate_n=2) == "now mates in 2"
    assert SE.tactic_clause({"kind": "fork", "i": 2, "targets": [[4, 6], [0, 5]]}, ln, None, False) is None
    assert SE.tactic_clause(t, ln, None, True, mate_n=1) == "would have been mate"


def test_round_2_verdict_needs_the_move_worse_before():
    assert verdict(0.30, 0.0, False, False, 0, 0, wp_now=0.90, wp_before=0.88) == "already"   # it scored as well before
    assert verdict(0.30, 0.0, False, False, 0, 0, wp_now=0.90, wp_before=0.40) == "fails"
    assert verdict(0.0, 0.0, False, True, 9, 0, wp_now=0.99, wp_before=0.80) == "already"     # it mated before: no "wins more" by material


def test_recapture_and_exchange_are_silent():
    fen = "4k3/8/8/3p4/8/2N5/8/4K3 b - - 0 9"
    b0 = chess.Board("4k3/8/8/3p4/8/2N5/8/3BK3 b - - 0 9")
    assert not CH.recapture(b0, chess.Move.from_uci("d5d4"), chess.Move.from_uci("c3d5"))
    b0 = chess.Board("4k3/8/2n5/8/3B4/8/8/4K3 b - - 0 9")              # their knight takes the bishop on d4
    assert CH.recapture(b0, chess.Move.from_uci("c6d4"), chess.Move.from_uci("e1d2")) is False
    b0 = chess.Board("4k3/8/2n5/8/3B4/4P3/8/4K3 b - - 0 9")
    u = chess.Move.from_uci("c6d4")
    assert CH.recapture(b0, u, chess.Move.from_uci("e3d4"))
    p_now = _after(b0.fen(), "c6d4")
    ln = EV1.make_line(p_now.fen(), ["e3d4"], chess.WHITE)
    t = {"kind": "hanging", "i": 0, "victim": chess.KNIGHT, "square": chess.D4}
    assert CH.exchange(b0, u, ln, t)                                     # a bishop for a knight: he wins back what they took
    assert chess.Board(fen).is_valid()


def test_pieces_are_grouped():
    assert SE.gain_suffix({"took": ["r", "p", "p"], "gave": ["n"], "by_captures": True}) == ", winning a rook and two pawns for a knight"
    assert SE.gain_suffix({"took": ["q"], "gave": [], "by_captures": True}) == ", winning the queen"
    assert SE.gain_suffix({"took": ["q"], "gave": ["p"]}) == ""            # from the counts (a promotion): not said

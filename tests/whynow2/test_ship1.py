"""SHIP-1 C (EXPLANATIONS.md "SHIP-1", Z1, Z2, Z4): his WHY-NOW-2 read's notes in the core, by FEN and move (no engine, no database).
Z1 (his #7): a piece his capture "hits" is named only if the static exchange wins it there. Z2 (his #6): no grey "their last move" arrow
where their move ended on his capture square or a square already marked. Z4: on in every build. The game ids and plies:
review/scratch/ship1/c_changed.out (#7 is the item "G ... ply 35" there) and review/scratch/ship1/c_arrows.out."""
from __future__ import annotations

import chess
import pytest

from zugzwang import config
from zugzwang.core.why_now import rules
from zugzwang.core.why_now import sentence as SE

from .test_why_now import ITEMS, _say

#: his WHY-NOW-2 read's #7 (a good move): "it doesn't hit the rook on f1, it hits the bishop on b2"
READ7 = dict(prev_fen="r1b3k1/pp3pbp/2p3p1/3p4/4q3/1PP4P/PB2BPP1/R3K2R w KQ - 0 18", prev_uci="e1g1",
             fen="r1b3k1/pp3pbp/2p3p1/3p4/4q3/1PP4P/PB2BPP1/R4RK1 b - - 1 18", uci="e4e2",
             line=["e4e2", "b2a3", "c8e6", "a1e1", "e2a6", "a3d6", "c6c5", "d6c7", "a8e8", "e1e3", "g6g5"], kind="G",
             tactic={"kind": "hanging", "i": 0, "victim": 3, "square": 12},
             gain={"net": 3, "took": ["b"], "gave": [], "move": "18... Qxe2", "index": 0, "by_captures": True}, mate_n=None)


@pytest.fixture
def ship1_rules(monkeypatch):
    for k, v in (("FIXES", True), ("C_FIXES", True), ("D_FIXES", True), ("HITS_WON", True), ("HITS_EQUAL", False),
                 ("GREY_ONLY_NEW", True)):
        monkeypatch.setattr(rules, k, v)
    return monkeypatch


def test_the_switches_ship_on():
    assert rules.HITS_WON is True and rules.GREY_ONLY_NEW is True and rules.HITS_EQUAL is False


def test_his_7_the_rook_on_f1_is_not_named(ship1_rules):
    assert _say(READ7)["sentence"] == "Their 18. O-O left the bishop on e2 unprotected, so 18... Qxe2 now wins it."
    ship1_rules.setattr(rules, "HITS_WON", False)
    assert _say(READ7)["sentence"].endswith("so 18... Qxe2 now takes the bishop on e2 and hits the rook on f1.")


def test_his_7_the_exchange_on_f1_and_on_b2():
    after = chess.Board(READ7["fen"])
    after.push_uci("e4e2")
    assert SE.exchange(after, chess.F1, chess.BLACK) == 5 - 9          # Qxf1 Kxf1: the king defends the rook
    assert SE.exchange(after, chess.B2, chess.BLACK) == 3              # the bishop on b2 is loose


def test_his_7_the_bishop_on_b2_with_equal_value_on(ship1_rules):
    ship1_rules.setattr(rules, "HITS_EQUAL", True)
    assert _say(READ7)["sentence"].endswith("so 18... Qxe2 now takes the bishop on e2 and hits the bishop on b2.")


def test_his_5_the_rook_on_a8_is_still_named(ship1_rules):
    r = _say(ITEMS["read 5"])
    assert r["sentence"].endswith("so 16. Qxb7 now takes the bishop on b7 and hits the rook on a8.")
    after = chess.Board(ITEMS["read 5"]["fen"])
    after.push_uci("d5b7")
    assert SE.exchange(after, chess.A8, chess.WHITE) > 0


@pytest.mark.parametrize("fen,s,side,want", [
    ("4k3/8/8/3r4/8/8/8/3RK3 w - - 0 1", chess.D5, chess.WHITE, 5),          # a loose rook
    ("4k3/8/4p3/3r4/8/8/8/3RK3 w - - 0 1", chess.D5, chess.WHITE, 0),         # a pawn guards it: Rxd5 exd5, rook for rook
    ("4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1", chess.D5, chess.WHITE, 3 - 5),     # a knight guarded by a pawn: the rook lost
    ("3rk3/8/8/3n4/8/8/3R4/3RK3 w - - 0 1", chess.D5, chess.WHITE, 3),        # x-ray: Rxd5 Rxd5 Rxd5, a knight up
    ("4k3/8/8/3r4/4K3/8/8/8 w - - 0 1", chess.D5, chess.WHITE, 5),            # the king takes a loose piece
    ("4k3/8/2b5/3r4/4K3/8/8/8 w - - 0 1", chess.D5, chess.WHITE, 0),          # not a guarded one
    ("4k3/8/8/3r4/8/8/8/4K3 w - - 0 1", chess.D5, chess.WHITE, 0),            # nothing attacks it
])
def test_the_static_exchange(fen, s, side, want):
    assert SE.exchange(chess.Board(fen), s, side) == want


def test_his_6_no_grey_arrow_onto_his_capture_square(ship1_rules):
    """r2 30: their 14... Rd8 and his 15. Bxd8 takes on d8: the grey arrow repeats his move"""
    r = _say(ITEMS["r2 30"])
    assert r["marks"]["their"] is None and r["sentence"] == ITEMS["r2 30"]["now"]


def test_his_6_no_grey_arrow_onto_a_red_square(ship1_rules):
    """r2 40: their 27... Qxf3 put the queen on f3, red (the discovered attack's target)"""
    r = _say(ITEMS["r2 40"])
    assert r["marks"]["red"] == ["f3"] and r["marks"]["their"] is None


def test_his_6_the_grey_arrow_stays_where_it_adds(ship1_rules):
    assert _say(ITEMS["read 2 (WN1)"])["marks"]["their"] == "d2d3"          # d3: nothing marked there
    assert _say(ITEMS["read 1 (WN3)"])["marks"]["their"] == "d5e3"          # e3: the yellow square is d5, where the knight was
    assert _say(READ7)["marks"]["their"] == "e1g1"


def test_his_6_off_draws_it_everywhere(ship1_rules):
    ship1_rules.setattr(rules, "GREY_ONLY_NEW", False)
    assert _say(ITEMS["r2 30"])["marks"]["their"] == "h8d8"


def test_z4_on_in_every_build():
    assert config.WHY_NOW_SETS == frozenset({"G", "C"})


# The items' marks under the shipped rules (SHIP-1's checker, C 3 and 4): the grey arrow goes on exactly these six items, by the reason
# given; every other mark, and every sentence, is the item's as WHY-NOW-2 wrote it.
SHIPPED_THEIR_NONE = {"r2 30": "his capture square", "r2 40": "a red square", "read 8": "his capture square",
                      "read 16": "his capture square", "read 19": "a check arrow's end", "read 20": "his capture square"}


@pytest.mark.parametrize("name", sorted(ITEMS))
def test_each_item_under_the_shipped_rules(name):
    assert rules.HITS_WON and rules.GREY_ONLY_NEW
    c = ITEMS[name]
    r = _say(c)
    assert r.get("sentence") == c["now"]
    assert r.get("silent") == c["silent"]
    if c["now"]:
        want = dict(c["marks"])
        if name in SHIPPED_THEIR_NONE:
            want["their"] = None
            m = r["marks"]
            to, his_to = c["prev_uci"][2:4], c["uci"][2:4]
            reason = ("his capture square" if to == his_to else "a red square" if to in m["red"] else
                      "the yellow square" if to == m["yellow"] else "a check arrow's end" if any(a[1] == to for a in m["check"]) else None)
            assert reason == SHIPPED_THEIR_NONE[name]
        assert r["marks"] == want


def test_z2_a_check_arrows_end():
    """read 19: their 36. Kd5 walks into his 36... Qb3+: the king on d5 is the check arrow's end, so their move's arrow is not drawn"""
    c = ITEMS["read 19"]
    r = _say(c)
    assert c["prev_uci"] == "c4d5" and c["marks"]["their"] == "c4d5"
    assert "d5" not in r["marks"]["red"] and r["marks"]["yellow"] != "d5"
    assert ["b3", "d5"] in r["marks"]["check"]
    assert r["marks"]["their"] is None

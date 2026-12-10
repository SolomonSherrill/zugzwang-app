"""SKILLS-0 B (COACH.md "SKILLS-0", S3, S4, S12): the area order and the subgroups' splits on constructed cases."""
from __future__ import annotations

import pytest

from tools.skills0 import labels as LB


def f(**kw):
    base = {"time_low": False, "allowed": False, "missed": False, "forcing_opp": False, "forcing_me": False, "hung": False,
            "book": False, "phase": "middlegame", "wp": 0.5, "best_at_king": False, "played_at_king": False}
    base.update(kw)
    return base


@pytest.mark.parametrize("kw, want", [
    ({}, ("positional", None)),
    ({"time_low": True, "allowed": True, "hung": True}, ("time", None)),
    ({"allowed": True, "missed": True}, ("defending", "threats")),
    ({"missed": True, "forcing_opp": True}, ("tactics", None)),                # a moment: K7's clause does not apply
    ({"forcing_opp": True, "forcing_me": True}, ("defending", "threats")),     # no moment: the opponent's line first
    ({"forcing_me": True, "hung": True}, ("tactics", None)),
    ({"hung": True, "book": True}, ("defending", "loose")),
    ({"book": True, "phase": "endgame"}, ("openings", None)),
    ({"phase": "opening"}, ("openings", None)),
    ({"phase": "endgame", "wp": 0.9}, ("endgames", None)),
    ({"wp": 0.70}, ("converting", None)),
    ({"wp": 0.29, "best_at_king": True}, ("worse", None)),
    ({"best_at_king": True}, ("attacking", None)),
    ({"best_at_king": True, "played_at_king": True}, ("positional", None)),
])
def test_the_area_order(kw, want):
    assert LB.area(f(**kw)) == want


def test_a_dropped_area_falls_to_the_next_rule():
    assert LB.area(f(wp=0.8), frozenset({"converting"})) == ("positional", None)
    assert LB.area(f(), frozenset({"positional"})) == ("other", None)
    assert LB.area(f(hung=True), frozenset({"defending"})) == ("positional", None)


@pytest.mark.parametrize("themes, mate, want", [
    (["mateIn1", "backRankMate"], True, "other mates"),        # coach.primary: a back-rank mate before a mate in one
    (["mateIn1"], True, "mates in one"),
    (["knightFork", "fork"], True, "forks"),                  # a mating line whose primary theme is a fork
    (["mateIn2"], True, "mates in two"),
    (["smotheredMate"], True, "other mates"),
    ([], True, "other mates"),
    (["pin", "knightFork", "fork"], False, "forks"),
    (["doubleCheck"], False, "discovered attacks"),
    (["skewer", "pin"], False, "skewers"),
    (["hangingPiece"], False, "loose pieces"),
    (["deflection"], False, "other"),
])
def test_theme_groups(themes, mate, want):
    assert LB.theme_group(themes, None, mate) == want


def test_loose_split_moved_into_a_take():
    # White's knight to e5, where the d6 pawn takes it
    fen = "rnbqkb1r/ppp2ppp/3p1n2/8/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 4"
    assert LB.loose_split(fen, "f3e5", "d6e5") == ("a knight or bishop", "moved it into a take")


def test_loose_split_took_away_its_guard():
    # The d3 bishop guards the e4 knight; Ba6 leaves it to the e7 queen
    fen = "4k3/4q3/8/8/4N3/3B4/8/4K3 w - - 0 1"
    assert LB.loose_split(fen, "d3a6", "e7e4") == ("a knight or bishop", "took away its guard")


def test_loose_split_left_it_where_it_was():
    # The c4 knight is already attacked by the b5 pawn; White plays h3
    fen = "4k3/8/8/1p6/2N5/8/7P/4K3 w - - 0 1"
    assert LB.loose_split(fen, "h2h3", "b5c4") == ("a knight or bishop", "left it where it was")


def test_loose_split_opened_a_line():
    # The d3 rook stands between the d8 rook and the d1 rook; Rd3-h3 opens the d-file onto the d1 rook
    fen = "3rk3/8/8/8/8/3R4/8/3RK3 w - - 0 1"
    piece, how = LB.loose_split(fen, "d3h3", "d8d1")
    assert piece == "a rook" and how in ("opened a line to it", "took away its guard")


@pytest.mark.parametrize("fen, want", [
    ("4k3/4p3/8/8/8/8/4P3/4K3 w - - 0 1", "pawns only"),
    ("r3k3/8/8/8/8/8/8/R3K3 w - - 0 1", "rooks"),
    ("4kb2/8/8/8/8/8/8/2N1K3 w - - 0 1", "minor pieces"),
    ("3qk3/8/8/8/8/8/8/3QK3 w - - 0 1", "queens"),
    ("r3kb2/8/8/8/8/8/8/R3K3 w - - 0 1", "rooks and minor pieces"),
    ("3qk3/8/8/8/8/8/8/R3K3 w - - 0 1", "other"),
])
def test_endgame_material(fen, want):
    assert LB.endgame_material(fen) == want


def test_lead_groups():
    assert [LB.lead_group(x) for x in (5, 3, 2, 1, 0, -1)] == ["a piece or more up", "a piece or more up", "a pawn or two up",
                                                              "a pawn or two up", "winning without extra material",
                                                              "winning without extra material"]
    assert [LB.lead_group(x, worse=True) for x in (-4, -3, -2, -1, 0, 2)] == ["a piece or more down", "a piece or more down",
                                                                           "a pawn or two down", "a pawn or two down",
                                                                           "level material or ahead", "level material or ahead"]


def test_since_groups():
    assert [LB.since_group(True, None), LB.since_group(False, 1), LB.since_group(False, 4), LB.since_group(False, 5),
            LB.since_group(False, 8), LB.since_group(False, 9)] == ["in the book", "1-4 moves after the book",
                                                                    "1-4 moves after the book", "5-8 moves after the book",
                                                                    "5-8 moves after the book", "9 or more after the book"]


def test_at_king():
    # a check is at their king
    assert LB.at_king("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8")
    # a second piece brought to the black king's zone (the h5 queen joins the f6 bishop... from 0 to 2)
    assert LB.at_king("6k1/5ppp/8/8/8/8/1B6/3QK3 w - - 0 1", "d1g4")
    # a quiet move far from the king is not
    assert not LB.at_king("6k1/5ppp/8/8/8/8/1B6/3QK3 w - - 0 1", "e1e2")

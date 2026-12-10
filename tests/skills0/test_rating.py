"""SKILLS-0 C (COACH.md "SKILLS-0", S7, S12): the ladder's crossing, the table read backwards, the candidates, the move at their king."""
from __future__ import annotations

import numpy as np
import pytest

from tools.skills0 import rating as RT
from tools.skills0 import rating_pass as RP


def test_crossing_interpolates_between_rungs():
    lad = (-100, 0, 100)
    assert RT.crossing(np.array([0.06, 0.05, 0.04]), 0.045, lad) == pytest.approx(50.0)
    assert RT.crossing(np.array([0.06, 0.05, 0.04]), 0.05, lad) == pytest.approx(0.0)
    assert RT.crossing(np.array([0.06, 0.05, 0.04]), 0.06, lad) is None        # at or below the lowest rung: off the ladder
    assert RT.crossing(np.array([0.06, 0.05, 0.04]), 0.03, lad) is None        # better than the top rung: off the ladder
    assert RT.crossing(np.array([0.06, 0.05, 0.04]), float("nan"), lad) is None


def test_crossing_takes_the_first_from_below():
    lad = (-100, 0, 100, 200)
    assert RT.crossing(np.array([0.06, 0.04, 0.05, 0.03]), 0.045, lad) == pytest.approx(-25.0)


def test_the_table_read_backwards_round_trips():
    from zugzwang.core.explorer import chesscom_to_lichess
    for cc in (500, 640, 800, 1034, 1500, 2200):
        li, where = chesscom_to_lichess(cc, "blitz")
        assert where == "ok"
        back, off = RT.to_chesscom(li)
        assert not off and abs(back - cc) <= 2          # the table's rounding to whole Lichess points


def test_the_table_extended_off_its_ends():
    xs, ys = RT.table_rows()
    below, off = RT.to_chesscom(xs[0] - 65)
    assert off and below < ys[0]
    slope = (ys[1] - ys[0]) / (xs[1] - xs[0])
    assert abs(below - (ys[0] - 65 * slope)) < 1e-9


def test_candidates_cover_each_rung_and_add_his_move_and_the_best():
    rungs = [[["e2e4", 0.6], ["d2d4", 0.38], ["c2c4", 0.01], ["g1f3", 0.01]],
             [["d2d4", 0.9], ["e2e4", 0.08], ["b1c3", 0.02]]]
    got = RP.candidates(rungs, "h2h3", "g1f3")
    assert got == ["e2e4", "d2d4", "h2h3", "g1f3"]          # each rung stops once 0.97 is covered


def test_at_king():
    assert RP.at_king("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8")
    assert RP.at_king("6k1/5ppp/8/8/8/8/1B6/3QK3 w - - 0 1", "d1g4")
    assert not RP.at_king("6k1/5ppp/8/8/8/8/1B6/3QK3 w - - 0 1", "e1e2")


def test_areas_of_a_position():
    base = {"time_low": False, "shot": False, "check": False, "null_drop": 0.0, "phase": "middlegame", "wp_stored": 0.5,
            "at_king": False}
    assert RT.in_area(base, "positional")
    assert RT.in_area({**base, "null_drop": 0.15}, "defending") and not RT.in_area({**base, "null_drop": 0.15}, "positional")
    assert RT.in_area({**base, "check": True, "null_drop": None}, "defending")
    assert RT.in_area({**base, "wp_stored": 0.7}, "converting") and not RT.in_area({**base, "wp_stored": 0.7}, "positional")
    assert RT.in_area({**base, "wp_stored": 0.29}, "worse")
    assert RT.in_area({**base, "phase": "endgame"}, "endgames") and not RT.in_area({**base, "phase": "endgame"}, "positional")

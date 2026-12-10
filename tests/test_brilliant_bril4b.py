"""BRIL-4B B (owner, 2026-12-09; BRILLIANT.md "BRIL-4B", Q2-Q5): rule 1 `BRILLIANT_MATE_IS_THE_MOVE` (the played move's own
stored line is the only forced mate: neither "no forced mate already" nor the ceiling applies) and rule 2
`BRILLIANT_CEILING_WITHOUT_MOVE` (the ceiling on the best other stored line), both on since version 15 (SHIP-1 B). The named case, 19. Bd6, keyed in the
private record (BRILLIANT.md "BRIL-4"), from its stored depth-14 lines (FEN + move); the other rows are built from it."""
from dataclasses import replace

import chess
import pytest

from zugzwang import config as C
from zugzwang.core.classification import CLASSIFIER_VERSION
from zugzwang.core import labelling as L
from zugzwang.core import move_labels as ML
from zugzwang.core.database import MoveAnalysis

# 19. Bd6: the bishop is offered on d6; 19...Qxd6 20.Qf7# (the queen on e7 pinned to the king on f8).
BD6_FEN = "r4k1r/pp2q1p1/n1p1BbQp/8/3P1B2/2P5/PP3PPP/R3R1K1 w - - 11 19"
OWN = {"cp": None, "mate": 2, "uci": ["f4d6", "e7d6", "g6f7"], "san": ["Bd6", "Qxd6", "Qf7#"]}
BB3 = {"cp": 1153, "mate": None, "uci": ["e6b3", "h8h7", "g6h7", "e7e1", "a1e1", "f6e5", "h7f5", "f8e7", "f5e5", "e7d7",
                                         "b3e6", "d7e7", "e5g7", "e7e8"], "san": []}
BC4 = {"cp": 945, "mate": None, "uci": ["e6c4", "b7b5", "e1e7", "f8e7", "g6e4", "e7d8", "e4c6", "b5c4", "c6a8", "d8d7",
                                        "a8b7", "d7d8", "a1e1", "f6d4", "b7d5", "d8c8"], "san": []}
RATING = 1042          # the mover's, as stored (BR-A/C's curve: 0.90 is +7.26 there)
# the position after 19. Bd6 (Black to move: every line mates next move) and after 19...Qxd6 (White mates in one)
AFTER_BD6 = [{"cp": None, "mate": -1, "uci": ["c6c5", "g6f7"], "san": []},
             {"cp": None, "mate": -1, "uci": ["h6h5", "g6f7"], "san": []},
             {"cp": None, "mate": -1, "uci": ["b7b6", "g6f7"], "san": []}]
AFTER_QXD6 = [{"cp": None, "mate": 1, "uci": ["g6f7"], "san": []}]


def _row(lines=(OWN, BB3, BC4), before=(None, 2), after=(None, 1)):
    lines = [dict(ln) for ln in lines]
    top = lines[0]
    sec = lines[1] if len(lines) > 1 else None
    return MoveAnalysis(ply=36, fen_before=BD6_FEN, played_uci="f4d6", best_uci=top["uci"][0], pv_uci=" ".join(top["uci"]),
                        score_before_cp=before[0], score_before_mate=before[1], score_after_cp=after[0],
                        score_after_mate=after[1], second_best_uci=sec["uci"][0] if sec else None,
                        second_best_cp=sec["cp"] if sec else None, second_best_mate=sec["mate"] if sec else None,
                        classification="", is_book=False, lines=lines)


def _path(ma):
    return L.brilliant_path(ma, (ma.score_after_cp, ma.score_after_mate), rating=RATING)


@pytest.fixture
def switches(monkeypatch):
    def set_(one: bool, two: bool):
        monkeypatch.setattr(C, "BRILLIANT_MATE_IS_THE_MOVE", one)
        monkeypatch.setattr(C, "BRILLIANT_CEILING_WITHOUT_MOVE", two)
    return set_


def test_both_switches_ship_on_in_version_15():
    # SHIP-1 B (owner's read 2026-12-10: rule 1 18 of 18, rule 2 7 of 8; BRILLIANT.md "SHIP-1")
    assert C.BRILLIANT_MATE_IS_THE_MOVE is True
    assert C.BRILLIANT_CEILING_WITHOUT_MOVE is True
    assert CLASSIFIER_VERSION == 15


def test_bd6_the_sacrifice_part_is_met_on_the_board():
    board = chess.Board(BD6_FEN)
    move = chess.Move.from_uci("f4d6")
    assert L.net_on_landing(board, move) < 0 and L.offers_a_piece(board, move)
    assert not L.immune_behind_a_pin(board, move)


@pytest.mark.parametrize("one,two,want", [
    (False, False, None),          # today: the mate gate (Bd6 is mate in 2)
    (True, False, "landing"),      # rule 1: the move's own line is the only mate
    (False, True, None),           # rule 2 alone: the mate gate still blocks (and 19.Bb3 +11.53 is above 0.90)
    (True, True, "landing"),       # both: rule 1 first
])
def test_bd6_under_each_switch(switches, one, two, want):
    switches(one, two)
    assert _path(_row()) == want


def test_rule_2_reads_the_best_other_line_not_the_move(switches):
    """Without the move White is still won (19.Bb3 +11.53, above 0.90 on the mover's curve), so rule 2 blocks it."""
    switches(False, True)
    assert L.ceiling_score(_row()) == (1153, None)
    assert L.bound_win_prob(1153, None, RATING) > C.BRILLIANT_MAX_WP_BEFORE


def test_a_sacrifice_in_a_position_won_without_it_is_not_brilliant_under_2(switches):
    """The same sacrifice scored as a big material win, not a mate (so the mate gate is out of the way): today the ceiling
    reads its own +13 and blocks; under rule 2 it reads 19.Bb3 +11.53, still above 0.90: won without it, not brilliant."""
    own = dict(OWN, cp=1300, mate=None)
    ma = _row((own, BB3, BC4), before=(1300, None), after=(1300, None))
    switches(False, False)
    assert _path(ma) is None
    switches(False, True)
    assert _path(ma) is None
    # the same move where the position without it is only a little better: rule 2 lets it through, today does not
    level = dict(BB3, cp=150)
    ma = _row((own, level, BC4), before=(1300, None), after=(1300, None))
    switches(False, False)
    assert _path(ma) is None
    switches(False, True)
    assert L.ceiling_score(ma) == (150, None)
    assert _path(ma) == "landing"


def test_one_stored_line_is_todays_rule(switches):
    ma = _row((OWN,))
    for one, two in ((True, False), (False, True), (True, True)):
        switches(one, two)
        assert not L.mate_is_the_move(ma)
        assert L.ceiling_score(ma) == (None, 2)          # the before-score
        assert _path(ma) is None                         # the mate gate, as today
    own = dict(OWN, cp=1300, mate=None)
    ma = _row((own,), before=(1300, None), after=(1300, None))
    switches(True, True)
    assert L.ceiling_score(ma) == (1300, None)
    assert _path(ma) is None                             # the ceiling on the before-score, as today


def test_a_mate_another_stored_line_also_gives_is_not_rule_1(switches):
    other_mate = dict(BB3, cp=None, mate=3)
    ma = _row((OWN, other_mate, BC4))
    switches(True, False)
    assert not L.mate_is_the_move(ma)
    assert _path(ma) is None
    switches(True, True)
    assert _path(ma) is None                             # the mate gate, and the other line's mate above the ceiling


def test_rule_1_needs_the_moves_own_line_to_mate(switches):
    """A mate in the before-score that is not the played move's line: the played move is not on a stored line at all."""
    switches(True, False)
    ma = _row((OWN, BB3, BC4))
    assert L.mate_is_the_move(ma)
    assert not L.mate_is_the_move(replace(ma, played_uci="e6b3"))       # the move's own line is +11.53, not a mate


def test_the_floor_is_unchanged(switches):
    """Rule 2 moves only the ceiling: a position under 0.30 before the move is still not brilliant."""
    own = dict(OWN, cp=-400, mate=None)
    ma = _row((own, dict(BB3, cp=-900), dict(BC4, cp=-950)), before=(-400, None), after=(-400, None))
    switches(True, True)
    assert L.bound_win_prob(-400, None, RATING) < C.BRILLIANT_MIN_WP_BEFORE
    assert _path(ma) is None


def _label_line():
    """As Analysis and a dragged move label a line (ANALYSIS-2 C, `move_labels.label_line`): the same `label_ply`."""
    moves = ["f4d6", "e7d6", "g6f7"]
    searches = {0: [OWN, BB3, BC4], 1: AFTER_BD6, 2: AFTER_QXD6}

    def before(j, _fen):
        return ML.before_from_lines(searches[j]) if j in searches else None
    return ML.label_line(BD6_FEN, moves, 0, before, ratings=(RATING, None))


def test_the_same_in_analysis_and_on_dragged_moves(switches):
    switches(False, False)
    assert _label_line()[0].label == "best"
    switches(True, False)
    assert _label_line()[0].label == "brilliant"


def test_label_ply_gives_brilliant_under_rule_1(switches):
    plies = [_row(),
             ML.row(37, "r4k1r/pp2q1p1/n1pBBbQp/8/3P4/2P5/PP3PPP/R3R1K1 b - - 12 19", "e7d6",
                    ML.before_from_lines(AFTER_BD6), False)]
    switches(False, False)
    assert L.label_ply(plies, 0, AFTER_QXD6, ratings=(RATING, None)).classification == "best"
    switches(True, False)
    assert L.label_ply(plies, 0, AFTER_QXD6, ratings=(RATING, None)).classification == "brilliant"


def test_version_15_ships_both_rules_and_bd6_is_brilliant():
    """SHIP-1 B (R4): with the config as shipped (no switch touched), 19. Bd6 is brilliant through label_ply and in Analysis's
    line, and the catch-up's key moves with the version, so every run is read once more under 15"""
    from zugzwang.core.brilliant_backfill import backfill_key
    assert C.BRILLIANT_MATE_IS_THE_MOVE and C.BRILLIANT_CEILING_WITHOUT_MOVE
    plies = [_row(),
             ML.row(37, "r4k1r/pp2q1p1/n1pBBbQp/8/3P4/2P5/PP3PPP/R3R1K1 b - - 12 19", "e7d6",
                    ML.before_from_lines(AFTER_BD6), False)]
    assert L.label_ply(plies, 0, AFTER_QXD6, ratings=(RATING, None)).classification == "brilliant"
    assert _label_line()[0].label == "brilliant"
    assert backfill_key() == f"{CLASSIFIER_VERSION}.1" == "15.1"

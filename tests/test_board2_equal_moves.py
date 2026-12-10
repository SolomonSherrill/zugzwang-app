"""BOARD-2 E2 (CLASSIFICATION.md "BOARD-2 E2"; the owner's report 2026-11-29 20:28: "one mate in 2 move is given best while
another is excellent"): version 13, a move scored exactly as the engine's first line in the same search is "best"; a tie
gives no "great"; no tolerance, and never across the before and after searches. Constructed rows only."""
from zugzwang.core import labelling
from zugzwang.core.classification import CLASSIFIER_VERSION, classify
from zugzwang.core.database import MoveAnalysis


def _row(played, lines, best=None):
    return MoveAnalysis(ply=0, fen_before="6k1/5ppp/8/8/8/8/5PPP/3RR1K1 w - - 0 1", played_uci=played,
                        best_uci=best or lines[0]["uci"][0], pv_uci="", score_before_cp=lines[0].get("cp"),
                        score_before_mate=lines[0].get("mate"), score_after_cp=None, score_after_mate=None,
                        second_best_uci=lines[1]["uci"][0] if len(lines) > 1 else None,
                        second_best_cp=lines[1].get("cp") if len(lines) > 1 else None,
                        second_best_mate=lines[1].get("mate") if len(lines) > 1 else None,
                        classification=None, is_book=False, lines=lines)


def test_version_13_then_14_then_15():
    # 13: BOARD-2 E2; 14: ANALYSIS-2 E, BR-H on (owner's read, 2026-11-30); 15: SHIP-1 B, BRIL-4B's rules on (2026-12-10)
    assert CLASSIFIER_VERSION == 15


def test_a_second_mate_in_the_same_number_ties_the_first():
    ma = _row("e1e8", [{"cp": None, "mate": 2, "uci": ["d1d8"]}, {"cp": None, "mate": 2, "uci": ["e1e8"]},
                       {"cp": 120, "mate": None, "uci": ["g1f1"]}])
    assert labelling.ties_best(ma)
    # a longer mate is not a tie
    assert not labelling.ties_best(_row("e1e8", [{"cp": None, "mate": 2, "uci": ["d1d8"]}, {"cp": None, "mate": 3, "uci": ["e1e8"]}]))


def test_the_same_centipawns_tie_and_one_less_does_not():
    assert labelling.ties_best(_row("e1e2", [{"cp": 35, "mate": None, "uci": ["d1d2"]}, {"cp": 35, "mate": None, "uci": ["e1e2"]}]))
    assert not labelling.ties_best(_row("e1e2", [{"cp": 35, "mate": None, "uci": ["d1d2"]}, {"cp": 34, "mate": None, "uci": ["e1e2"]}]))
    # a move in no stored line, or the engine's own move, is not a tie
    assert not labelling.ties_best(_row("g1f1", [{"cp": 35, "mate": None, "uci": ["d1d2"]}, {"cp": 35, "mate": None, "uci": ["e1e2"]}]))
    assert not labelling.ties_best(_row("d1d2", [{"cp": 35, "mate": None, "uci": ["d1d2"]}, {"cp": 35, "mate": None, "uci": ["e1e2"]}]))


def _classify(ties, after_cp=35, **kw):
    base = dict(played_uci="e1e2", best_uci="d1d2", score_before_cp=35, score_before_mate=None, score_after_cp=after_cp,
                score_after_mate=None, second_best_uci="e1e2", second_best_cp=35, second_best_mate=None, is_book=False,
                great_eligible=True, ties_best=ties)
    base.update(kw)
    return classify(**base)


def test_a_tie_is_best_where_it_was_excellent():
    # the after-search (a different root) reads 30: within WPL_EXCELLENT, "excellent" without the tie
    assert _classify(False, after_cp=30) == "excellent"
    assert _classify(True, after_cp=30) == "best"


def test_a_tie_is_never_great():
    # the engine's own move with a big gap to line 2 is great; a tie has no gap and is "best"
    assert classify(played_uci="d1d2", best_uci="d1d2", score_before_cp=300, score_before_mate=None, score_after_cp=300,
                    score_after_mate=None, second_best_uci="e1e2", second_best_cp=-200, second_best_mate=None,
                    is_book=False, great_eligible=True) == "great"
    assert _classify(True, score_before_cp=300, after_cp=300, second_best_cp=300) == "best"


def test_no_tolerance_across_the_two_searches():
    # without a tie, an after-score that costs more than the ladder's steps stays priced by the ladder
    assert _classify(False, after_cp=-200) not in ("best", "excellent")
    # the tie is the same search's equality: the ladder never makes a tie of near scores
    assert _classify(False, after_cp=35) == "excellent"

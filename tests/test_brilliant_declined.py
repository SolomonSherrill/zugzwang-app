"""FIX-B11 C: BR-H, a sacrifice the opponent should decline (owner, 2026-11-29 23:48; BRILLIANT.md "FIX-B11 — BR-H").
Constructed positions (FEN + move) and the named case's depth-18 row (BRILLIANT.md "BOARD-2 as built, part E": 17. Bxh6,
keyed in the private record), the capture searches stubbed: the rule's gates, not the engine."""
import json
from dataclasses import replace

import chess
import pytest

from zugzwang import config as C
from zugzwang.core import labelling as L
from zugzwang.core.database import MoveAnalysis

# 17. Bxh6 at depth 18 (BOARD-2 E3's trace): Black's best reply declines (17...Kf8 18.Bg5)
BXH6_FEN = "r1b1r1k1/ppp2pp1/4p2p/3qP3/2nP4/2P1BN2/P4PPP/R1Q1R1K1 w - - 4 17"
BXH6_PV = "e3h6 g8f8 h6g5 c8d7 c1f4 d7c6 f4h4 f8g8 h4g3 g8f8 g5h4 a7a5 f3g5 f7f6 e5f6 g7f6 g5e4 f8f7 h4f6 e8g8"


def _row(fen=BXH6_FEN, move="e3h6", pv=BXH6_PV, before=402, after=427, lines=None, **kw):
    lines = lines or [{"cp": before, "mate": None, "uci": pv.split(), "san": []},
                      {"cp": 155, "mate": None, "uci": ["e3f4"], "san": []},
                      {"cp": 106, "mate": None, "uci": ["h2h3"], "san": []}]
    return MoveAnalysis(ply=32, fen_before=fen, played_uci=move, best_uci=pv.split()[0], pv_uci=pv,
                        score_before_cp=before, score_before_mate=None, score_after_cp=after, score_after_mate=None,
                        second_best_uci=lines[1]["uci"][0], second_best_cp=lines[1]["cp"], second_best_mate=None,
                        classification="", is_book=False, lines=lines, **kw)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(C, "BRILLIANT_DECLINED", True)


def _path(ma, results, verify=(430, None), asked=None):
    def declined(m, caps):
        if asked is not None:
            asked.append(caps)
        return results
    return L.brilliant_path(ma, (ma.score_after_cp, ma.score_after_mate), verify=lambda m: verify, declined=declined)


def test_the_named_case_is_a_candidate_and_only_its_capture_is_searched(on):
    ma = _row()
    board = chess.Board(BXH6_FEN)
    move = chess.Move.from_uci("e3h6")
    assert L.net_on_landing(board, move) < 0 and L.offers_a_piece(board, move)      # B3: a piece offered
    assert not L.immune_behind_a_pin(board, move)
    assert L.declines(ma.pv_uci.split(), move)                                       # 17...Kf8 declines
    assert not L.down_along_line(BXH6_FEN, ma.pv_uci.split())                        # so BR-F's check (1) fails
    assert L.declined_candidate(ma, ma.pv_uci.split(), (427, None))
    asked = []
    assert _path(ma, {"g7h6": [600, None, []]}, asked=asked) == "declined"
    assert asked == [["g7h6"]]


def test_switch_off_nothing_is_asked_and_nothing_changes(monkeypatch):
    monkeypatch.setattr(C, "BRILLIANT_DECLINED", False)
    asked = []
    assert _path(_row(), {"g7h6": [600, None, []]}, asked=asked) is None
    assert asked == []


def test_taking_must_leave_the_mover_at_least_the_stored_after_score(on):
    assert _path(_row(), {"g7h6": [427, None, []]}) == "declined"                   # equal is enough
    assert _path(_row(), {"g7h6": [426, None, []]}) is None                         # a centipawn short
    assert _path(_row(), {"g7h6": [None, 5, []]}) == "declined"                     # taking gets mated
    assert _path(_row(), {"g7h6": [None, -3, []]}) is None                          # taking mates the mover


def test_never_inferred_without_a_search_of_every_capture(on):
    assert _path(_row(), None) is None
    assert _path(_row(), {}) is None
    assert _path(_row(), {"g7h6": [None, None, []]}) is None                        # a search with no score


def test_the_eval_must_hold_as_br_f_check_2(on):
    assert _path(_row(), {"g7h6": [600, None, []]}, verify=(-200, None)) is None    # the depth-22 eval does not hold
    assert _path(_row(), {"g7h6": [600, None, []]}, verify=None) is None            # no verification: not proven


def test_a_line_that_takes_the_piece_is_not_br_h(on):
    pv = "e3h6 g7h6 c1h6 d5e5"                                                        # the reply takes on h6
    ma = _row(pv=pv, lines=[{"cp": 402, "mate": None, "uci": pv.split(), "san": []},
                            {"cp": 155, "mate": None, "uci": ["e3f4"], "san": []}])
    assert not L.declines(pv.split(), chess.Move.from_uci("e3h6"))
    assert _path(ma, {"g7h6": [900, None, []]}) != "declined"                       # BR-F's question, not BR-H's


def test_every_gate_of_a_brilliant_still_applies(on):
    res = {"g7h6": [900, None, []]}
    assert _path(_row(before=1200, after=1210), res) is None                        # B1's bound: above 0.90
    assert _path(_row(before=402, after=200), res) is None                          # X1c: the move costs > 0.02
    assert _path(_row(), res, verify=(430, None)) == "declined"


def test_failure_shape_and_already_lost_exclude(on, monkeypatch):
    res = {"g7h6": [900, None, []]}
    monkeypatch.setattr(L, "failure_shape", lambda b, m: "queen")
    assert _path(_row(), res) is None
    monkeypatch.setattr(L, "failure_shape", lambda b, m: None)
    monkeypatch.setattr(L, "already_lost", lambda b, m: "trapped")                  # T1 lives inside already_lost
    assert _path(_row(), res) is None


def test_a_piece_nobody_can_take_is_b4s_not_br_hs(on):
    fen = "6k1/5ppp/8/8/8/8/5PPP/3Q2K1 w - - 0 1"                                   # Qd8+: nothing can take on d8
    assert not L.offered_captures(chess.Board(fen), chess.Move.from_uci("d1d8"))


def test_a_relabel_reads_the_stored_searches_and_never_searches(on):
    ma = _row(verify_cp=430, verify_mate=None, verify_depth=22,
              declined_json=json.dumps({"g7h6": [600, None, ["d5e5"]]}))
    plies = [ma, replace(ma, ply=33, fen_before=BXH6_FEN.replace(" w ", " b "), played_uci="g8f8",
                         score_before_cp=-427, score_after_cp=None)]
    got = L.label_ply(plies, 0, [{"cp": -427, "mate": None, "uci": ["g8f8"], "san": []}])
    assert got.classification == "brilliant"
    plain = replace(ma, declined_json=None)
    assert L.label_ply([plain, plies[1]], 0, None).classification != "brilliant"


def test_stored_declined_and_score_key():
    assert L.stored_declined(_row()) is None
    assert L.stored_declined(_row(declined_json='{"g7h6": [1, null, []]}')) == {"g7h6": [1, None, []]}
    assert L.score_key(None, 1) > L.score_key(None, 3) > L.score_key(5000, None) > L.score_key(-5000, None)
    assert L.score_key(-5000, None) > L.score_key(None, -3) > L.score_key(None, -1) > L.score_key(None, 0)


# ── check-C round 1: each gate on a constructed position (FEN + move), the searches stubbed ──

def _offer(fen, move, pv, before=300, after=300):
    return _row(fen=fen, move=move, pv=pv, before=before, after=after,
                lines=[{"cp": before, "mate": None, "uci": pv.split(), "san": []},
                       {"cp": before - 200, "mate": None, "uci": ["e1e2"], "san": []}])


def test_b3_a_pawn_offered_is_not_a_sacrifice(on):
    fen = "4k3/8/8/3p4/8/8/4P3/4K3 w - - 0 1"                                       # e4 offers the pawn to ...dxe4
    board, move = chess.Board(fen), chess.Move.from_uci("e2e4")
    assert L.net_on_landing(board, move) < 0 and not L.offers_a_piece(board, move)
    asked = []
    assert _path(_offer(fen, "e2e4", "e2e4 e8e7"), {"d5e4": [900, None, []]}, asked=asked) is None
    assert asked == []


def test_x1a_a_piece_immune_behind_a_pin(on):
    fen = "3qk3/3n4/8/8/8/2B5/8/3RK3 w - - 0 1"                                      # ...Nxe5 would leave Qd8 to Rd1
    board, move = chess.Board(fen), chess.Move.from_uci("c3e5")
    assert L.net_on_landing(board, move) < 0 and L.immune_behind_a_pin(board, move)
    asked = []
    assert _path(_offer(fen, "c3e5", "c3e5 e8f7"), {"d7e5": [900, None, []]}, asked=asked) is None
    assert asked == []


def test_failure_shape_a_queen_offered(on):
    fen = "4k3/8/5p2/8/3Q4/8/8/4K3 w - - 0 1"                                       # Qe5+ offers the queen to ...fxe5
    board, move = chess.Board(fen), chess.Move.from_uci("d4e5")
    assert L.failure_shape(board, move) == "queen" and L.offered_captures(board, move)
    asked = []
    assert _path(_offer(fen, "d4e5", "d4e5 e8d7"), {"f6e5": [900, None, []]}, asked=asked) is None
    assert asked == []


def test_already_lost_a_trapped_knight(on):
    fen = "N6r/p2k4/1p6/8/8/8/7q/K6Q w - - 0 1"                                    # Na8, attacked by Rh8, has no safe square
    board, move = chess.Board(fen), chess.Move.from_uci("a8b6")
    assert L.already_lost(board, move) == "trapped" and L.failure_shape(board, move) is None
    assert L.net_on_landing(board, move) < 0 and L.offered_captures(board, move)
    asked = []
    assert _path(_offer(fen, "a8b6", "a8b6 d7c6"), {"a7b6": [900, None, []]}, asked=asked) is None
    assert asked == []


def test_b1_and_x1b_the_bounds_and_the_rating_curve(on):
    res = {"g7h6": [2000, None, []]}
    ma = _row(before=800, after=800)
    assert _path(ma, res) is None                                                   # 0.95 by the Lichess curve: above 0.90
    got = L.brilliant_path(ma, (800, None), rating=400, verify=lambda m: (800, None), declined=lambda m, c: res)
    assert got == "declined"                                                        # BR-A/C: a 400 reads +8 as 0.88
    assert _path(_row(before=-600, after=-600), {"g7h6": [-100, None, []]}, verify=(-600, None)) is None   # X1b


def test_b2_br_d_not_forced(on, monkeypatch):
    res = {"g7h6": [600, None, []]}
    assert chess.Board(BXH6_FEN).legal_moves.count() == 25
    monkeypatch.setattr(C, "BRILLIANT_MIN_LEGAL", 26)
    assert _path(_row(), res) is None
    monkeypatch.setattr(C, "BRILLIANT_MIN_LEGAL", 25)
    assert _path(_row(), res) == "declined"


def test_d2_capturing_the_forker(on, monkeypatch):
    monkeypatch.setattr(L, "captures_the_forker", lambda b, m: True)                # D2's own cases: test_brilliant.py
    assert _path(_row(), {"g7h6": [600, None, []]}) is None


def test_b4_and_br_f_answer_first(on, monkeypatch):
    asked = []
    # BR-F: the depth-14 line goes on 18. Bxg7+ and is a piece down 5 plies in: "eval", BR-H never asked
    pv14 = "e3h6 g8f8 h6g7 f8g7 c1g5 g7f8 g5h4 e8d8 f3g5 f8e8 g5e4 d5a5 h4h8 e8e7 h8f6 e7e8 e4g5"
    ma14 = _row(pv=pv14, before=343, after=338,
                lines=[{"cp": 343, "mate": None, "uci": pv14.split(), "san": []},
                       {"cp": 145, "mate": None, "uci": ["e3f4"], "san": []},
                       {"cp": 136, "mate": None, "uci": ["h2h3"], "san": []}])
    assert _path(ma14, {"g7h6": [900, None, []]}, verify=(390, None), asked=asked) == "eval"
    assert asked == []
    # B4b proving the line: "landing", BR-H never asked
    monkeypatch.setattr(L, "taking_it_fails_in_line", lambda ma: True)
    assert _path(_row(), {"g7h6": [900, None, []]}, asked=asked) == "landing"
    assert asked == []


def test_the_hand_relabel_reads_the_stored_searches():
    """check-C round 1: review/baselines/cls_v3_relabel.py (the owner's relabel procedure) reads `declined_json` as every
    relabel does. Private tree only (review/ is not published)."""
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "review" / "baselines" / "cls_v3_relabel.py"
    if not p.exists():
        pytest.skip("review/ is not in the public tree")
    spec = importlib.util.spec_from_file_location("cls_v3_relabel", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.COLS.endswith("declined_json, deep_json")
    row = (1, 1, 32, BXH6_FEN, "e3h6", "e3h6", BXH6_PV, 402, None, 427, None, "e3f4", 155, None, "great", 0, None,
           None, None, None, 390, None, 22, '{"g7h6": [861, null, []]}')
    assert mod.to_ma(row).declined_json == '{"g7h6": [861, null, []]}'

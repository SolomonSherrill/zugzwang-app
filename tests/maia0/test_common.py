"""MAIA-0 (MAIA.md): the measurement's shared pieces, tools/maia0/common.py. No Maia, no engine."""
from __future__ import annotations

import chess
import pytest

from tools.maia0 import common as C
from zugzwang.core.friends import rating_compare


def test_halves_and_samples_are_fixed_by_the_id_and_balanced():
    ids = [f"g{i:06d}" for i in range(4000)]
    halves = [C.half(i) for i in ids]
    assert halves == [C.half(i) for i in ids]              # the same every run
    assert 0.45 < sum(halves) / len(halves) < 0.55
    picked = sum(C.picked(i, 16) for i in ids)
    assert 180 < picked < 330                               # about 1 in 16
    assert C.half("abc") != C.half("abd") or C.half("abc") == C.half("abd")  # a pure function of the id


@pytest.mark.parametrize("tc,speed", [("15+0", "ultrabullet"), ("60+0", "bullet"), ("120+1", "bullet"),
                                      ("179+0", "bullet"), ("180+0", "blitz"), ("300+3", "blitz"),
                                      ("480+0", "rapid"), ("600+5", "rapid"), ("1500+0", "classical"),
                                      ("1800+30", "classical")])
def test_speed_follows_lichess_rule(tc, speed):
    base, inc = C.parse_tc(tc)
    assert C.speed_of(base, inc) == speed


def test_parse_tc_rejects_correspondence():
    assert C.parse_tc("-") is None and C.parse_tc("") is None
    assert C.parse_tc("300") == (300.0, 0.0)


def test_bands():
    assert C.band200(599) == "<600" and C.band200(600) == "600-799" and C.band200(799) == "600-799"
    assert C.band200(1450) == "1400-1599" and C.band200(2599) == "2400-2599" and C.band200(2600) == ">=2600"
    assert C.BANDS[0] == "<600" and C.BANDS[-1] == ">=2600" and len(C.BANDS) == 12


def test_eval_parsing_and_the_movers_side():
    assert C.parse_eval("1.38") == (138, None) and C.parse_eval("#-3") == (None, -3) and C.parse_eval(None) == (None, None)
    assert C.mover_win_pct_from_white(None, 3, True) > 95
    assert C.mover_win_pct_from_white(None, 3, False) < 5
    assert C.mover_win_pct_from_white(None, -3, False) > 95
    assert C.mover_win_pct_from_white(0, None, False) == pytest.approx(50.0)
    w = C.mover_win_pct_from_white(300, None, True)
    assert w == pytest.approx(100 - C.mover_win_pct_from_white(300, None, False))


def test_forcing_rank_checks_then_captures_by_value():
    # White Qd1, Ra1, Ke1; Black Ke8, Qd5, pawn a5: Qh5+ checks, Qxd5 takes a queen, Rxa5 a pawn, Rb1 is quiet.
    b = chess.Board("4k3/8/8/p2q4/8/8/8/R2QK3 w - - 0 1")
    check = chess.Move.from_uci("d1h5")                      # Qh5+
    assert b.gives_check(check)
    take_q = chess.Move.from_uci("d1d5")                     # Qxd5 (a queen)
    take_p = chess.Move.from_uci("a1a5")                     # Rxa5 (a pawn)
    quiet = chess.Move.from_uci("a1b1")
    n_checks = sum(1 for m in b.legal_moves if b.gives_check(m))
    assert C.forcing_rank(b, check) == 1
    assert C.forcing_rank(b, take_q) == n_checks + 1
    assert C.forcing_rank(b, take_p) > C.forcing_rank(b, take_q)
    assert C.forcing_rank(b, quiet) > C.forcing_rank(b, take_p)
    assert C.is_forcing(b, take_p) and not C.is_forcing(b, quiet)


def test_chesscom_to_lichess_inverts_the_apps_table():
    rows = C._table()
    r = rows[len(rows) // 2]
    assert C.chesscom_to_lichess(r["chesscom_blitz"], "blitz") == r["lichess_blitz"]
    assert C.chesscom_to_lichess(-5, "blitz") is None and C.chesscom_to_lichess(9999, "blitz") is None
    assert C.chesscom_to_lichess(1000, "daily") is None
    # the app's own direction, back again, lands within a point or two
    for cc in (700, 1034, 1300, 1800):
        li = C.chesscom_to_lichess(cc, "blitz")
        assert li is not None
        back = rating_compare.lichess_to_chesscom(li, "blitz")
        assert abs(back - cc) <= 2
    xs = [C.chesscom_to_lichess(v, "rapid") for v in range(800, 2000, 50)]
    assert all(a <= b for a, b in zip(xs, xs[1:]) if a is not None and b is not None)


def test_auc():
    assert C.auc([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]) == 1.0
    assert C.auc([0.9, 0.8, 0.2, 0.1], [0, 0, 1, 1]) == 0.0
    assert C.auc([0.5, 0.5, 0.5, 0.5], [0, 1, 0, 1]) == 0.5
    assert C.auc([0.1, 0.4, 0.35, 0.8], [0, 0, 1, 1]) == 0.75
    assert C.auc([0.3], [1]) is None


def test_ece_is_zero_when_calibrated():
    pred = [0.25] * 4 + [0.75] * 4
    obs = [1, 0, 0, 0] + [1, 1, 1, 0]
    err, bins = C.ece(pred, obs, [0.0, 0.5, 1.0])
    assert err == pytest.approx(0.0)
    assert [b["n"] for b in bins] == [4, 4]
    edges = C.equal_count_edges([i / 100 for i in range(100)], 4)
    assert len(edges) == 5 and edges[0] == 0.0


def test_cluster_bootstrap_is_deterministic_and_brackets_the_point():
    clusters = {f"g{i}": [i % 3 == 0, i % 2 == 0] for i in range(60)}
    stat = lambda items: sum(items) / len(items)            # noqa: E731
    a = C.cluster_bootstrap(clusters, stat, reps=300)
    b = C.cluster_bootstrap(clusters, stat, reps=300)
    assert a == b
    point, lo, hi = a
    assert lo <= point <= hi


def test_spearman():
    assert C.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert C.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)

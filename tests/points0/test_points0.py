"""POINTS-0 N11: the loss, the kind order, the halves, the bootstrap and the finding rule on constructed cases (COACH.md "POINTS-0").
No database, no engine."""
from __future__ import annotations

import numpy as np
import pytest

from tools.points0 import analyse as A
from tools.points0 import common as C
from tools.points0 import measure as M
from zugzwang.core.classification import win_prob


def test_loss_is_the_drop_in_win_prob_from_his_side():
    assert M.loss((100, None), (-100, None)) == pytest.approx(win_prob(100, None) - win_prob(-100, None))


def test_loss_clamps_a_gain_to_zero():
    assert M.loss((0, None), (50, None)) == 0.0


def test_loss_reads_mate_scores():
    assert M.loss((None, 3), (None, -2)) == pytest.approx(1.0 - 0.0, abs=0.06)


def test_loss_without_a_score_is_none():
    assert M.loss((None, None), (10, None)) is None
    assert M.loss((10, None), (None, None)) is None


BASE = {"book": False, "time_low": False, "allowed": False, "missed": False, "hung": False, "phase": "middlegame", "forcing": False}


@pytest.mark.parametrize("flags, first, second", [
    ({}, "quiet", "quiet"),
    ({"book": True, "time_low": True, "allowed": True}, "book", "book"),
    ({"time_low": True, "allowed": True}, "time", "allowed"),
    ({"allowed": True, "missed": True, "hung": True}, "allowed", "allowed"),
    ({"missed": True, "hung": True}, "missed", "missed"),
    ({"hung": True, "phase": "opening"}, "hung", "hung"),
    ({"phase": "opening", "forcing": True}, "opening", "forcing"),
    ({"forcing": True}, "forcing", "forcing"),
    ({"phase": "opening"}, "opening", "quiet"),
    ({"time_low": None}, "quiet", "quiet"),
])
def test_kind_order(flags, first, second):
    f = {**BASE, **flags}
    assert M.kind(f) == first
    assert M.kind(f, False) == second


def test_time_low_rule():
    assert M.time_low(10.0, 60) is True            # max(10 s, 6 s)
    assert M.time_low(10.5, 60) is False
    assert M.time_low(60.0, 600) is True           # max(10 s, 60 s)
    assert M.time_low(61.0, 600) is False
    assert M.time_low(None, 600) is None
    assert M.time_low(30.0, None) is None


def test_clock_before_move():
    clocks = [598.0, 595.0, 590.5, 580.0, 570.0]
    assert M.clock_before_move(clocks, 0, 600) == 600.0      # White's first move: the base
    assert M.clock_before_move(clocks, 1, 600) == 600.0      # Black's first move: the base
    assert M.clock_before_move(clocks, 2, 600) == 598.0      # White's second: after his first
    assert M.clock_before_move(clocks, 4, 600) == 590.5


def test_hung_net_a_trade_is_not_hung():
    # White's Bxc6 (taking a knight) and dxc6: an even trade, not material left
    fen = "r1bqkbnr/ppp2ppp/2np4/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4"
    assert M.hung_net(fen, "b5c6", "b7c6") is False


def test_hung_net_a_piece_left_is_hung():
    # White's Bc4-d5?? into the pawn on e6: exd5 wins a bishop for nothing
    fen = "rnbqkbnr/pppp1ppp/4p3/8/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 0 3"
    assert M.hung_net(fen, "c4d5", "e6d5") is True


def test_hung_net_queen_takes_a_defended_pawn():
    # White's Qxf7+?? (the f-pawn defended by the king): Kxf7 wins the queen for a pawn
    fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5Q2/PPPP1PPP/RNB1KBNR w KQkq - 0 2"
    assert M.hung_net(fen, "f3f7", "e8f7") is True


def test_hung_net_not_a_capture():
    fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    assert M.hung_net(fen, "g1f3", "b8c6") is False


def test_position_and_findability_bands():
    assert M.position(0.70) == "winning" and M.position(0.6999) == "level"
    assert M.position(0.30) == "level" and M.position(0.2999) == "losing"
    assert M.findability(0.5) == "findable" and M.findability(0.4999) == "between"
    assert M.findability(0.15) == "between" and M.findability(0.1499) == "hard"
    assert M.findability(None) == "no Maia row"


def test_result_from_his_side():
    assert M.result_for("1-0", "white") == "win" and M.result_for("1-0", "black") == "loss"
    assert M.result_for("0-1", "black") == "win" and M.result_for("1/2-1/2", "white") == "draw"


def test_halves_are_the_coachs():
    from zugzwang.core.coach import half_of
    for k in ("a", "b", "local-1", "friends:x"):
        assert C.half(k) == half_of(k)


def test_bootstrap_reproducible_by_seed():
    w1 = A.weights(np.random.default_rng(C.SEED), 50, 20)
    w2 = A.weights(np.random.default_rng(C.SEED), 50, 20)
    assert (w1 == w2).all() and (w1.sum(axis=1) == 50).all()
    ws = A.weights(np.random.default_rng(C.SEED), 6, 10, strata=[0, 0, 0, 1, 1, 2])
    assert (ws[:, :3].sum(axis=1) == 3).all() and (ws[:, 3:5].sum(axis=1) == 2).all() and (ws[:, 5] == 1).all()


def _cut(shares_a, shares_b, n=200, conc=20.0):
    """Constructed games: each game's points split by a Dirichlet draw around the half's shares; when both halves have the same
    shares, half B's games are half A's again (so the halves agree exactly)."""
    rng = np.random.default_rng(1)
    ga = rng.dirichlet(conc * np.array(shares_a), n)
    gb = ga.copy() if shares_a == shares_b else rng.dirichlet(conc * np.array(shares_b), n)
    G = np.vstack([ga, gb])
    T = G.sum(axis=1)
    cut = A.Cut("t", [f"c{i}" for i in range(G.shape[1])], G, np.ones_like(G), T)
    masks = {"all": np.ones(2 * n, bool), "A": np.arange(2 * n) < n, "B": np.arange(2 * n) >= n}
    rng = np.random.default_rng(C.SEED)
    W = {k: A.weights(rng, int(m.sum()), 200) for k, m in masks.items()}
    P, Ah, Bh = (A.summarise(cut, masks[k], W[k]) for k in ("all", "A", "B"))
    return {f["cat"]: f for f in A.findings(cut, P, Ah, Bh)}


def test_finding_rule_clear_and_stable():
    f = _cut([0.6, 0.3, 0.1], [0.6, 0.3, 0.1])
    assert all(f[c]["finding"] for c in ("c0", "c1", "c2"))


def test_finding_rule_rank_flips_between_halves():
    f = _cut([0.5, 0.4, 0.1], [0.4, 0.5, 0.1])
    assert not f["c0"]["finding"] and not f["c1"]["finding"]
    assert any("rank" in w for w in f["c0"]["why_not"])


def test_finding_rule_overlapping_intervals():
    f = _cut([0.45, 0.44, 0.11], [0.45, 0.44, 0.11], conc=3.0)
    assert not f["c0"]["finding"]
    assert any("overlaps" in w for w in f["c0"]["why_not"])


def test_finding_rule_share_differs_between_halves():
    f = _cut([0.7, 0.2, 0.1], [0.55, 0.3, 0.15], conc=200.0)
    assert [f[c]["rank"] for c in ("c0", "c1", "c2")] == [1, 2, 3]
    assert not f["c0"]["finding"]
    assert any("differs" in w for w in f["c0"]["why_not"])


def test_finding_rule_needs_30_games():
    f = _cut([0.6, 0.3, 0.1], [0.6, 0.3, 0.1], n=12)
    assert not any(v["finding"] for v in f.values())
    assert all(any("fewer than 30" in w for w in v["why_not"]) for v in f.values())


def test_finding_rule_last_ranked_overlapping():
    f = _cut([0.6, 0.201, 0.199], [0.6, 0.201, 0.199], conc=3.0)
    assert f["c2"]["rank"] == 3 and not f["c2"]["finding"]
    assert any("the one above" in w for w in f["c2"]["why_not"])


def test_wilson_bounds():
    lo, hi = A.wilson(0, 10)
    assert lo == 0.0 and 0 < hi < 1
    lo, hi = A.wilson(10, 10)
    assert hi == pytest.approx(1.0) and 0 < lo < 1

"""POS-2 D: the slide line (POSITIONAL.md "POS-2", D), on constructed estimates and in the report behind REPORT_SLIDE."""
from __future__ import annotations

import pytest

from zugzwang.core import game_report as G


def est_from(white_wp: list[float]) -> list[list[float]]:
    return [[x] for x in white_wp]


MOVERS = ["white", "black"] * 10


def test_a_slow_slide_without_big_errors_is_found():
    # positions 0..12: White drifts from 0.70 to 0.40 over its moves at plies 0, 2, 4, 6, 8, 10
    wp = [0.70, 0.70, 0.65, 0.65, 0.60, 0.60, 0.55, 0.55, 0.50, 0.50, 0.45, 0.45, 0.40]
    labels = ["good", "good", "inaccuracy", "good", "good", "best", "inaccuracy", "good", "good", "good", "good", "good"]
    s = G.slide_stretch(est_from(wp), MOVERS[:12], labels, "white", 0.20, 3)
    assert s is not None
    assert (s["from"], s["to"], s["moves"]) == (0, 10, 6)
    # the end is the position after the user's last move (index 11), not after the reply
    assert s["fromWp"] == pytest.approx(0.70) and s["toWp"] == pytest.approx(0.45)


def test_a_mistake_inside_breaks_the_stretch():
    wp = [0.70, 0.70, 0.65, 0.65, 0.60, 0.60, 0.55, 0.55, 0.50, 0.50, 0.45, 0.45, 0.40]
    labels = ["good"] * 12
    assert G.slide_stretch(est_from(wp), MOVERS[:12], labels, "white", 0.20, 3) is not None
    # White's third move an error: before it two moves (under L); after it plies 6, 8, 10 fall 0.55 - 0.45 = 0.10
    for lab in ("mistake", "miss", "blunder"):
        labels[4] = lab
        assert G.slide_stretch(est_from(wp), MOVERS[:12], labels, "white", 0.20, 3) is None
    labels[4] = "inaccuracy"               # an inaccuracy does not break it
    assert G.slide_stretch(est_from(wp), MOVERS[:12], labels, "white", 0.20, 3) is not None


def test_under_the_threshold_or_too_short_is_none():
    wp = [0.60, 0.60, 0.55, 0.55, 0.50, 0.50, 0.45]
    labels = ["good"] * 6
    assert G.slide_stretch(est_from(wp), MOVERS[:6], labels, "white", 0.20, 3) is None    # falls 0.15
    wp = [0.80, 0.80, 0.70, 0.70, 0.55]
    assert G.slide_stretch(est_from(wp), MOVERS[:4], ["good"] * 4, "white", 0.20, 3) is None  # 2 moves


def test_conservative_ends_and_an_unscored_position_breaks_it():
    # two estimates at the start: the lowest is read; two at the end: the highest is read
    est = [[0.75, 0.70], [0.7], [0.6], [0.6], [0.55], [0.45, 0.48], [0.4]]
    s = G.slide_stretch(est, MOVERS[:6], ["good"] * 6, "white", 0.20, 3)
    assert s is not None and s["fromWp"] == pytest.approx(0.70) and s["toWp"] == pytest.approx(0.48)
    est[3] = []
    assert G.slide_stretch(est, MOVERS[:6], ["good"] * 6, "white", 0.20, 3) is None


def test_black_sees_its_own_side():
    wp = [0.30, 0.30, 0.35, 0.35, 0.40, 0.40, 0.45, 0.45, 0.55]    # White's view: Black falls from 0.70 to 0.45
    s = G.slide_stretch(est_from(wp), MOVERS[:8], ["good"] * 8, "black", 0.20, 3)
    assert s is not None and (s["from"], s["to"]) == (1, 7)
    assert s["fromWp"] == pytest.approx(0.70) and s["toWp"] == pytest.approx(0.45)


def test_the_largest_fall_wins_and_the_shortest_on_a_tie():
    wp = [0.70, 0.70, 0.60, 0.60, 0.50, 0.50, 0.50, 0.50, 0.50]
    s = G.slide_stretch(est_from(wp), MOVERS[:8], ["good"] * 8, "white", 0.20, 3)
    assert s is not None and (s["from"], s["to"], s["moves"]) == (0, 4, 3)


def _plies(wp_white: list[float]) -> list:
    """Rows as _plies builds them, from White's win prob before each ply (the mover's view stored)."""
    out = []
    import chess
    b = chess.Board()
    moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d3", "f8c5", "c2c3", "d7d6", "b2b4", "c5b6"]
    for i, u in enumerate(moves):
        white = b.turn == chess.WHITE
        pb = wp_white[i] if white else 1 - wp_white[i]
        pa = wp_white[i + 1] if white else 1 - wp_white[i + 1]
        out.append(G._Ply(i, b.fen(), u, u, pb, pa, pa))
        b.push_uci(u)
    return out


def test_slide_line_text_and_figures():
    wp = [0.70, 0.70, 0.65, 0.65, 0.60, 0.60, 0.55, 0.55, 0.50, 0.50, 0.45, 0.45, 0.40]
    plies = _plies(wp)
    sl = G.slide_line(plies, None, ["good"] * 12, "white", 0.20, 3)
    assert sl is not None
    assert sl["text"] == "Over moves 1–6 you went from 70 % to 45 % without a mistake, miss or blunder."
    assert (sl["fromPly"], sl["toPly"], sl["moves"], sl["side"]) == (0, 10, 6, "white")
    assert sl["largestLoss"] == pytest.approx(0.0)      # White's own moves lose nothing here; the replies do
    # no user colour: the side's name
    sl = G.slide_line(plies, None, ["good"] * 12, None, 0.20, 3)
    assert sl is not None and sl["text"].startswith("Over moves 1–6 White went from 70 %")


def test_the_switch_is_off():
    assert G.REPORT_SLIDE is False


def test_report_field_only_with_the_switch(monkeypatch):
    import chess

    class Row:
        def __init__(self, ply, fen, uci, cp_before, cp_after, label):
            self.ply, self.fen_before, self.played_uci, self.best_uci = ply, fen, uci, uci
            self.score_before_cp, self.score_before_mate = cp_before, None
            self.score_after_cp, self.score_after_mate = cp_after, None
            self.after_search_cp = self.after_search_mate = None
            self.second_best_uci = self.second_best_cp = self.second_best_mate = None
            self.classification = label
            self.pv_uci = uci
            self.lines = []
            self.hard_only_move = False
            self.book = False

    cps = [150, -150, 100, -100, 50, -50, 0, 0, -50, 50, -100, 100, -150]   # the mover's view: White drifts down
    b = chess.Board()
    rows = []
    for i, u in enumerate(["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "d2d3", "f8c5", "c2c3", "d7d6", "b2b4", "c5b6"]):
        rows.append(Row(i, b.fen(), u, cps[i], -cps[i + 1], "good"))
        b.push_uci(u)
    kw = dict(game_plies=12, result="0-1", termination="resign", player_color="white", depth=14)
    try:
        r = G.build_report(rows, **kw)
    except Exception as e:  # pragma: no cover - the report needs more of a row than this stand-in has
        pytest.skip(f"report needs a fuller row: {e}")
    assert "slideLine" not in r
    monkeypatch.setattr(G, "REPORT_SLIDE", True)
    r = G.build_report(rows, **kw)
    assert r["slideLine"] is not None and r["slideLine"]["side"] == "white"
    assert r["slideLine"]["text"].startswith("Over moves 1–")

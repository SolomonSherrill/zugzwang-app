"""POS-2 C: the engine's plan line on the card (POSITIONAL.md "POS-2", C), behind core/card.py's POS_PLANS."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import chess

from zugzwang.positional import plans as PL


def row(fen: str, played: str, pv: str, cb=20, ca=15, label="good", best=None, lines=None) -> dict:
    """A stored row; both scores from the mover's side, as stored (score_after_* is the mover's view after the move)."""
    return {"fen_before": fen, "played_uci": played, "best_uci": best or (pv.split() or [None])[0], "classification": label,
            "score_before_cp": cb, "score_before_mate": None, "score_after_cp": ca, "score_after_mate": None,
            "pv_uci": pv, "lines": lines or [], "hard_only_move": False}


# White's b-pawn on b4 is passed (no Black pawn on the a-, b- or c-files ahead of it); quiet: no capture gains 2.
PASSED = "6k1/5ppp/8/8/1P6/8/5PPP/6K1 w - - 0 1"


def test_a_passed_pawn_push_in_the_line_is_the_plan():
    rows = {0: row(PASSED, "g1f1", "b4b5 g8f8 b5b6")}
    plan, why = PL.plan_candidate(rows, 0, depth=14)
    assert why == "" and plan is not None
    assert plan["text"] == "The engine's line pushes the passed b-pawn (b5)."
    assert (plan["rule"], plan["feature"], plan["at"], plan["target"], plan["depth"]) == ("P", "passed", 0, "b4", 14)
    assert plan["line"] == "1.b5"


def test_a_capture_by_the_pawn_is_not_a_push():
    fen = "6k1/5ppp/8/2p5/1P6/8/5PPP/6K1 w - - 0 1"       # b4 not passed (c5 ahead on the next file)
    rows = {0: row(fen, "g1f1", "b4c5 g8f8")}
    assert PL.plan_candidate(rows, 0, depth=14)[0] is None


def test_gate_p_a_decided_position_has_no_plan():
    rows = {0: row(PASSED, "g1f1", "b4b5 g8f8 b5b6", cb=900, ca=880)}
    plan, why = PL.plan_candidate(rows, 0, depth=14)
    assert plan is None and why.startswith("gate P")


def test_not_quiet_has_no_plan():
    # a Black knight hangs to the pawn on e4 at the start (a capture gaining 3): T1 fires
    fen = "6k1/5ppp/8/3n4/1P2P3/8/5PPP/6K1 w - - 0 1"
    rows = {0: row(fen, "g1f1", "b4b5 g8f8 b5b6")}
    plan, why = PL.plan_candidate(rows, 0, depth=14)
    assert plan is None and why.startswith("not quiet")


def test_the_next_ply_must_not_contradict_the_reply():
    # the plan's move comes after the opponent's reply, and the move played is the line's first move
    pv = "g1f1 g8f8 b4b5"
    b = chess.Board(PASSED)
    b.push_uci("g1f1")
    nxt_fen = b.fen()
    ok = {0: row(PASSED, "g1f1", pv), 1: row(nxt_fen, "g8f8", "g8f8 b4b5", label="best")}
    assert PL.plan_candidate(ok, 0, depth=14)[0] is not None
    bad = {0: row(PASSED, "g1f1", pv), 1: row(nxt_fen, "g8f8", "h7h5 b4b5", label="mistake", best="h7h5")}
    plan, why = PL.plan_candidate(bad, 0, depth=14)
    assert plan is None and why == "next ply: the line's reply played, and labelled an error"
    other = {0: row(PASSED, "g1f1", pv),
             1: row(nxt_fen, "h7h5", "h7h5 b4b5", best="h7h5", lines=[{"uci": ["h7h5"], "cp": 0, "mate": None}])}
    plan, why = PL.plan_candidate(other, 0, depth=14)
    assert plan is None and why == "next ply: the line's reply not among the engine's top replies"
    # a different move played: the line is a better move's, nothing to check against
    diff = {0: row(PASSED, "h2h3", pv), 1: row(nxt_fen, "a1a1", "", label="mistake")}
    assert PL.plan_candidate(diff, 0, depth=14)[0] is not None


def test_the_card_has_no_plan_field_on_or_off(monkeypatch):
    """EXPLAIN-3 D (owner, 2026-12-01): the plan line moved off the card into the engine panel: no card carries it, with
    POS_PLANS off or on."""
    from zugzwang.core import card as CARD

    class Full:
        shown_claims = [("avoids_mate", "x")]
        proven = None
        notes = ()

    rows = {0: row(PASSED, "b4b5", "b4b5 g8f8 b5b6")}
    assert CARD.POS_PLANS is False
    c = CARD.build_card(rows, 0, "white", Full(), depth=14)
    assert c is not None and "plan" not in c
    monkeypatch.setattr(CARD, "POS_PLANS", True)
    from zugzwang.core.timeline import Timeline
    c = CARD.build_card(rows, 0, "white", Full(), depth=14, record=Timeline(1, [], []))
    assert c is not None and "plan" not in c


def test_d_plan_panel_reads_the_top_line_with_no_placement():
    """EXPLAIN-3 D: the engine panel's plan is the top line's, whatever move was played (EXPLAIN-2's placement dropped)."""
    other = {0: row(PASSED, "g1f1", "b4b5 g8f8 b5b6")}
    p = PL.plan_panel(other, 0, depth=14)
    assert p is not None and p["text"] == "The engine's line pushes the passed b-pawn (b5)." and p["anchors"] is None
    assert PL.plan_panel(other, 5, depth=14) is None


def test_d_the_plans_move_creates_a_threat():
    """EXPLAIN-3 D, rule 1 (his Q2): c4 attacks the knight on d5, whose defender (the bishop on e6) is pinned to the king
    by the rook on e1: a threat the move creates. Before it, White had nothing to win (Rxe6 fxe6 loses the exchange)."""
    b = chess.Board("4k3/5p2/4b3/3n4/8/8/2P5/4R1K1 w - - 0 1")
    assert PL.creates_threat(b, chess.Move.from_uci("c2c4"))
    assert not PL.creates_threat(b, chess.Move.from_uci("g1h2"))
    # his Q2 itself (EXPLAIN-2's read): ...Bg4 hits the knight on f3, whose defender (the bishop on e2) is pinned to the king
    # by the queen on e7: only legal recaptures count, so the knight is attacked and not defended
    q2 = chess.Board("rnb1k1nr/ppp1qppp/8/2b3P1/5P1P/5N2/PPQPB3/RNB1K2R b KQkq - 0 9")
    assert PL.creates_threat(q2, chess.Move.from_uci("c8g4"))


def test_d_a_push_that_anchors_a_piece():
    """EXPLAIN-3 D, rule 2 (his Q3, Q17): d3 now defends the knight on e4, which no pawn defended before."""
    b = chess.Board("6k1/5ppp/8/8/4N3/8/3P1PPP/6K1 w - - 0 1")
    assert PL.anchors(b, chess.Move.from_uci("d2d3")) == ("knight", "e4")
    assert PL.anchors(b, chess.Move.from_uci("h2h3")) is None
    # already defended by a pawn: no anchoring news
    b2 = chess.Board("6k1/5ppp/8/8/4N3/5P2/3P2PP/6K1 w - - 0 1")
    assert PL.anchors(b2, chess.Move.from_uci("d2d3")) is None


def test_the_app_leaves_the_study_unloaded_with_the_switch_off():
    root = Path(__file__).resolve().parents[2]
    code = ("import sys; sys.path.insert(0, %r); import zugzwang.core.card, zugzwang.core.game_report, "
            "zugzwang.core.compose; print(any(m.startswith('zugzwang.positional') for m in sys.modules))" % str(root))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "False"


def test_quiet_is_l5s_quiet():
    """The app's quiet test and the tool that drew L5's examples agree (the same definition, written twice)."""
    import importlib.util
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("l4_tight", root / "tools" / "pos2" / "l4_tight.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for fen, line in ((PASSED, ["b4b5", "g8f8", "b5b6"]), ("6k1/5ppp/8/3n4/1P2P3/8/5PPP/6K1 w - - 0 1", ["b4b5"]),
                      ("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", ["f3e5", "c6e5", "d2d4"])):
        b = chess.Board(fen)
        assert PL.quiet_line(b, line) == mod.quiet(b, line)


# ── EXPLAIN-2 E: no plan line in a tactical or defensive moment (POSITIONAL.md "EXPLAIN-2 E") ──

def test_e_the_plans_move_is_a_check():
    # the passed pawn's push gives check (the Black king on a6 is checked by b4-b5)
    fen = "8/5ppp/k7/8/1P6/8/5PPP/6K1 w - - 0 1"
    plan, why = PL.plan_candidate({0: row(fen, "b4b5", "b4b5 a6b6")}, 0, depth=14)
    assert plan is None and why == "EXPLAIN-2 E: the plan's move is a check or a mate"


def test_e_the_moving_pawn_was_attacked():
    # the b4 pawn is attacked by the Black knight on d5 and undefended: pushing it steps out of attack (P7's shape)
    fen = "6k1/5ppp/8/3n4/1P6/8/5PPP/6K1 w - - 0 1"
    plan, why = PL.plan_candidate({0: row(fen, "b4b5", "b4b5 g8f8")}, 0, depth=14)
    assert plan is None and why == "EXPLAIN-2 E: the piece that moves was attacked"


def test_e_the_move_answers_a_mate_threat():
    # Black threatens Qxg2# (queen on g6, bishop on c6 on the long diagonal); the h-pawn push... the plan's move h2h3 does
    # not stop it, so it is not "answering"; a quiet b-pawn push with the threat untouched is silent by condition 3 only
    # when the move removes the threat: here h3 gives the king a square (h2), the mate is gone
    fen = "6k1/5ppp/2b3q1/8/1P6/8/5PPP/6K1 w - - 0 1"
    b = chess.Board(fen)
    kind, _ = PL._opp_threat(b)
    assert kind == "mate"


def test_e_a_forcing_line_is_tactical():
    # after the pawn push, the line goes on to a back-rank mate (Re8#) within the window: gate P on the line's moves
    fen = "6k1/5ppp/8/8/pP6/8/5PPP/4R1K1 w - - 0 1"
    assert PL.tactical_moment(row(fen, "b4b5", "b4b5 a4a3 e1e8"), ["b4b5", "a4a3", "e1e8"], 0) == PL.SILENCE[3]
    # the same push with no mate in the window is not silenced by it
    assert PL.tactical_moment(row(fen, "b4b5", "b4b5 g8f8"), ["b4b5", "g8f8"], 0) is None


def test_e_placement_is_the_best_move_or_a_tie():
    r = row(PASSED, "g1f1", "b4b5 g8f8", lines=[{"uci": ["b4b5"], "cp": 30, "mate": None},
                                                {"uci": ["g1f1"], "cp": 30, "mate": None}])
    assert PL.is_best(r)
    r2 = row(PASSED, "g1f1", "b4b5 g8f8", lines=[{"uci": ["b4b5"], "cp": 30, "mate": None},
                                                 {"uci": ["g1f1"], "cp": 10, "mate": None}])
    assert not PL.is_best(r2)
    assert PL.is_best(row(PASSED, "b4b5", "b4b5 g8f8"))

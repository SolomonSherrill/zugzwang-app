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


def test_the_card_has_no_plan_field_with_the_switch_off(monkeypatch):
    from zugzwang.core import card as CARD

    class Full:
        shown_claims = [("avoids_mate", "x")]
        proven = None
        notes = ()

    rows = {0: row(PASSED, "g1f1", "b4b5 g8f8 b5b6")}
    assert CARD.POS_PLANS is False
    c = CARD.build_card(rows, 0, "white", Full(), depth=14)
    assert c is not None and "plan" not in c
    monkeypatch.setattr(CARD, "POS_PLANS", True)
    c = CARD.build_card(rows, 0, "white", Full(), depth=14)
    assert c["plan"]["text"] == "The engine's line pushes the passed b-pawn (b5)."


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

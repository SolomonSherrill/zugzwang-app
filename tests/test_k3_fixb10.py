"""FIX-B10 (owner, 2026-11-28; EXPLANATIONS.md "FIX-B10"): K3a, a "loses" sentence on a good-or-better move silent where
the best alternative's stored line loses the same piece on the same square (or is mated as soon) within the played line's
horizon; K3b's two options, each behind its switch, OFF. Constructed positions only."""
import json
import types

from zugzwang.core import compose
from zugzwang.core import explain as X
from zugzwang.core import explain_text as ET

# White to move; the knight on e4 is attacked by the pawn on d5 and defended by nothing.
FEN = "4k3/8/8/3p4/4N3/8/8/R3K3 w - - 0 1"


def _row(played, lines, label="excellent", best=None, cp=50, mate=None):
    best = best if best is not None else (lines[0]["uci"][0] if lines else None)
    return {"fen_before": FEN, "played_uci": played, "best_uci": best, "classification": label,
            "lines_json": json.dumps(lines), "score_before_cp": cp, "score_before_mate": mate}


SAVES = {"uci": ["e4c5", "e8e7"], "cp": 300}             # the best line saves the knight
LOSES = {"uci": ["a1a7", "d5e4", "a7a8"], "cp": 280}     # the best line loses it on e4 too


def test_mover_losses_names_unmoved_pieces_taken_on_their_square():
    assert ET.mover_losses(FEN, ["a1a2", "d5e4"], 2) == ({"e4": 1}, 0)
    assert ET.mover_losses(FEN, ["a1a2", "d5e4"], 1) == ({}, 0)                 # past the horizon
    assert ET.mover_losses(FEN, ["e4c3", "e8d7", "c3d5", "d7e6"], 4) == ({}, 0)
    taken, moved = ET.mover_losses(FEN, ["e4c5", "e8d8", "c5b7", "d8c7", "b7d6", "c7d6"], 6)
    assert taken == {} and moved == 1                                           # it had moved first


def test_k3a_silences_a_loss_the_best_line_shares():
    row = _row("a1a2", [LOSES])
    assert ET.shared_loss_reason(row, frozenset({"e4"}), None, 2) == \
        "the best alternative loses the same piece on the same square"


def test_k3a_keeps_a_loss_the_best_line_avoids():
    assert ET.shared_loss_reason(_row("a1a2", [SAVES]), frozenset({"e4"}), None, 2) is None


def test_k3a_keeps_a_loss_on_an_error_label():
    assert ET.shared_loss_reason(_row("a1a2", [LOSES], label="inaccuracy"), frozenset({"e4"}), None, 2) is None


def test_k3a_keeps_a_piece_the_move_put_there():
    # the move took the knight to c3, where it hangs: the alternative never loses that piece there
    row = _row("e4c3", [LOSES])
    assert ET.shared_loss_reason(row, frozenset({"c3"}), None, 2) is None


def test_k3a_reads_the_horizon_of_the_played_line():
    late = {"uci": ["a1a7", "e8d8", "a7a8", "d8c7", "a8a1", "d5e4"], "cp": 280}  # loses it five half-moves on
    row = _row("a1a2", [late])
    assert ET.shared_loss_reason(row, frozenset({"e4"}), None, 2) is None
    assert ET.shared_loss_reason(row, frozenset({"e4"}), None, 6) is not None


def test_k3a_on_the_best_move_compares_the_second_line():
    row = _row("a1a7", [LOSES, SAVES], best="a1a7")
    assert ET.shared_loss_reason(row, frozenset({"e4"}), None, 2) is None      # the other move saved it
    row = _row("a1a7", [LOSES, {"uci": ["a1a6", "d5e4"], "cp": 250}], best="a1a7")
    assert ET.shared_loss_reason(row, frozenset({"e4"}), None, 2) is not None


def test_k3a_mates():
    row = _row("a1a2", [{"uci": ["a1a7", "e8d8"], "mate": -3}])
    assert ET.shared_loss_reason(row, None, 3, 6) == "the best alternative is mated as soon"
    assert ET.shared_loss_reason(row, None, 2, 6) is None                       # the move made it sooner
    assert ET.shared_loss_reason(_row("a1a2", [{"uci": ["a1a7"], "cp": -900}]), None, 3, 6) is None


def test_k3a_on_an_engine_line_claim():
    claim = types.SimpleNamespace(subject="played", kind="line_wins_material", proof=types.SimpleNamespace(line=("d5e4",)))
    assert compose.claim_shared_loss(_row("a1a2", [LOSES]), claim) is not None
    assert compose.claim_shared_loss(_row("a1a2", [SAVES]), claim) is None
    best = types.SimpleNamespace(subject="best", kind="line_wins_material", proof=types.SimpleNamespace(line=("d5e4",)))
    assert compose.claim_shared_loss(_row("a1a2", [LOSES]), best) is None       # only claims about the played move
    mates = types.SimpleNamespace(subject="played", kind="line_mates", proof=types.SimpleNamespace(line=("d5d4", "e1d1", "d4d3")))
    assert compose.claim_shared_loss(_row("a1a2", [{"uci": ["a1a7"], "mate": -2}]), mates) is not None


def test_rule_version_is_at_least_24():
    # 25 since EXPLAIN-1 (tests/test_explain1.py)
    assert X.RULE_VERSION >= 24


# ── K3b: both switches OFF, and what each does when on ───────────────────────

HANGS = types.SimpleNamespace(kind="hangs_piece")


def test_k3b_switches_are_off(monkeypatch):
    # (a) and (b) stay off; the owner's pick, (c), is K3B_SPLIT (tests/test_explain1.py); here without it
    assert X.K3B_REFRAME is False and X.K3B_SILENCE is False and X.K3B_DECIDED == (0.10, 0.90)
    monkeypatch.setattr(X, "K3B_SPLIT", False)
    assert ET.qualifier(HANGS, 0.08, False, ET.SECOND_PERSON, "good") == ""
    assert ET.qualifier(HANGS, 0.04, False, ET.SECOND_PERSON, "good") == ET.QUAL_LOST     # as before


def test_k3b_a_widens_the_reframe_on_good_labels(monkeypatch):
    monkeypatch.setattr(X, "K3B_SPLIT", False)
    monkeypatch.setattr(X, "K3B_REFRAME", True)
    assert ET.qualifier(HANGS, 0.08, False, ET.SECOND_PERSON, "good") == ET.QUAL_LOST
    assert ET.qualifier(HANGS, 0.93, False, ET.SECOND_PERSON, "excellent") == ", though you were winning anyway"
    assert ET.qualifier(HANGS, 0.08, False, ET.SECOND_PERSON, "mistake") == ""           # good-or-better only
    assert ET.qualifier(HANGS, 0.50, False, ET.SECOND_PERSON, "good") == ""


def test_k3b_a_reframes_an_engine_line_claim(monkeypatch):
    monkeypatch.setattr(X, "K3B_SPLIT", False)
    claim = types.SimpleNamespace(subject="played")
    text = "This allows White to win a rook: 28.Rxa8."
    assert compose._k3b_reframe(text, _row("a1a2", [], cp=-900), claim, None) == text        # off
    monkeypatch.setattr(X, "K3B_REFRAME", True)
    assert compose._k3b_reframe(text, _row("a1a2", [], cp=-900), claim, None) == \
        "This allows White to win a rook: 28.Rxa8, though the position was lost either way."
    assert compose._k3b_reframe(text, _row("a1a2", [], label="mistake", cp=-300), claim, None) == text


def test_k3b_b_silences_only_an_unframed_decided_loss(monkeypatch):
    s = "This drops the knight on e4 — dxe4 takes it."
    assert ET.unframed_decided_loss("good", 0.08, s)
    assert not ET.unframed_decided_loss("good", 0.08, s[:-1] + ET.QUAL_LOST + ".")
    assert not ET.unframed_decided_loss("good", 0.50, s)
    assert not ET.unframed_decided_loss("blunder", 0.08, s)
    claim = types.SimpleNamespace(subject="played", kind="line_wins_material", proof=types.SimpleNamespace(line=("d5e4",)))
    row = _row("a1a2", [SAVES], label="good", cp=-900)
    monkeypatch.setattr(X, "K3B_SPLIT", False)
    assert compose._k3_silences(row, claim) is None                              # off
    monkeypatch.setattr(X, "K3B_SILENCE", True)
    assert compose._k3_silences(row, claim) is not None

"""EXPLAIN-1 (EXPLANATIONS.md "EXPLAIN-1", owner 2026-11-29): the wording over the same proofs (RULE_VERSION 25), K3b
option (c), and the card core/card.py builds for Review (marks from the finding's fields, the grey line from the played
move's own stored line, the stepper's line where the proof stops). The Round 8 case 5...Qxe4+ is the cases list's first
(review/scratch/cases.py keys it); its positions are copied here."""
import types

from zugzwang.core import card as CARD
from zugzwang.core import compose
from zugzwang.core import explain as X
from zugzwang.core import explain_text as ET
from zugzwang.core.classification import win_prob
from zugzwang.core.explain import explain_stored_ply

# 5...Qxe4+ (Round 8): Black to move; g2+ forks the rook and bishop and uncovers the queen's check from h4
QXE4 = "rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5"
QXE4_ROW = {"fen_before": QXE4, "played_uci": "h4e4", "best_uci": "g3g2", "classification": "mistake",
            "score_before_cp": 365, "score_before_mate": None, "score_after_cp": 172, "score_after_mate": None,
            "pv_uci": "g3g2 f3h4 g2h1q h4f3 d7d5 e1f2"}
AFTER_QXE4 = {"fen_before": "rnb1kbnr/pppp1ppp/8/8/3Pq3/5Np1/PPP4P/RNBQKB1R w KQkq - 0 6", "played_uci": "f1e2",
              "best_uci": "f1e2", "classification": "best", "score_before_cp": -172, "score_before_mate": None,
              "pv_uci": "f1e2 g3h2 h1h2 g8f6 b1c3 e4e6 c3b5"}
HANGS = types.SimpleNamespace(kind="hangs_piece")


def test_rule_version_is_25():
    assert X.RULE_VERSION == 25


def test_the_discovered_check_fork_is_named_and_its_check_recorded():
    f = next(f for f in explain_stored_ply(QXE4_ROW) if f.kind == "discovered_attack")
    assert f.check == ("h4", "e1", "Q")
    s = ET.render(f, QXE4, "mistake", win_prob(365, None))
    assert s == "g2+ forks the rook and bishop and uncovers a check from your queen."
    assert f.to_dict()["check"] == {"from": "h4", "to": "e1", "piece": "Q"}


def test_the_cards_marks_come_from_the_findings_fields():
    f = next(f for f in explain_stored_ply(QXE4_ROW) if f.kind == "discovered_attack")
    s = ET.render(f, QXE4, "mistake", win_prob(365, None))
    marks = CARD._rule_marks(f, s, "h4e4")
    # BOARD-2: each on the board it is true on: the better move before the move, its fork and check once it is played
    assert marks == [
        {"kind": "arrow", "from": "g3", "to": "g2", "color": "green", "dashed": False, "field": "about (best)",
         "position": "before", "step": 0},
        {"kind": "square", "sq": "h1", "color": "red", "field": "pieces[0]", "position": "before", "step": 1,
         "piece": "R", "pieceColor": "white"},
        {"kind": "square", "sq": "f1", "color": "red", "field": "pieces[1]", "position": "before", "step": 1,
         "piece": "B", "pieceColor": "white"},
        {"kind": "arrow", "from": "h4", "to": "e1", "color": "yellow", "dashed": True, "field": "check",
         "position": "before", "step": 1},
    ]
    # no field, no mark: a sentence that names nothing draws nothing but the move played (build_card's own)
    assert CARD._rule_marks(f, "Something else.", "h4e4") == []


def test_the_steppers_line_stops_where_the_proof_stops():
    f = next(f for f in explain_stored_ply(QXE4_ROW) if f.kind == "discovered_attack")
    assert CARD._rule_line(f, QXE4_ROW) == ["g3g2", "f3h4", "g2h1q"]   # gxh1=Q takes the rook named first


def test_the_grey_line_says_what_the_played_move_got_from_its_own_line():
    # the best move's gain the sentence names: the finding's material, 4 pawns' worth (the rook for the pawn)
    assert CARD._played_got({9: QXE4_ROW, 10: AFTER_QXE4}, 9, 4.0) == "Qxe4+ only won a pawn."
    # not "only" when it is no less than the best move's gain, nor with no gain named
    assert CARD._played_got({9: QXE4_ROW, 10: AFTER_QXE4}, 9, 1.0) is None
    assert CARD._played_got({9: QXE4_ROW, 10: AFTER_QXE4}, 9, None) is None
    # nothing won, or something given back: no grey line
    quiet = {**QXE4_ROW, "played_uci": "h4h5"}
    assert CARD._played_got({9: quiet, 10: {**AFTER_QXE4, "pv_uci": ""}}, 9, 4.0) is None


def test_no_grey_line_where_the_played_line_promotes():
    # the checker's round 2: a pawn queening in the played line (its shape), a pawn queening in the played line is not seen by captures
    fen = "8/P7/8/8/8/4k3/8/r3K3 w - - 0 1"
    row = {"fen_before": fen, "played_uci": "e1f1", "best_uci": "a7a8q", "classification": "blunder",
           "score_before_cp": 900, "score_before_mate": None, "pv_uci": ""}
    nxt = {"fen_before": "8/P7/8/8/8/4k3/8/r4K2 b - - 1 1", "played_uci": "a1a7", "best_uci": "a1a7",
           "classification": "best", "score_before_cp": 0, "score_before_mate": None, "pv_uci": "a1a7"}
    promo = {**row, "fen_before": "8/P7/8/8/8/4k3/8/r3K3 b - - 0 1", "played_uci": "a1a2"}
    after = {**nxt, "fen_before": "8/P7/8/8/8/4k3/r7/4K3 w - - 1 2", "pv_uci": "a7a8q a2a8"}
    assert CARD._played_got({0: promo, 1: after}, 0, 9.0) is None


def test_no_claim_writes_out_three_moves_or_more():
    assert ET.PRINT_MOVES_MAX == 2


# ── K3b option (c), the owner's pick (ruling 7) ─────────────────────────────

def test_k3b_c_is_on_and_a_and_b_stay_off():
    assert X.K3B_SPLIT is True and X.K3B_REFRAME is False and X.K3B_SILENCE is False
    assert X.K3B_DECIDED == (0.10, 0.90)


def test_k3b_c_reframes_at_or_below_010_on_a_good_or_better_label():
    assert ET.qualifier(HANGS, 0.08, False, ET.SECOND_PERSON, "good") == ET.QUAL_LOST
    assert ET.qualifier(HANGS, 0.10, False, ET.SECOND_PERSON, "best") == ET.QUAL_LOST
    assert ET.qualifier(HANGS, 0.08, False, ET.SECOND_PERSON, "mistake") == ""       # good-or-better only
    assert ET.qualifier(HANGS, 0.50, False, ET.SECOND_PERSON, "good") == ""
    assert ET.qualifier(HANGS, 0.93, False, ET.SECOND_PERSON, "good") == ""          # silenced instead, below


def test_k3b_c_silences_at_or_above_090_on_a_good_or_better_label():
    assert ET.k3b_split_silent(HANGS, "good", 0.90)
    assert ET.k3b_split_silent(HANGS, "brilliant", 0.97)
    assert not ET.k3b_split_silent(HANGS, "good", 0.89)
    assert not ET.k3b_split_silent(HANGS, "blunder", 0.97)
    assert not ET.k3b_split_silent(types.SimpleNamespace(kind="fork"), "good", 0.97)  # a gain, not a loss


def test_k3b_c_on_an_engine_line_claim_about_the_played_move():
    claim = types.SimpleNamespace(subject="played", kind="line_wins_material", proof=types.SimpleNamespace(line=("d5e4",)))
    fen = "4k3/8/8/3p4/4N3/8/8/R3K3 w - - 0 1"
    won = {"fen_before": fen, "played_uci": "a1a2", "best_uci": "a1a7", "classification": "good",
           "lines_json": "[]", "score_before_cp": 900, "score_before_mate": None}
    lost = {**won, "score_before_cp": -900}
    assert compose._k3_silences(won, claim) is not None
    text = "This allows Black to win a knight: 1...dxe4."
    assert compose._k3b_reframe(text, lost, claim, None) == \
        "This allows Black to win a knight: 1...dxe4, though the position was lost either way."
    assert compose._k3b_reframe(text, {**lost, "classification": "mistake"}, claim, None) == text

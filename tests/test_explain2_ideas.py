"""EXPLAIN-2 C: good moves explained by their ideas (core/explain_ideas.py), behind core/card.py's EXPLAIN_IDEAS (off).
Constructed positions only (keyed by FEN + move); the owner's case 16...Rh6 is in tests/test_timeline_cases.py (private)."""
from __future__ import annotations

from zugzwang.core import card as CARD
from zugzwang.core import explain_ideas as EI
from zugzwang.core import timeline as TL


def row(fen, played, pv, label="best", cb=300, ca=300, mate=None, best=None, lines=None):
    return {"fen_before": fen, "played_uci": played, "best_uci": best or pv.split()[0], "classification": label,
            "score_before_cp": None if mate else cb, "score_before_mate": mate, "score_after_cp": None if mate else ca,
            "score_after_mate": mate, "pv_uci": pv, "lines": lines or [], "hard_only_move": False}


class NoClaim:
    shown_claims = ()
    proven = None
    notes = {}


FORK = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"          # Nc7+ forks the king on e8 and the rook on a8
FORK_AFTER = "r3k3/2N5/8/8/8/8/8/4K3 b - - 1 1"
MATE2 = "2r3k1/5ppp/8/8/8/8/3R1PPP/3R2K1 w - - 0 1"   # 1.Rd8+ Rxd8 2.Rxd8#


def test_a_proven_fork_on_a_good_move(monkeypatch):
    # good_wins is dropped (23/30 in round 2), its code kept: measured here with it switched back on
    monkeypatch.setattr(EI, "ENABLED_RULES", EI.ENABLED_RULES | {"good_wins"})
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    g = EI.good_move(rows, 0, depth=14)
    assert g is not None and g.rule == "good_wins"
    assert g.text == "This wins the rook on a8."
    assert g.certainty == "engine" and g.line == ["b5c7", "e8d7", "c7a8"]


def test_the_reply_must_not_be_contradicted_by_the_next_ply(monkeypatch):
    monkeypatch.setattr(EI, "ENABLED_RULES", EI.ENABLED_RULES | {"good_wins"})
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="blunder")}
    assert EI.good_move(rows, 0, depth=14) is None


def test_a_forced_mate_in_two():
    rows = {0: row(MATE2, "d2d8", "d2d8 c8d8 d1d8", mate=2)}
    g = EI.good_move(rows, 0, depth=14)
    assert g is not None and (g.rule, g.text) == ("good_mates", "This forces mate in 2.")


def test_an_error_or_another_move_gets_nothing():
    assert EI.good_move({0: row(FORK, "b5c7", "b5c7 e8d7 c7a8", label="mistake")}, 0) is None
    assert EI.good_move({0: row(FORK, "e1e2", "b5c7 e8d7 c7a8", label="good", best="b5c7")}, 0) is None


def test_a_parried_threat_from_the_record():
    """good_parries is dropped (round 1, 22/30), its code kept: _good_parry still reads the record."""
    assert "good_parries" not in EI.ENABLED_RULES
    idea = TL.Idea(key="1:black:a8a1", side="black", themes=["skewer"], targets=[{"square": "a1", "piece": "R"}],
                   executing={"square": "a8", "piece": "r"}, value=5.0, mate=False, line=["a8a1"],
                   fen="r3k3/8/8/8/8/8/8/R3K3 b - - 0 1", source={"run": 1, "ply": 0, "rank": "null", "source": "null"})
    ev = TL.Event(idea=idea.key, kind="PARRIED", ply=0, side="white",
                  evidence=[TL.Evidence("ENGINE", {"depth": 14, "line": ["a8a1"]})])
    rec = TL.Timeline(1, [idea], [ev])
    rows = {0: row("r3k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8", "a1a8", label="good", cb=0, ca=0)}
    g = EI._good_parry(rows, 0, rec)
    assert g is not None and g.rule == "good_parries" and g.certainty == "inference"
    assert g.text == "This stops Black's skewer Rxa1+, which threatened to win the rook."


def test_off_the_card_is_as_before(monkeypatch):
    monkeypatch.setattr(EI, "ENABLED_RULES", EI.ENABLED_RULES | {"good_wins"})
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    assert CARD.EXPLAIN_IDEAS is False and CARD.EXPLAIN_SETUP is False
    assert CARD.build_card(rows, 0, "white", NoClaim(), depth=14) is None
    monkeypatch.setattr(CARD, "EXPLAIN_IDEAS", True)
    c = CARD.build_card(rows, 0, "white", NoClaim(), depth=14)
    assert c["sentence"] == "This wins the rook on a8." and c["source"] == "good_wins"
    # the line continues after the move played; the rook's square is drawn where its capture is the next move
    assert c["line"]["root"] == "after" and c["line"]["ucis"] == ["e8d7", "c7a8"] and c["line"]["label"] == "Show the line"
    assert [(m["sq"], m["position"], m["step"]) for m in c["marks"]] == [("a8", "after", 1)]


def test_a_recapture_in_an_exchange_is_not_a_win():
    # Black has just taken the knight on d5 (exd5... here the Black queen took it); White's Rxd5 takes the queen back? No:
    # a plain exchange: Black's bishop took White's knight on e4 (ply 0), White's pawn takes the bishop back (ply 1). The
    # line from White's recapture "wins the bishop" from the board after Black's capture, but only takes back the knight.
    before = "4k3/8/8/8/4N3/3P1b2/8/4K3 b - - 0 1"        # Black bishop f3 takes the knight on e4
    after = "4k3/8/8/8/4b3/3P4/8/4K3 w - - 0 1"
    rows = {0: row(before, "f3e4", "f3e4 d3e4", label="best", cb=0, ca=0),
            1: row(after, "d3e4", "d3e4 e8d7", label="best", cb=0, ca=0)}
    assert EI._good_line(rows, 1, 14, None) is None


def test_the_kept_rules():
    """After the independent markers (EXPLAIN-2 C): good_wins and good_parries dropped, their code kept."""
    assert "good_wins" not in EI.ENABLED_RULES and "good_parries" not in EI.ENABLED_RULES
    assert "good_mates" in EI.ENABLED_RULES
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    assert EI.good_move(rows, 0, depth=14) is None

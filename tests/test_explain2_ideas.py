"""EXPLAIN-2 C: good moves explained by their ideas (core/explain_ideas.py), behind core/card.py's EXPLAIN_IDEAS (off).
Constructed positions only (keyed by FEN + move); the owner's case 16...Rh6 is in tests/test_timeline_cases.py (private)."""
from __future__ import annotations

import chess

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
    # EXPLAIN-3 B: the win is also checked on the board, against every legal reply
    assert g.certainty == "board+engine" and g.line == ["b5c7", "e8d7", "c7a8"]


def test_e3_a_win_some_reply_saves_is_silent(monkeypatch):
    """EXPLAIN-3 B (EXPLAIN-2's marks: "Kd2, Kf1 or Ke2 avoid losing it"): the rook on a8 is defended by the bishop on b7, so
    after Nc7+ the knight takes it for no more than the exchange: no reply loses a whole rook, no sentence."""
    monkeypatch.setattr(EI, "ENABLED_RULES", EI.ENABLED_RULES | {"good_wins"})
    fen = "r3k3/1b6/8/1N6/8/8/8/4K3 w - - 0 1"
    after = "r3k3/1bN5/8/8/8/8/8/4K3 b - - 1 1"
    rows = {0: row(fen, "b5c7", "b5c7 e8d7 c7a8"), 1: row(after, "e8d7", "e8d7 c7a8", label="best")}
    assert EI.good_move(rows, 0, depth=14) is None


def test_e3_no_win_in_an_exchange(monkeypatch):
    """EXPLAIN-3 B (G090, J032): after the other side's capture the move is part of an exchange: no "wins" sentence."""
    monkeypatch.setattr(EI, "ENABLED_RULES", EI.ENABLED_RULES | {"good_wins"})
    prev_fen = "r3k3/8/8/1N6/8/8/8/1n2K3 b - - 0 1"
    rows = {0: row(prev_fen, "b1d2", "b1d2"), 1: row("r3k3/8/8/1N6/8/8/3n4/4K3 w - - 0 2", "b5c7", "b5c7 e8d7 c7a8"),
            2: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    assert EI._prev_capture_by_other(rows, 1) is False
    cap = {0: row("r3k3/8/8/1N6/8/8/3P4/1n2K3 b - - 0 1", "b1d2", "b1d2"),
           1: row("r3k3/8/8/1N6/8/8/3n4/4K3 w - - 0 2", "b5c7", "b5c7 e8d7 c7a8")}
    assert EI._prev_capture_by_other(cap, 1) is True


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
    """good_parries is dropped, its code kept: _good_parry still reads the record. EXPLAIN-3 B: and checks it on the board:
    the threat works before the move (this side passing), is the biggest there, and no longer works after; the move is no
    check and no capture (a recapture called a defence, EXPLAIN-2's G062, G084), and no counter-attack (G081)."""
    assert "good_parries" in EI.ENABLED_RULES          # EXPLAIN-4 C: on
    fen = "r3k3/8/8/8/8/8/4K3/R7 w - - 0 1"            # ...Rxa1 threatens the undefended rook; Rb1 steps out of it
    idea = TL.Idea(key="1:black:a8a1", side="black", themes=["hangingPiece"], targets=[{"square": "a1", "piece": "R"}],
                   executing={"square": "a8", "piece": "r"}, value=5.0, mate=False, line=["a8a1"],
                   fen="r3k3/8/8/8/8/8/4K3/R7 b - - 0 1", source={"run": 1, "ply": 0, "rank": "null", "source": "null"})
    ev = TL.Event(idea=idea.key, kind="PARRIED", ply=0, side="white",
                  evidence=[TL.Evidence("ENGINE", {"depth": 14, "line": ["a8a1"]})])
    rec = TL.Timeline(1, [idea], [ev])
    g = EI._good_parry({0: row(fen, "a1b1", "a1b1", label="good", cb=0, ca=0)}, 0, rec)
    assert g is not None and g.rule == "good_parries" and g.certainty == "inference"
    assert g.text == "This stops Black's Rxa1, which threatened to win the rook."
    # the same threat met by a capture (Rxa8+) is no parry sentence: the capture is the move's point
    assert EI._good_parry({0: row(fen, "a1a8", "a1a8", label="good", cb=0, ca=0)}, 0, rec) is None
    # a move that leaves the threat on (Kd3) says nothing
    assert EI._good_parry({0: row(fen, "e2d3", "e2d3", label="good", cb=0, ca=0)}, 0, rec) is None


def test_off_the_card_is_as_before(monkeypatch):
    monkeypatch.setattr(EI, "ENABLED_RULES", EI.ENABLED_RULES | {"good_wins"})
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    # EXPLAIN-3 E: EXPLAIN_IDEAS ships on; with it off the card is built as before (EXPLAIN-4 C: EXPLAIN_SETUP on too)
    assert CARD.EXPLAIN_IDEAS is True and CARD.EXPLAIN_SETUP is True
    monkeypatch.setattr(CARD, "EXPLAIN_IDEAS", False)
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
    """EXPLAIN-4 C (the owner's read of EXPLAIN-3's good moves 20 of 20, and a fresh marker round 30/30 each): good_wins and
    good_parries are on; good_traps stays out (never judged)."""
    assert EI.ENABLED_RULES == frozenset({"good_mates", "good_wins", "good_parries", "good_setup"})
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    g = EI.good_move(rows, 0, depth=14)
    assert g is not None and g.rule == "good_wins"


def test_e3_the_allowed_card_behind_the_switch(monkeypatch):
    """EXPLAIN-3 C: with EXPLAIN_SETUP on, an error move with no other card that completed a real tactic says what it allowed."""
    fen = "r3k3/8/8/1N6/8/8/8/4K3 b - - 0 1"         # Black's ...Kd8?? would walk into nothing; build the record by hand
    after = chess.Board(fen)
    after.push_uci("e8f8")
    idea = TL.Idea(key="1:white:b5d6", side="white", themes=[], targets=[], executing={"square": "b5", "piece": "N"},
                   value=5.0, mate=False, line=["b5d6"], fen=after.fen(),
                   source={"run": 1, "ply": 1, "rank": 1, "source": "best",
                           "tactic": {"kind": "fork", "key": "Nd6", "square": "d6", "targets": ["f7"]}})
    ev = TL.Event(idea=idea.key, kind="SET_UP", ply=0, side="black", actor="allowed_by", completes=True,
                  preconditions=[{"type": "P3", "rule": "P3.target", "fact": "the king stands on f8, where the line hits it"}],
                  evidence=[TL.Evidence("BOARD", {"fen": fen, "squares": ["f8"], "fact": "before"}),
                            TL.Evidence("BOARD", {"fen": after.fen(), "squares": ["f8"], "fact": "after"}),
                            TL.Evidence("GAME", {"plies": [0], "moves": ["e8f8"]}),
                            TL.Evidence("INFERENCE", {"reasons": {}})])
    rec = TL.Timeline(1, [idea], [ev])
    rows = {0: row(fen, "e8f8", "e8d7", label="blunder")}
    monkeypatch.setattr(CARD, "EXPLAIN_SETUP", False)
    assert CARD.build_card(rows, 0, "black", NoClaim(), depth=14, record=rec) is None
    monkeypatch.setattr(CARD, "EXPLAIN_SETUP", True)
    c = CARD.build_card(rows, 0, "black", NoClaim(), depth=14, record=rec)
    assert c["source"] == "allowed_by" and c["sentence"].startswith("This allowed White's fork Nd6")
    assert c["line"]["root"] == "after" and c["line"]["ucis"] == ["b5d6"]


def test_e4_the_shipped_switches(monkeypatch):
    """EXPLAIN-4 C: EXPLAIN_IDEAS and EXPLAIN_SETUP on; the mate sentence, a proven win and a parry show; "allowed by" shows on
    an error move with no other card (test_e3_the_allowed_card_behind_the_switch)."""
    assert CARD.EXPLAIN_IDEAS is True and CARD.EXPLAIN_SETUP is True
    c = CARD.build_card({0: row(MATE2, "d2d8", "d2d8 c8d8 d1d8", mate=2)}, 0, "white", NoClaim(), depth=14)
    assert c is not None and (c["source"], c["sentence"]) == ("good_mates", "This forces mate in 2.") and c["why"]["groups"]
    rows = {0: row(FORK, "b5c7", "b5c7 e8d7 c7a8"), 1: row(FORK_AFTER, "e8d7", "e8d7 c7a8", label="best")}
    c = CARD.build_card(rows, 0, "white", NoClaim(), depth=14)
    assert c is not None and c["source"] == "good_wins"


def test_e4_arrows_for_a_stopped_threat():
    """EXPLAIN-4 D (his M4: "the bishop and queen both threatening b2"): a parry's card draws the threat's attackers, each to its
    target, as the threat stood before the move (checked true on that board), in the threat's red, on the move's own board."""
    fen = "r3k3/8/8/8/8/8/4K3/R7 w - - 0 1"            # ...Rxa1 threatens the undefended rook; Rb1 steps out of it
    idea = TL.Idea(key="1:black:a8a1", side="black", themes=["hangingPiece"], targets=[{"square": "a1", "piece": "R"}],
                   executing={"square": "a8", "piece": "r"}, value=5.0, mate=False, line=["a8a1"],
                   fen="r3k3/8/8/8/8/8/4K3/R7 b - - 0 1", source={"run": 1, "ply": 0, "rank": "null", "source": "null"})
    ev = TL.Event(idea=idea.key, kind="PARRIED", ply=0, side="white",
                  evidence=[TL.Evidence("ENGINE", {"depth": 14, "line": ["a8a1"]})])
    rec = TL.Timeline(1, [idea], [ev])
    c = CARD.build_card({0: row(fen, "a1b1", "a1b1", label="good", cb=0, ca=0)}, 0, "white", NoClaim(), depth=14, record=rec)
    assert c is not None and c["source"] == "good_parries"
    arrows = [m for m in c["marks"] if m.get("attack")]
    assert [(m["from"], m["to"], m["color"], m["position"], m["step"], m["stood"], m["field"]) for m in arrows] == \
        [("a8", "a1", "red", "after", 0, "before", "attackers[0]")]


def test_e4_arrows_for_a_fork_after_its_first_move(monkeypatch):
    """EXPLAIN-4 D (his R5: "show what it's threatening"; R11): an "allowed by" card's line, after the tactic's first move (step
    1), draws an arrow from the tactic's piece to each piece the record names it hitting: dashed yellow at the king (a check),
    red at the rook."""
    monkeypatch.setattr(CARD, "EXPLAIN_SETUP", True)
    fen = "1r2k3/8/8/2N5/8/8/8/4K3 b - - 0 1"         # ...Kf8?? allows Nd7+, forking the king on f8 and the rook on b8
    after = chess.Board(fen)
    after.push_uci("e8f8")
    idea = TL.Idea(key="1:white:c5d7", side="white", themes=[], targets=[], executing={"square": "c5", "piece": "N"},
                   value=5.0, mate=False, line=["c5d7", "f8e7", "d7b8"], fen=after.fen(),
                   source={"run": 1, "ply": 1, "rank": 1, "source": "best",
                           "tactic": {"kind": "fork", "key": "Nd7+", "square": "d7", "targets": ["f8", "b8"]}})
    ev = TL.Event(idea=idea.key, kind="SET_UP", ply=0, side="black", actor="allowed_by", completes=True,
                  preconditions=[{"type": "P3", "rule": "P3.target", "fact": "the king stands on f8, where the line hits it"}],
                  evidence=[TL.Evidence("BOARD", {"fen": fen, "squares": ["f8"], "fact": "before"}),
                            TL.Evidence("BOARD", {"fen": after.fen(), "squares": ["f8"], "fact": "after"}),
                            TL.Evidence("GAME", {"plies": [0], "moves": ["e8f8"]}),
                            TL.Evidence("INFERENCE", {"reasons": {}})])
    rec = TL.Timeline(1, [idea], [ev])
    c = CARD.build_card({0: row(fen, "e8f8", "e8d8", label="blunder")}, 0, "black", NoClaim(), depth=14, record=rec)
    assert c is not None and c["source"] == "allowed_by"
    hits = [(m["from"], m["to"], m["color"], m["dashed"], m["step"]) for m in c["marks"] if m.get("attack")]
    assert hits == [("d7", "f8", "yellow", True, 1), ("d7", "b8", "red", False, 1)]
    assert ("c5", "d7", "red", 0) in [(m["from"], m["to"], m["color"], m["step"]) for m in c["marks"] if not m.get("attack")]


def test_e4_a_stopped_threat_arrow_is_checked_where_the_threat_stood():
    """Checker D (round 1): the "stood" branch of _keep_true. His M4: 13.c3 blocks the bishop on g7 from b2, so its arrow is
    false on the board after the move and true on the board before it, where the threat stood: kept with stood, dropped
    without."""
    before = "1k1r3r/ppp2pbp/8/1q6/8/8/PPP2PPP/1K1R3R w - - 0 13"
    mark = CARD._attack("g7", "b2", "attackers[0]", CARD.AFTER, 0, stood=CARD.BEFORE)
    assert CARD._keep_true([mark], before, "c2c3", CARD.AFTER, None) == [mark]
    plain = {k: v for k, v in mark.items() if k != "stood"}
    assert CARD._keep_true([plain], before, "c2c3", CARD.AFTER, None) == []


def test_e4_the_won_piece_gets_an_arrow_only_where_no_target_names_it():
    """Checker D (rounds 1 and 2): a discovered check whose moving piece takes the rook draws the moving piece to that rook
    (tactic.wins); a fork whose targets already name the won kind draws no arrow to another piece of that kind."""
    # White: Re1 behind the knight on e4; Black king e8, rook h1; Nf2+ uncovers the rook's check and the knight hits h1
    b = chess.Board("4k3/8/8/8/4N3/8/8/K3R2r w - - 0 1")
    tac = {"kind": "discovered check", "key": "Nf2+", "square": "f2", "targets": ["e8"]}
    hits = CARD._tactic_hits(b, "e4f2", tac, "rook", ["e4f2", "e8d7", "f2h1"])
    assert ("f2", "h1", "tactic.wins") in [(m["from"], m["to"], m["field"]) for m in hits]
    # a fork naming the rook already: Nc7+ forks e8 and a8; the knight also hits the other rook on a6: no arrow to it
    # (checker D round 3: round 2's code drew c7->a6 as tactic.wins here)
    b2 = chess.Board("r3k3/8/r7/1N6/8/8/8/4K3 w - - 0 1")
    tac2 = {"kind": "fork", "key": "Nc7+", "square": "c7", "targets": ["e8", "a8"]}
    hits2 = CARD._tactic_hits(b2, "b5c7", tac2, "rook", ["b5c7", "e8d7", "c7a8"])
    assert [m["field"] for m in hits2] == ["tactic.targets[0]", "tactic.targets[1]"]


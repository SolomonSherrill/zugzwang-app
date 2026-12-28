"""QUIET-1: the families' board facts, the verdict's order and the claims on hand-made positions (tools/quiet1). No engine: the searches a
fact needs are put in the cache by hand; no game of anyone's."""
from __future__ import annotations

import chess
import pytest

from tools.quiet1 import common as Q
from tools.quiet1 import families as F
from tools.quiet1 import verdict as V

ITALIAN = "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/2P2N2/PP1P1PPP/RNBQK2R w KQkq - 1 5"


def test_break_and_centre():
    b = chess.Board(ITALIAN)
    x = F.pawn_facts(b, "d2d4")
    assert x["centre"] and x["new"] == ["e5"]
    y = F.pawn_facts(b, "d2d3")
    assert not y["centre"] and not y["new"]
    assert F.pawn_facts(b, "e1g1") == {"pawn": False}


def test_develop():
    b = chess.Board(ITALIAN)
    assert F.develop(b, "e1g1") == {"kind": "castles"}
    assert F.develop(b, "b1a3")["kind"] == "develops"
    assert F.develop(b, "a2a3") is None
    d = F.develop(b, "d2d3")
    assert d["kind"] == "frees" and d["sq"] == "c1" and d["was"] <= 1


def test_square():
    b = chess.Board("4k3/pp3ppp/4p3/8/3P4/2N5/PP3PPP/R3K3 w Q - 0 1")
    assert F.square(b, "a1d1") is None                                   # its own pawn is on the d-file
    assert F.square(b, "a1c1")["kind"] == "open file"
    assert F.square(b, "c3e4") is None                                   # the f-pawn can still drive it away
    assert F.square(chess.Board("4k3/pp4pp/4p3/8/3P4/2N5/PP3PPP/R3K3 w Q - 0 1"), "c3e4")["kind"] == "outpost"


def test_a_passed_board_is_none_in_check():
    assert F.passed_board(chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")) is None
    assert F.passed_board(chess.Board()).turn == chess.BLACK


def test_a_threat_is_read_from_the_passed_board(monkeypatch):
    p0 = chess.Board(ITALIAN)
    a = F.after(p0, "d2d4")
    p = F.passed_board(a)
    monkeypatch.setattr(Q, "_cache", {f"{p.fen()}||": {"cp": 300, "mate": None, "pv": ["d4c5", "g8f6", "e1g1"]}})
    t = F.threat(a, p0)
    assert t["move"] == "d4c5" and t["net"] >= 2 and t["targets"] == [chess.C5]


def test_a_search_that_is_not_in_the_cache_is_refused():
    with pytest.raises(LookupError):
        Q.search(chess.Board("8/8/8/8/8/k7/8/K6R w - - 0 1"))


def item(**f):
    base = {"tempo": {"b": None, "p": None}, "develop": {"b": None, "p": None}, "pawn": {"b": {"pawn": False}, "p": {"pawn": False}},
            "square": {"b": None, "p": None}, "driven": None,
            "stop": {"r": "a7a6", "r_san": "5... a6", "capture": False, "illegal": False, "worse": 0.0, "without": 0.0}}
    return {"fen": ITALIAN, "a": ["d2d4", "e5d4"], "b": ["a2a3", "a7a6"], "y": 0.1, "phase": "opening", "f": {**base, **f}}


def test_nothing_holds_is_silent():
    assert V.holds(item()) == [] and V.verdict(item()) is None


def test_a_family_both_moves_have_does_not_hold():
    d = {"kind": "develops", "piece": "knight", "sq": "b1"}
    assert V.holds(item(develop={"b": d, "p": None})) == ["develop"]
    assert V.holds(item(develop={"b": d, "p": d})) == []


def test_a_break_is_silent_where_the_played_move_lost_much():
    p = {"b": {"pawn": True, "new": ["e5"], "centre": True}, "p": {"pawn": True, "new": []}}
    r = {**item(pawn=p), "fen": "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR w KQkq - 2 3", "a": ["d2d4", "e5d4"], "b": ["a2a3", "a7a6"]}
    assert V.verdict({**r, "y": 0.06}) == "break"
    assert V.verdict({**r, "y": 0.12}) is None
    assert V.verdict({**r, "y": 0.06, "phase": "endgame"}) is None


def test_the_bishop_clause_is_dropped_where_the_played_move_opens_it_too():
    b = chess.Board()
    assert V.opened(b, "e2e4") == "f1"
    r = {"fen": b.fen(), "a": ["e2e4"], "b": ["e2e3"], "f": {"develop": {"b": None}, "pawn": {"b": {"centre": False}}}}
    assert V.also(r, "break") == ""
    assert V.also({**r, "b": ["a2a3"]}, "break") == "opens the way for the bishop on f1"


def test_every_claim_names_both_moves():
    r = item(pawn={"b": {"pawn": True, "new": ["e5"], "centre": True}, "p": {"pawn": True}},
             develop={"b": {"kind": "castles"}, "p": None}, square={"b": {"kind": "open file", "piece": "rook", "sq": "d1"}, "p": None})
    for fam in ("break", "centre", "develop", "square", "stop"):
        c = V.claim(r, fam)
        assert "5. d4" in c and "5. a3" in c

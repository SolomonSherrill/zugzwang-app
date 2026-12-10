"""WHY-NOW-2 (EXPLANATIONS.md "WHY-NOW-2", Y3 and Y4): the core's sentence (`zugzwang/core/why_now/`), on constructed positions and on his
positions by FEN and move (no engine, no database). The named items: his WHY-NOW read's #1, #2, #5, #8, #16, #19, #20 and WHY-NOW round 2's
items 23, 28, 30, 32, 40, 57 (game ids and plies in review/scratch/whynow2/cases.md). With `rules.FIXES` off, round 2's sentences."""
from __future__ import annotations

import chess
import pytest

from zugzwang import config
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.why_now import change as CH
from zugzwang.core.why_now import rules
from zugzwang.core.why_now import run as RUN
from zugzwang.core.why_now import sentence as SE
from zugzwang.core.why_now import tactic as TC
from zugzwang.core.why_now import verdict as V

ITEMS = {
    "r2 23": dict(prev_fen="rnbqk1nr/ppppppbp/6p1/8/8/2NP4/PPP1PPPP/R1BQKBNR w KQkq - 2 3", prev_uci="b2b3", fen="rnbqk1nr/ppppppbp/6p1/8/8/1PNP4/P1P1PPPP/R1BQKBNR b KQkq - 0 3",
        uci="g7c3", line=["g7c3","c1d2","c3g7","e2e4","c7c5","f2f4","b8c6","f1e2","d7d5","e4e5","g8h6","g1f3"], kind="C",
        tactic={"kind":"fork","i":0,"piece":3,"square":18,"targets":[[4,6],[0,4]]}, gain={"net":3,"took":["n"],"gave":[],"move":"3... Bxc3+","index":0,"by_captures":True}, mate_n=None,
        r2="Their 3. b3 took the pawn off b2, where it guarded the knight on c3, so 3... Bxc3+ would have forked the king and the rook.", now="Their 3. b3 left the knight on c3 unprotected, so 3... Bxc3+ would have taken the knight on c3 and hit the rook on a1.", silent=None, marks={"their":"b2b3","red":["a1"],"yellow":None,"check":[["c3","e1"]]}),
    "r2 28": dict(prev_fen="r1bqk1nr/p2pppbp/2p3p1/4P3/8/2N5/PPP1BPPP/R1BQK2R w KQkq - 1 9", prev_uci="c3a4", fen="r1bqk1nr/p2pppbp/2p3p1/4P3/N7/8/PPP1BPPP/R1BQK2R b KQkq - 2 9",
        uci="d8a5", line=["d8a5","c2c3","a5e5","e1g1","e5c7","b2b4","g8h6","f1e1","e8g8","c1g5","h6f5"], kind="G",
        tactic={"kind":"fork","i":0,"piece":5,"square":32,"targets":[[4,6],[24,2]]}, gain={"net":1,"took":["p"],"gave":[],"move":"10... Qxe5","index":2,"by_captures":True}, mate_n=None,
        r2="Their 9. Na4 opened the diagonal for your queen on a5, so 9... Qa5+ now forks the king and the knight.", now=None, silent="no gain to say", marks=None),
    "r2 30": dict(prev_fen="rnb4r/pk2n2p/2p2p2/Bp2p1p1/4P3/1B3N2/PPPR1PPP/R5K1 b - - 5 14", prev_uci="h8d8", fen="rnbr4/pk2n2p/2p2p2/Bp2p1p1/4P3/1B3N2/PPPR1PPP/R5K1 w - - 6 15",
        uci="a5d8", line=["a5d8","e7g6","d8f6","b8d7","f6g5","d7c5","a1e1","c5b3","a2b3","c8g4","f3h4","g6f4"], kind="C",
        tactic={"kind":"skewer","i":0,"capture":2,"piece":3,"square":59,"front":2,"back":1}, gain={"net":7,"took":["r","p","p"],"gave":[],"move":"17. Bxg5","index":4,"by_captures":True}, mate_n=None,
        r2="Their 14... Rd8 put the rook on d8, so 15. Bxd8 would have skewered the knight and the pawn.", now="Their 14... Rd8 put the rook where 15. Bxd8 would have won it.", silent=None, marks={"their":"h8d8","red":[],"yellow":None,"check":[]}),
    "r2 32": dict(prev_fen="4r1k1/1pp2ppp/p7/8/2q2BP1/2Pb3P/P5PK/3R1Q2 w - - 3 26", prev_uci="f1f3", fen="4r1k1/1pp2ppp/p7/8/2q2BP1/2Pb1Q1P/P5PK/3R4 b - - 4 26",
        uci="d3e2", line=["d3e2","d1e1","g7g5","f4g5","e2f3","e1e8","g8g7","g2f3","c4b5","g5h6","g7h6","e8g8"], kind="C",
        tactic={"kind":"fork","i":0,"piece":3,"square":12,"targets":[[21,5],[3,4]]}, gain={"net":5,"took":["q"],"gave":["b","p"],"move":"28... Bxf3","index":4,"by_captures":True}, mate_n=None,
        r2="Their 26. Qf3 put the queen on f3, so 26... Be2 would have forked the queen and the rook.", now=None, silent="fork already there", marks=None),
    "r2 40": dict(prev_fen="q3k1r1/4b2p/p4p1B/5p2/1p1P4/1R3P2/P1P1R1PP/3Q2K1 b - - 0 27", prev_uci="a8f3", fen="4k1r1/4b2p/p4p1B/5p2/1p1P4/1R3q2/P1P1R1PP/3Q2K1 w - - 0 28",
        uci="e2e7", line=["e2e7","e8e7","d1f3","f5f4","h6f4","g8d8","f3b7","e7e6","b3e3","e6f5","f4h6","b4b3"], kind="G",
        tactic={"kind":"discovered","i":0,"check":False,"capture":2,"victim":5,"victim_square":21,"by":5}, gain={"net":8,"took":["q","b","p"],"gave":["r"],"move":"30. Bxf4","index":4,"by_captures":True}, mate_n=None,
        r2="Their 27... Qxf3 put the queen on f3, so 28. Rxe7+ now uncovers an attack on the queen.", now="Their 27... Qxf3 put the queen on f3, so 28. Rxe7+ now uncovers an attack on the queen.", silent=None, marks={"their":"a8f3","red":["f3"],"yellow":None,"check":[["e7","e8"]]}),
    "r2 57": dict(prev_fen="2kr4/pqp4p/4pQ2/1b6/2NP4/1P6/P4PPP/2R2RK1 b - - 2 21", prev_uci="d8g8", fen="2k3r1/pqp4p/4pQ2/1b6/2NP4/1P6/P4PPP/2R2RK1 w - - 3 22",
        uci="c4d6", line=["c4d6","c8b8","d6b7","b5f1","g1f1","b8b7","f1e2","g8c8","f6f7","b7a8","c1c7","a8b8"], kind="G",
        tactic={"kind":"pin","i":0,"pinned":1,"square":50,"piece":4,"from":2}, gain={"net":7,"took":["q","b"],"gave":["r"],"move":"23. Nxb7","index":2,"by_captures":True}, mate_n=None,
        r2="Their 21... Rg8 took the rook off d8, where it guarded d6, so 22. Nd6+ now pins the pawn to the king.", now=None, silent="no gain to say", marks=None,
        # D: B's plain gain, silent with D_FIXES on (something given back: "for a rook"); test_d_plain_gain_with_something_given_back
        b_now="Their 21... Rg8 took away a guard of d6, so 22. Nd6+ now wins a queen and a bishop for a rook.",
        b_marks={"their":"d8g8","red":["b7"],"yellow":None,"check":[["d6","c8"]]}),
    "read 1 (WN3)": dict(prev_fen="r2r2k1/pp3ppp/8/3np3/2p5/4BP2/PP1R3P/3R2K1 b - - 0 22", prev_uci="d5e3", fen="r2r2k1/pp3ppp/8/4p3/2p5/4nP2/PP1R3P/3R2K1 w - - 0 23",
        uci="d2d8", line=["d2d8","a8d8","d1d8"], kind="G",
        tactic={"kind":"mate","i":0,"n":2,"pattern":"back rank"}, gain=None, mate_n=2,
        r2="Their 22... Nxe3 opened the d-file for your rook on d2, so 23. Rxd8+ now mates in 2 on the back rank.", now="Their 22... Nxe3 opened the d-file for your rook on d2, so 23. Rxd8+ now mates in 2 on the back rank.", silent=None, marks={"their":"d5e3","red":[],"yellow":"d5","check":[["d8","g8"]]}),
    "read 2 (WN1)": dict(prev_fen="r2qr1k1/ppp2ppp/3p4/8/1P1Nn3/P6P/R1PP1PP1/3Q1RK1 w - - 1 16", prev_uci="d2d3", fen="r2qr1k1/ppp2ppp/3p4/8/1P1Nn3/P2P3P/R1P2PP1/3Q1RK1 b - - 0 16",
        uci="e4c3", line=["e4c3","d1a1","c3a2","a1a2","d8f6","a2a1","e8e7","d4b3","f6e6","a1d4","a8e8","b3a5"], kind="G",
        tactic={"kind":"fork","i":0,"piece":2,"square":18,"targets":[[3,5],[8,4]]}, gain={"net":2,"took":["r"],"gave":["n"],"move":"17... Nxa2","index":2,"by_captures":True}, mate_n=None,
        r2="Their 16. d3 took the pawn off d2, where it guarded c3, so 16... Nc3 now forks the queen and the rook.", now="Their 16. d3 left c3 unguarded, so 16... Nc3 now forks the queen and the rook.", silent=None, marks={"their":"d2d3","red":["d1","a2"],"yellow":None,"check":[]}),
    "read 5": dict(prev_fen="r3k1nr/1b3ppp/p1n5/1p1QN3/8/1Bq1B3/P1P2PPP/R3R1K1 b kq - 0 15", prev_uci="c6e5", fen="r3k1nr/1b3ppp/p7/1p1Qn3/8/1Bq1B3/P1P2PPP/R3R1K1 w kq - 0 16",
        uci="d5b7", line=["d5b7","c3c6","b3f7","e8f8","f7d5","c6b7","d5b7","a8b8","e3c5","g8e7","e1e5","b8b7"], kind="G",
        tactic={"kind":"discovered","i":0,"check":False,"capture":2,"victim":1,"victim_square":53,"by":3}, gain={"net":4,"took":["b","p"],"gave":[],"move":"17. Bxf7+","index":2,"by_captures":True}, mate_n=None,
        r2="Their 15... Nxe5 opened the diagonal for your queen on d5, so 16. Qxb7 now uncovers an attack on the pawn.", now="Their 15... Nxe5 opened the diagonal for your queen on d5, so 16. Qxb7 now takes the bishop on b7 and hits the rook on a8.", silent=None, marks={"their":"c6e5","red":["a8"],"yellow":"c6","check":[]}),
    "read 8": dict(prev_fen="8/6pp/3k4/8/1bR5/5P2/P5PP/7K b - - 2 36", prev_uci="b4c3", fen="8/6pp/3k4/8/2R5/2b2P2/P5PP/7K w - - 3 37",
        uci="c4c3", line=["c4c3","g7g5","c3d3","d6e5","d3e3","e5d4","e3e1","g5g4","f3f4","g4g3","h2h3","d4d3"], kind="G",
        tactic={"kind":"hanging","i":0,"victim":3,"square":18}, gain={"net":3,"took":["b"],"gave":[],"move":"37. Rxc3","index":0,"by_captures":True}, mate_n=None,
        r2="Their 36... Bc3 put the bishop on c3, so 37. Rxc3 now wins the bishop on c3.", now="Their 36... Bc3 put the bishop where 37. Rxc3 wins it.", silent=None, marks={"their":"b4c3","red":[],"yellow":None,"check":[]}),
    "read 16": dict(prev_fen="r1q3k1/5pbp/b2p2p1/2pP4/2P1Pp2/1P3N1P/1Q3PP1/R4NK1 w - - 0 25", prev_uci="b2c3", fen="r1q3k1/5pbp/b2p2p1/2pP4/2P1Pp2/1PQ2N1P/5PP1/R4NK1 b - - 1 25",
        uci="g7c3", line=["g7c3","a1a2","a6b7","a2a8","c8a8","f1d2","c3d2","f3d2","g8g7","e4e5","a8a1","g1h2"], kind="G",
        tactic={"kind":"hanging","i":0,"victim":5,"square":18}, gain={"net":9,"took":["q"],"gave":[],"move":"25... Bxc3","index":0,"by_captures":True}, mate_n=None,
        r2="Their 25. Qc3 put the queen on c3, so 25... Bxc3 now wins the queen on c3.", now="Their 25. Qc3 put the queen on the same diagonal as your bishop on g7, so 25... Bxc3 now wins the queen.", silent=None, marks={"their":"b2c3","red":[],"yellow":None,"check":[]}),
    "read 19": dict(prev_fen="2r3k1/Q4pp1/3p3p/2p1p3/1pK1P3/3P4/5P2/3q4 w - - 2 36", prev_uci="c4d5", fen="2r3k1/Q4pp1/3p3p/2pKp3/1p2P3/3P4/5P2/3q4 b - - 3 36",
        uci="d1b3", line=["d1b3","d5d6","b3e6"], kind="G",
        tactic={"kind":"mate","i":0,"n":2,"pattern":None}, gain=None, mate_n=2,
        r2="Their 36. Kd5 took the king off c4, where it guarded b3, so 36... Qb3+ now mates in 2.", now="Their 36. Kd5 left b3 unguarded, so 36... Qb3+ now mates in 2.", silent=None, marks={"their":"c4d5","red":[],"yellow":None,"check":[["b3","d5"]]}),
    "read 20": dict(prev_fen="4k3/6pp/b5n1/2b1p3/4P1r1/5P1P/P2B2PR/NN2K3 b - - 4 26", prev_uci="g4g5", fen="4k3/6pp/b5n1/2b1p1r1/4P3/5P1P/P2B2PR/NN2K3 w - - 5 27",
        uci="d2g5", line=["d2g5","h7h6","a1b3","c5g1","h2h1","g1a7","b1c3","h6g5","g2g3","e8f7","c3d5","g5g4"], kind="G",
        tactic={"kind":"hanging","i":0,"victim":4,"square":38}, gain={"net":5,"took":["r"],"gave":[],"move":"27. Bxg5","index":0,"by_captures":True}, mate_n=None,
        r2="Their 26... Rg5 put the rook on g5, so 27. Bxg5 now wins the rook on g5.", now="Their 26... Rg5 put the rook where 27. Bxg5 wins it.", silent=None, marks={"their":"g4g5","red":[],"yellow":None,"check":[]}),
}


def _say(c: dict) -> dict:
    b0 = chess.Board(c["prev_fen"])
    u = chess.Move.from_uci(c["prev_uci"])
    p_now = chess.Board(c["fen"])
    m = chess.Move.from_uci(c["uci"])
    line = EV1.make_line(c["fen"], c["line"], p_now.turn)
    mate_n = c["mate_n"] if c["tactic"]["kind"] == "mate" and c["mate_n"] and c["mate_n"] > 0 else None
    return SE.say(b0, u, p_now, m, c["tactic"], line, c["gain"], past=c["kind"] == "C", mate_n=mate_n,
                  pb=V.null_board(c["prev_fen"]))


@pytest.fixture
def whynow2_rules(monkeypatch):
    """WHY-NOW-2's rules as its items were written: SHIP-1's Z1 and Z2 off (tests/whynow2/test_ship1.py tests them on)"""
    monkeypatch.setattr(rules, "HITS_WON", False)
    monkeypatch.setattr(rules, "GREY_ONLY_NEW", False)


@pytest.mark.parametrize("name", sorted(ITEMS))
def test_each_item_with_the_fixes(name, whynow2_rules):
    c = ITEMS[name]
    r = _say(c)
    assert r.get("sentence") == c["now"]
    assert r.get("silent") == c["silent"]
    if c["now"]:
        assert r["marks"] == c["marks"]


@pytest.mark.parametrize("name", sorted(ITEMS))
def test_each_item_without_the_fixes_is_round_2(name, monkeypatch):
    monkeypatch.setattr(rules, "FIXES", False)
    assert _say(ITEMS[name]).get("sentence") == ITEMS[name]["r2"]


def test_fix_1_a_slider_is_named_where_it_stands_now(monkeypatch):
    # round 2's item 28: "opened the diagonal for your queen on a5" with the queen on d8 (it reaches a5 later in the line). The item is
    # silent with the fixes by fix 2 (the line nets a pawn); fix 1 itself is in change.name: no "line" kind by a later square.
    c = ITEMS["r2 28"]
    assert c["r2"].startswith("Their 9. Na4 opened the diagonal for your queen on a5")
    assert c["now"] is None and c["silent"] == "no gain to say"
    b0 = chess.Board(c["prev_fen"])
    u = chess.Move.from_uci(c["prev_uci"])
    line = EV1.make_line(c["fen"], c["line"], chess.Board(c["fen"]).turn)
    assert [f["kind"] for f in CH.name(b0, u, line, c["tactic"])] == ["put"]
    monkeypatch.setattr(rules, "FIXES", False)
    fits = CH.name(b0, u, line, c["tactic"])
    assert [f["kind"] for f in fits] == ["line", "put"] and chess.square_name(fits[0]["q"]) == "a5"


def test_fix_2_the_tactic_named_is_the_one_that_wins():
    # round 2's item 30: a rook taken, named a skewer; item 23: a knight taken, named a fork of the king and the rook
    assert "skewer" not in ITEMS["r2 30"]["now"] and ITEMS["r2 30"]["now"].endswith("would have won it.")
    assert "fork" not in ITEMS["r2 23"]["now"] and "taken the knight on c3" in ITEMS["r2 23"]["now"]
    # round 2's item 57: a pin of a pawn named where the line wins the queen: the plain gain (B; silent since D)
    assert ITEMS["r2 57"]["b_now"].endswith("now wins a queen and a bishop for a rook.")


def test_d_plain_gain_with_something_given_back(monkeypatch):
    """D (the markers: plain gains 0 of 4 true): "wins X for Y" is not said; with rules.D_FIXES off, B's sentence and marks."""
    c = ITEMS["r2 57"]
    assert _say(c) == {"silent": "no gain to say"}
    monkeypatch.setattr(rules, "D_FIXES", False)
    r = _say(c)
    assert r["sentence"] == c["b_now"] and r["marks"] == c["b_marks"]


def test_d_a_promotion_on_the_line_stops_a_plain_gain():
    from zugzwang.core.why_now.sentence import promotes
    ln = EV1.make_line("7k/1P6/8/8/8/8/8/K7 w - - 0 1", ["b7b8q", "h8h7"], chess.WHITE)
    assert promotes(ln, {"i": 0})
    ln2 = EV1.make_line("7k/8/1P6/8/8/8/8/K7 w - - 0 1", ["b6b7", "h8h7"], chess.WHITE)
    assert not promotes(ln2, {"i": 0})


def test_fix_3_no_now_for_a_fork_already_there():
    assert ITEMS["r2 32"]["silent"] == "fork already there"


def test_fix_4_his_5_names_the_rook_too():
    assert ITEMS["read 5"]["now"].endswith("so 16. Qxb7 now takes the bishop on b7 and hits the rook on a8.")
    assert ITEMS["read 5"]["marks"]["red"] == ["a8"]


def test_fix_5_his_16_the_line_already_held():
    assert ITEMS["read 16"]["now"] == ("Their 25. Qc3 put the queen on the same diagonal as your bishop on g7, so 25... Bxc3 now wins "
                                       "the queen.")


def test_fix_6_his_19_and_wn1_said_short():
    assert ITEMS["read 19"]["now"] == "Their 36. Kd5 left b3 unguarded, so 36... Qb3+ now mates in 2."
    assert ITEMS["read 2 (WN1)"]["now"] == "Their 16. d3 left c3 unguarded, so 16... Nc3 now forks the queen and the rook."
    assert ITEMS["read 2 (WN1)"]["marks"] == {"their": "d2d3", "red": ["d1", "a2"], "yellow": None, "check": []}


def test_fix_7_his_8_and_20_one_short_clause():
    assert ITEMS["read 8"]["now"] == "Their 36... Bc3 put the bishop where 37. Rxc3 wins it."
    assert ITEMS["read 20"]["now"] == "Their 26... Rg5 put the rook where 27. Bxg5 wins it."


def test_wn3_unchanged_with_the_yellow_square_where_their_piece_left():
    c = ITEMS["read 1 (WN3)"]
    assert c["now"] == c["r2"]
    assert c["marks"] == {"their": "d5e3", "red": [], "yellow": "d5", "check": [["d8", "g8"]]}     # E: Rxd8+'s check, as today's


# ── constructed positions (WHY-NOW's, on the core) ────────────────────────────────────────────────────────────────────────

def _read(b0_fen: str, u: str, line: list[str], sc: float = 50.0):
    b0 = chess.Board(b0_fen)
    p_now = b0.copy()
    p_now.push(chess.Move.from_uci(u))
    ln = EV1.make_line(p_now.fen(), line, p_now.turn)
    t, g = TC.winning(ln, sc)
    return b0, chess.Move.from_uci(u), p_now, ln, TC.to_json(t), g


# R15's shape: their knight leaves f6, where it guarded h7; the queen and bishop battery now mates on h7.
DEFENDER = "5rk1/5ppp/5n2/8/8/3Q4/8/1B4K1 b - - 0 17"
# their knight leaves d1 and opens the first rank: the rook on a1 takes the rook on h1.
LINE = "K6k/8/8/8/8/8/8/R2n3r b - - 0 30"
# their queen goes to a8, where the knight on b5 forks it with the king.
PUT = "3qk3/8/8/1N6/8/8/8/4K3 b - - 0 20"


def test_mate_with_the_guard_left_short_and_round_2():
    b0, u, p_now, ln, t, g = _read(DEFENDER, "f6d7", ["d3h7"])
    r = SE.say(b0, u, p_now, ln.moves[0], t, ln, g, past=False, mate_n=1)
    # the king on g8 still guards h7: "took away a guard", never "unguarded" (fix 6)
    assert r["sentence"] == "Their 17... Nd7 took away a guard of the pawn on h7, so 18. Qxh7# is now mate."
    assert r["marks"] == {"their": "f6d7", "red": [], "yellow": None, "check": [["h7", "g8"]]}  # h7 is his move's own square
    assert SE.say(b0, u, p_now, ln.moves[0], t, ln, g, past=True, mate_n=1)["sentence"].endswith("would have been mate.")
    assert SE.say(b0, u, p_now, ln.moves[0], t, ln, g, past=False, mate_n=None) == {"silent": "no mate in the fresh search"}


def test_mate_round_2_words(monkeypatch):
    monkeypatch.setattr(rules, "FIXES", False)
    b0, u, p_now, ln, t, g = _read(DEFENDER, "f6d7", ["d3h7"])
    assert SE.say(b0, u, p_now, ln.moves[0], t, ln, g, past=False, mate_n=1)["sentence"] == \
        "Their 17... Nd7 took the knight off f6, where it guarded the pawn on h7, so 18. Qxh7# is now mate."


def test_a_line_opened_with_the_changed_square_yellow():
    b0, u, p_now, ln, t, g = _read(LINE, "d1b2", ["a1h1"])
    r = SE.say(b0, u, p_now, ln.moves[0], t, ln, g, past=False)
    assert r["sentence"] == "Their 30... Nb2 opened the first rank for your rook on a1, so 31. Rxh1+ now wins the rook on h1."
    assert r["marks"] == {"their": "d1b2", "red": [], "yellow": "d1", "check": [["h1", "h8"]]}


def test_the_fork_names_every_target_and_the_guard_left():
    b0, u, p_now, ln, t, g = _read(PUT, "d8a8", ["b5c7", "e8d7", "c7a8"])
    r = SE.say(b0, u, p_now, ln.moves[0], t, ln, g, past=False)
    assert r["sentence"] == "Their 20... Qa8 left c7 unguarded, so 21. Nc7+ now forks the king and the queen."
    assert r["marks"]["red"] == ["a8"]                                           # the queen; never the king


def test_a_fork_that_wins_only_a_pawn_is_not_said():
    w = {"j": 2, "sq": chess.D5, "type": chess.PAWN, "net": 1, "took": ["p"], "gave": [], "plain_ok": True}
    assert not SE.names_won({"kind": "fork", "i": 0, "targets": [[chess.E8, chess.KING], [chess.A8, chess.QUEEN]]}, w)
    b0, u, p_now, ln, t, g = _read(PUT, "d8a8", ["b5c7", "e8d7", "c7a8"])
    assert SE.say(b0, u, p_now, ln.moves[0], t, ln, {**g, "net": 1}, past=False)["silent"] == "no gain to say"


def test_halves_and_order_are_whynows():
    from tools.whynow2 import common as C2
    assert C2.half("abc") == C2.half("abc")
    assert C2.item_order("g", 3, "G") != C2.item_order("g", 3, "C")


def test_the_switch_is_on_in_every_build():
    """SHIP-1 Z4 (his read passed both sets): both sets in every build, a packaged (frozen) one too."""
    assert config.WHY_NOW_SETS == frozenset({"G", "C"})
    assert 'WHY_NOW_SETS: frozenset = frozenset({"G", "C"})\n' in __import__("pathlib").Path(config.__file__).read_text()


def test_the_verdict_and_the_null_board_are_round_2s():
    assert V.verdict(0.30, 0.0, False, False, 0, 0, wp_now=0.90, wp_before=0.88) == "already"
    assert V.verdict(0.30, 0.0, False, False, 0, 0, wp_now=0.90, wp_before=0.40) == "fails"
    assert V.null_board("4k3/8/8/8/8/8/8/4RK2 b - - 0 1") is None


def test_judge_end_to_end_with_a_stub_search():
    """run.judge with searches given: illegal before their move (the knight's square was theirs), said."""
    fen0 = "K6k/8/8/8/8/8/8/R2n3r b - - 0 30"
    it = {"prev_fen": fen0, "prev_uci": "d1b2", "fen": "K6k/8/8/8/8/8/1n6/R6r w - - 1 31", "uci": "a1h1", "line": ["a1h1"],
          "kind": "G"}
    it.update(RUN.read_line(it["fen"], it["line"], 50.0))

    def search(_board, move=None):
        return {"cp": 900, "mate": None, "pv": [move.uci() if move else "a1h1"]}
    out = RUN.judge(it, search)
    assert out["verdict"] == "illegal"
    assert out["sentence"].startswith("Their 30... Nb2 opened the first rank")


def test_the_fixes_change_no_change_kind():
    b0, u, _, ln, t, _ = _read(PUT, "d8a8", ["b5c7", "e8d7", "c7a8"])
    assert [f["kind"] for f in CH.name(b0, u, ln, t)] == ["defender", "put"]


# ── C: the mate length from the stored score (the corpus check: review/scratch/whynow2/c_corpus.out) ──

def test_stored_mate_counts_his_moves():
    from zugzwang.core.why_now.run import stored_mate
    assert stored_mate("G", 0, True) == 1               # his move mates: the board is checkmated (the row stores 0, "terminal")
    assert stored_mate("G", 2, False) == 3              # ply N's score after his move counts the moves after it
    assert stored_mate("G", -3, False) is None          # a mate against him
    assert stored_mate("G", None, False) is None
    assert stored_mate("C", 3, False) == 3              # ply N's score before the move
    assert stored_mate("C", None, False) is None


def test_mate_length_prefers_the_stored_score():
    from zugzwang.core.why_now.run import mate_length
    mate = {"kind": "mate", "i": 0}
    # the corpus's one contradiction: the fresh depth-14 search said mate in 4, the stored score mate in 3
    assert mate_length({"stored_mate": 3}, mate, 4) == (3, None)
    assert mate_length({"stored_mate": None}, mate, 4) == (None, "no mate in the stored score")
    assert mate_length({}, mate, 4) == (4, None)        # no stored rows given: round 2's rule, the fresh search
    assert mate_length({}, mate, -2) == (None, None)
    assert mate_length({"stored_mate": 3}, {"kind": "fork", "i": 0}, None) == (None, None)


BACK_RANK = {"prev_fen": "6k1/5ppp/8/n7/8/8/8/R5K1 b - - 0 30", "prev_uci": "a5c4", "fen": "6k1/5ppp/8/8/2n5/8/8/R5K1 w - - 1 31",
             "uci": "a1a8", "line": ["a1a8"], "kind": "G"}


def _mate_search(_board, move=None):
    return {"cp": None, "mate": 1, "pv": [move.uci() if move else "a1a8"]}


def test_judge_says_the_stored_mate_and_is_silent_without_one():
    """run.judge with the stored mate given (C): said with it, silenced where the stored score has no mate for him."""
    it = dict(BACK_RANK)
    it.update(RUN.read_line(it["fen"], it["line"], 50.0))
    assert it["tactic"]["kind"] == "mate"
    said = RUN.judge({**it, "stored_mate": 1}, _mate_search)
    assert said["verdict"] == "illegal"
    assert said["sentence"].startswith("Their 30... Nc4") and "is now mate" in said["sentence"]
    silent = RUN.judge({**it, "stored_mate": None}, _mate_search)
    assert silent["silent"] == "no mate in the stored score" and "sentence" not in silent
    fresh = RUN.judge(it, _mate_search)                 # no stored rows given: round 2's rule
    assert fresh["sentence"] == said["sentence"]


def test_a_deflection_is_not_a_discovered_attack():
    """C: after 25. Qxb5 their knight on d4 still blocks the d-file; the rook on d1 hits d8 only once Nxb5 moves it (a deflection)."""
    from zugzwang.core.why_now.sentence import uncovered
    b = chess.Board("3r2k1/p1p3pp/8/1q6/3nN3/1P1Q4/P4PPP/3R1RK1 w - - 1 25")
    m = chess.Move.from_uci("d3b5")
    b.push(m)
    t = {"kind": "discovered", "i": 0, "check": False, "capture": 2, "victim": chess.ROOK, "victim_square": chess.D8, "by": chess.QUEEN}
    assert not uncovered(t, b, m, chess.WHITE)
    # the same with no knight on d4: the queen's move uncovers the rook on d1
    b2 = chess.Board("3r2k1/p1p3pp/8/1q6/4N3/1P1Q4/P4PPP/3R1RK1 w - - 1 25")
    b2.push(m)
    assert uncovered(t, b2, m, chess.WHITE)


def test_corpus_reads_captures_past_a_promotion():
    from tools.whynow2.corpus import line_net
    # 1. e7xf8=Q takes the rook: the net is not read (a promotion), the capture is
    net, caps = line_net("5r1k/4P3/8/8/8/8/8/4K3 w - - 0 1", ["e7f8q"])
    assert net is None
    assert caps == [(chess.F8, chess.ROOK, True)]


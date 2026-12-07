"""COST-1 C: the fixed templates per kind (EXPLANATIONS.md "COST-1", P8) on constructed positions. No engine: the end's score is a
stub (cp from the side to move's view)."""
from __future__ import annotations

import chess

from tools.cost1 import cards as CA
from tools.cost1 import events as EV
from tools.cost1.run import _line_json


def ucis(fen, sans):
    b = chess.Board(fen)
    out = []
    for s in sans:
        m = b.parse_san(s)
        out.append(m.uci())
        b.push(m)
    return out


def line(fen, sans, x, cp=None):
    rd = EV.read_line(EV.make_line(fen, ucis(fen, sans), x), (lambda _b: (cp, None)) if cp is not None else None)
    return _line_json(rd)


TRADE = "3r4/pp2kppp/8/8/8/1P6/P4PPP/3R2K1 w - - 0 30"
HANG = "6k1/pp1n1ppp/8/8/8/8/PPP2PPP/3R2K1 w - - 0 20"
MATE = "6k1/5ppp/8/q7/8/8/5PPP/4R1K1 w - - 0 30"


def item(fen, uci, lines, kinds=("G",), today=None, **kw):
    return {"fen": fen, "uci": uci, "lines": lines, "kinds": list(kinds), "today": today, **kw}


def test_good_move_material_later_with_its_move():
    ln = line(HANG, ["h3", "Kf8", "Rxd7"], chess.WHITE, cp=-400)
    it = item(HANG, ln["ucis"][0], {"own": ln})
    assert CA.new_sentences(it, "G") == ["20. h3 wins a knight a move later (21. Rxd7)."]
    assert CA.card(it, "G") == "20. h3 wins a knight a move later (21. Rxd7)."


def test_good_move_pawn_ending_and_its_result_only_beyond_the_band():
    won = line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"], chess.WHITE, cp=250)
    assert CA.new_sentences(item(TRADE, won["ucis"][0], {"own": won}), "G") == \
        ["30. Rxd8 trades the rooks into a pawn ending you win."]
    unclear = line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"], chess.WHITE, cp=150)
    assert CA.new_sentences(item(TRADE, unclear["ucis"][0], {"own": unclear}), "G") == []    # no result: not said


def test_mistake_punishment_names_the_opponent_and_the_missed_line_says_instead():
    # his move 30. Kf1 (a "mistake" here by construction); the punishment is Black's line, the missed line White's
    fen = TRADE.replace(" w ", " w ")
    punish = line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"], chess.BLACK, cp=250)   # read as Black's line: the end -2.50 for Black
    missed = line(TRADE, ["Rxd8", "Kxd8", "Kf1", "Ke7"], chess.WHITE, cp=250)
    it = item(fen, punish["ucis"][0], {"punish": punish, "missed": missed}, kinds=("M",))
    assert CA.new_sentences(it, "M") == ["30. Rxd8 was better: it trades the rooks into a pawn ending you win."]
    it["today"] = "This drops a pawn."
    assert CA.new_sentences(it, "M") == ["Instead, 30. Rxd8 trades the rooks into a pawn ending you win."]


def test_missed_chance_names_their_mistake_in_the_past_form():
    ln = line(HANG, ["h3", "Kf8", "Rxd7"], chess.WHITE, cp=-400)
    prev = "6k1/pp1n1ppp/8/8/8/8/PPP2PPP/3R2K1 b - - 0 19"
    it = item(HANG, "g2g3", {"missed": ln}, kinds=("C",), prev_fen=prev.replace("6k1", "5k2"), prev_uci="f8g8",
              prev_label="mistake")
    assert CA.new_sentences(it, "C") == ["Their 19... Kg8 was a mistake: 20. h3 would have won a knight a move later (21. Rxd7)."]


def test_mate_alone_and_a_threat_with_its_move():
    m = line(MATE, ["h3", "Qa6", "Re8#"], chess.WHITE)
    assert CA.new_sentences(item(MATE, m["ucis"][0], {"own": m}), "G") == ["30. h3 mates in 2."]
    thr = "6k1/5ppp/1n6/8/8/8/5PPP/R5K1 w - - 0 30"
    t = line(thr, ["h3", "Na4", "Re1", "h6"], chess.WHITE)
    assert CA.new_sentences(item(thr, t["ucis"][0], {"own": t}), "G") == \
        ["30. h3 leads to a mate threat (31. Re1, threatening Re8#)."]


def test_named_events_are_not_said_again_and_a_trap_takes_the_material():
    ln = line(HANG, ["h3", "Kf8", "Rxd7"], chess.WHITE, cp=-400)
    for e in ln["events"]:
        e["named"] = EV.named(EV.Event(e["kind"], e["index"], e), "Rxd7 wins the knight on d7.")
    assert CA.new_sentences(item(HANG, ln["ucis"][0], {"own": ln}, today="Rxd7 wins the knight on d7."), "G") == []
    trap = "6k1/5ppp/8/8/8/8/bPP3PP/K7 w - - 0 25"
    tl = line(trap, ["b3", "h6", "Kxa2"], chess.WHITE, cp=-100)
    assert [e["kind"] for e in tl["events"]] == ["E4", "E1"]     # the pawn ending after Kxa2 is no trade: no E2
    assert CA.new_sentences(item(trap, tl["ucis"][0], {"own": tl}), "G") == ["25. b3 traps the bishop on a2 and wins it."]


def test_at_most_two_events_in_order_and_the_card_joins_today():
    evs = [{"kind": "E1", "took": ["p"], "gave": [], "later": 0, "move": "x"},
           {"kind": "E3", "how": "promotes", "piece": "queen", "move": "51. a8=Q+"},
           {"kind": "E2", "ending": "queens", "trade": "queen", "result": "wins", "move": "y"}]
    assert [e["kind"] for e in CA.chosen(evs)] == ["E3", "E2"]
    assert [e["kind"] for e in CA.chosen([evs[0], evs[1]])] == ["E3"]          # no E1 beside a promotion
    ln = line(HANG, ["h3", "Kf8", "Rxd7"], chess.WHITE, cp=-400)
    it = item(HANG, ln["ucis"][0], {"own": ln}, today="This defends the rook.")
    assert CA.card(it, "G") == "This defends the rook. 20. h3 wins a knight a move later (21. Rxd7)."
    assert CA.clause({"kind": "E3", "how": "unstoppable", "file": "a"}, "plain", "White") == \
        "get an a-pawn that cannot be stopped"
    assert CA.clause({"kind": "E2", "ending": "queens", "trade": None, "result": "wins"}, "past", "you") == \
        "traded queens into an ending you would win"
    assert CA.clause({"kind": "E2", "ending": "pawn", "trade": "queen", "result": "wins"}, "third", "Black") == \
        "trades queens into a pawn ending Black wins"
    assert CA.chosen([{"kind": "E2", "ending": "queens", "trade": "queen", "result": None}]) == []
    assert CA.clause({"kind": "E2", "ending": "queens", "trade": "queen", "result": "wins"}, "plain", "White") == \
        "trade queens into an ending White wins"


def test_at_once_names_the_move():
    # COST-1 E (the markers asked when): k = 0, X's first move in the line wins it
    from tools.cost1 import cards as CA
    assert CA._later({"later": 0, "move": "10. dxc6"}) == " at once (10. dxc6)"
    assert CA._later({"later": 1, "move": "11. Bxd5"}) == " a move later (11. Bxd5)"

"""COST-2 B and C (EXPLANATIONS.md "COST-2", Q3-Q11): the horizon and forcing, the immediate tactic, cause, the silences, the pieces
followed through the captures, and the good-and-bad line, on constructed positions. No engine: each line's end read is given."""
from __future__ import annotations

import chess
import pytest

from tools.cost1 import cards as CA1
from tools.cost1 import events as EV1
from tools.cost2 import cards as CA
from tools.cost2 import events as EV


@pytest.fixture(autouse=True)
def _before_cost6(monkeypatch):
    from zugzwang.core.cost import cards
    monkeypatch.setattr(cards, "NEAR", False)                # these rules as COST-2 to COST-4 had them; COST-6 F's: tests/test_cost6_cells.py


def ucis(fen, sans):
    b = chess.Board(fen)
    out = []
    for s in sans:
        m = b.parse_san(s)
        out.append(m.uci())
        b.push(m)
    return out


def item(fen, uci, lines, *, today=None, kinds=("M",), colour=None, effect=None, before=(0, None), after=(-300, None)):
    colour = colour or ("white" if chess.Board(fen).turn else "black")
    return {"key": "constructed", "ply": 1, "fen": fen, "uci": uci, "kinds": list(kinds), "colour": colour, "today": today,
            "m_kind": "no_card", "score_before": list(before), "score_after": list(after), "effect": effect,
            "prev_fen": None, "prev_uci": None, "prev_label": None,
            "lines": {r: {"root": fen, "ucis": u, "x": x, "sc": sc, "stable": None} for r, (u, x, sc) in lines.items()}}


# A fork: Black plays h6, White's knight forks the king and the rook (2. Nc7+), then takes the rook.
FORK = "r3k3/7p/8/1N6/8/8/5PPP/6K1 b - - 0 1"


def fork_item(missed=("Kd7", "Kf1", "Kc6", "Ke2"), sc=6.0, **kw):
    pun = ucis(FORK, ["h6", "Nc7+", "Kd7", "Nxa8"])
    mis = ucis(FORK, list(missed))
    return item(FORK, pun[0], {"punish": (pun, "white", sc), "missed": (mis, "black", -sc)}, **kw)


def test_all_switches_off_is_cost1():
    it = fork_item()
    c1 = dict(it)
    c1["lines"] = {}
    for role, ln in it["lines"].items():
        r = EV1.read_line(EV1.make_line(ln["root"], ln["ucis"], ln["x"] == "white"), EV.stored_search(ln["x"] == "white", ln["sc"]))
        c1["lines"][role] = {"root": ln["root"], "ucis": ln["ucis"], "x": ln["x"],
                             "events": [{"kind": e.kind, "index": e.index, **e.data} for e in r.events]}
    assert CA.new_sentences(it, "M", frozenset()) == CA1.new_sentences(c1, "M")
    assert CA1.new_sentences(c1, "M") == ["1... h6 lets White win a rook a move later (3. Nxa8)."]


def test_the_immediate_tactic_is_named_first_with_what_it_wins():
    assert CA.new_sentences(fork_item(), "M") == [
        "1... h6 lets White fork your king and rook (2. Nc7+): you lose a rook (3. Nxa8)."]


def test_a_tactic_today_s_card_names_is_not_said_again():
    s = CA.new_sentences(fork_item(today="Nc7+ forks the king and rook."), "M")
    assert all("fork" not in x for x in s)


def test_cause_a_loss_the_best_line_suffers_too_is_not_this_move_s_cost():
    # the missed line loses the rook to the same fork: nothing is this move's cost
    it = fork_item(missed=("Kf8", "Nc7", "Kg8", "Nxa8"))
    assert CA.new_sentences(it, "M") == []
    assert CA.new_sentences(it, "M", frozenset({"T"})) != []           # without K the fork is said


def test_cause_no_missed_line_says_nothing_about_the_punishment():
    it = fork_item()
    del it["lines"]["missed"]
    assert CA.new_sentences(it, "M") == []


# The horizon: a quiet line, the pawn taken at index 11.
QUIET = "7k/p7/8/8/8/8/8/R5K1 b - - 0 1"
QUIET_SANS = ["Kg8", "Kf2", "Kh8", "Kf3", "Kg8", "Kf4", "Kh8", "Kf5", "Kg8", "Kf6", "Kh8", "Rxa7"]


def test_an_event_past_five_moves_of_a_quiet_line_is_not_named():
    line = EV1.make_line(QUIET, ucis(QUIET, QUIET_SANS), chess.WHITE)
    c, f = EV.cut(line)
    assert (c, f) == (10, 0)
    r_off = EV.read(QUIET, ucis(QUIET, QUIET_SANS), True, 6.0, frozenset())
    r_on = EV.read(QUIET, ucis(QUIET, QUIET_SANS), True, 6.0, frozenset({"H"}))
    assert [e["kind"] for e in r_off["events"]] == ["E1"] and r_off["events"][0]["index"] == 11
    assert r_on["events"] == [] and [e["kind"] for e in r_on["beyond"]] == ["E1"]


CHECKS = "4k3/8/8/8/8/8/8/Q3K3 w - - 0 1"
CHECK_UCIS = ["a1a4", "e8d8", "a4a5", "d8c8", "a5a6", "c8b8", "a6a7", "b8c8", "a7a6", "c8b8", "a6a7", "b8c8", "a7a6", "c8b8"]


def test_a_line_of_checks_is_forcing_and_its_cut_goes_past_ten(monkeypatch):
    """COST-2's Q3 (the cap off); COST-3's cap stops it at ten (tests/test_cost3_core.py)."""
    line = EV1.make_line(CHECKS, CHECK_UCIS, chess.WHITE)
    assert all(EV.forcing(line, i) for i in range(0, 14, 2))
    monkeypatch.setattr(EV, "CAP", False)
    assert EV.cut(line) == (13, 13)
    monkeypatch.setattr(EV, "CAP", True)
    assert EV.cut(line) == (10, 13)


@pytest.mark.parametrize("fen,uci,want", [
    ("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8", True),                  # check
    ("4k3/8/8/3r4/8/8/8/R3K3 w - - 0 1", "a1a5", True),                # attacks a loose rook: a threat that must be met
    ("4k3/8/8/3p4/8/8/8/R3K3 w - - 0 1", "a1a5", False),               # attacks a loose pawn: 1 point, not a threat
    ("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "e1d2", False),                 # quiet
])
def test_forcing(fen, uci, want):
    line = EV1.make_line(fen, [uci], chess.WHITE)
    assert EV.forcing(line, 0) is want


# A mate threat: the rook comes to the e-file, threatening Re8#.
BACK = "6k1/p4ppp/8/8/8/8/5PPP/R5K1 b - - 0 1"


@pytest.mark.parametrize("sans,said", [
    (["a6", "Re1", "a5", "Kf1"], True),                                   # immediate: X's first move makes it
    (["a6", "Kf1", "a5", "Re1"], False),                                  # neither immediate nor forcing
])
def test_a_bare_mate_threat_only_when_immediate_or_forcing(sans, said, monkeypatch):
    monkeypatch.setattr(CA, "THREATS", True)          # E round 1 turned mate threats off; the rule under them still holds
    u = ucis(BACK, sans)
    mis = ucis(BACK, ["h6", "Kf1"])
    it = item(BACK, u[0], {"punish": (u, "white", 0.3), "missed": (mis, "black", 0.0)})
    got = CA.new_sentences(it, "M")
    assert bool(got and "mate threat" in got[0]) is said
    off = CA.new_sentences(it, "M", frozenset({"K"}))
    assert off and "mate threat" in off[0]


def test_the_pieces_are_paired_with_the_latest_capture_of_the_same_value():
    # X (True) takes a bishop, the other side a pawn, X a knight, the other side takes back the knight: X won the bishop
    caps = [(True, chess.BISHOP), (False, chess.PAWN), (True, chess.KNIGHT), (False, chess.KNIGHT)]
    assert EV.pair(caps, True) == (["b"], ["p"])


# His later capture allows the loss: 1... h6 Kf1, 2... Rxd2 (not forced) Rxd2.
THEN = "3r2k1/7p/8/8/8/8/3P4/3R2K1 b - - 0 1"


def test_a_loss_allowed_by_a_later_capture_of_his_side_is_pinned_on_it(monkeypatch):
    monkeypatch.setattr(CA, "THEN", True)             # E round 1 turned "then" off; the rule under it still holds
    pun = ucis(THEN, ["h6", "Kf1", "Rxd2", "Rxd2"])
    mis = ucis(THEN, ["Kf8", "Kf2"])
    it = item(THEN, pun[0], {"punish": (pun, "white", 4.0), "missed": (mis, "black", 0.0)})
    assert CA.new_sentences(it, "M") == ["1... h6, then 2... Rxd2, lets White win a rook for the pawn a move later (3. Rxd2)."]


# C, Q10: the good-and-bad line
def test_the_good_and_bad_line_says_the_effect_but_the_cost():
    it = fork_item(effect="defends your pawn on h7", kinds=("L",))
    line, form = CA.good_bad(it)
    assert form == "but"
    assert line == "1... h6 defends your pawn on h7, but lets them fork your king and rook (2. Nc7+): you lose a rook (3. Nxa8)"


def test_the_cost_alone_where_the_effect_contradicts_it_or_is_empty():
    line, form = CA.good_bad(fork_item(effect="defends your rook", kinds=("L",)))
    assert form == "cost (the effect contradicts it)"
    assert line == "1... h6 lets them fork your king and rook (2. Nc7+): you lose a rook (3. Nxa8)"
    assert CA.good_bad(fork_item(kinds=("L",)))[1] == "cost (no effect)"


def test_never_the_effect_alone():
    it = fork_item(missed=("Kf8", "Nc7", "Kg8", "Nxa8"), effect="defends your pawn on h7", kinds=("L",))
    assert CA.good_bad(it) == (None, "no cost")


# Checker B's round 1 (11): the rules it found untested.
def test_the_forecast_past_the_horizon_only_where_the_stored_score_does_not_say_it():
    pun = ucis(QUIET, QUIET_SANS)
    mis = ucis(QUIET, ["Kh7", "Kf1"])
    it = item(QUIET, pun[0], {"punish": (pun, "white", 6.0), "missed": (mis, "black", -6.0)}, after=(-50, None))
    it["lines"]["punish"]["stable"] = 6.0                          # White's view: +6 for White, so clearly worse for him
    assert CA.new_sentences(it, "M") == ["1... Kg8 leaves you clearly worse by the line's end."]
    it["score_after"] = [-300, None]                                # the stored score says it already: no forecast
    assert CA.new_sentences(it, "M") == []
    it["score_after"] = [-50, None]
    it["lines"]["punish"]["stable"] = -6.0                          # a forecast in the other direction is not said
    assert CA.new_sentences(it, "M") == []


GIVEN_BACK = "7k/p7/8/8/8/8/8/R5K1 b - - 0 1"


def test_material_given_back_later_in_the_line_is_not_said():
    pun = ucis(GIVEN_BACK, ["Kg8", "Rxa7", "Kf8", "Kf2", "Ke8", "Ke3", "Kd8", "Kd4", "Kc8", "Kc4", "Kb8", "Kb5", "Kxa7"])
    mis = ucis(GIVEN_BACK, ["Kh7", "Kf1"])
    it = item(GIVEN_BACK, pun[0], {"punish": (pun, "white", 6.0), "missed": (mis, "black", 0.0)})
    R = CA.reads(it, EV.ALL)
    assert [e["kind"] for e in R["punish"]["events"]] == ["E1"]     # on the cut line
    a = CA.analyse({**it, "_kind": "M"}, "punish", R, EV.ALL)
    assert a["events"] == [] and "H: E1 given back later in the line" in a["why"]


FORK2 = "r3k3/7p/8/1N6/8/6p1/5PPP/6K1 b - - 0 1"


def test_where_the_best_line_gives_material_too_the_pieces_are_not_named():
    pun = ucis(FORK2, ["h6", "Nc7+", "Kd7", "Nxa8"])
    mis = ucis(FORK2, ["Kd7", "fxg3"])                              # the best line loses a pawn
    it = item(FORK2, pun[0], {"punish": (pun, "white", 6.0), "missed": (mis, "black", -1.0)})
    assert CA.new_sentences(it, "M") == []
    assert CA.new_sentences(it, "M", frozenset({"T"}))               # without K the fork is said


def test_a_pin_already_on_the_root_board_is_not_the_move_s_tactic():
    from tools.cost2 import tactics as TA
    made = EV1.make_line("r3k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", ["f1b5", "a8a7", "e1d2"], chess.WHITE)
    there = EV1.make_line("r3k3/8/2n5/1B6/8/8/8/4K3 w - - 0 1", ["e1d2", "a8a7", "d2e3"], chess.WHITE)
    assert [t["kind"] for t in TA.find_all(made, 0)] == ["pin"]
    assert [t["kind"] for t in TA.find_all(there, 0)] == []


def test_a_loose_piece_taken_by_the_line_s_first_move_is_the_move_itself():
    from tools.cost2 import tactics as TA
    line = EV1.make_line("4k3/8/8/3n4/8/8/8/3QK3 w - - 0 1", ["d1d5", "e8e7", "d5d4"], chess.WHITE)
    assert all(t["kind"] != "hanging" for t in TA.find_all(line, 0))


TAKEN = "6k1/p4ppp/8/7b/8/8/5PPP/R5K1 b - - 0 1"


def test_a_mate_threat_met_by_taking_the_mating_piece_is_not_said():
    pun = ucis(TAKEN, ["a6", "Rd1", "Bxd1"])
    line = EV1.make_line(TAKEN, pun, chess.WHITE)
    e5 = EV1._e5(line)
    assert e5 is not None and e5.data["how"] == "threat" and e5.index == 1
    assert CA._threat_answered(line, {"index": e5.index, **e5.data})


def test_a_mate_today_s_card_names_is_not_said_again():
    from tools.cost2 import tactics as TA
    assert TA.named_by("mate", "This forces mate in 2.") and not TA.named_by("fork", "This forces mate in 2.")


def test_pair_takes_the_recapture_on_the_same_square_first():
    # ...Bxd4 takes a knight; Bxe5 takes a bishop, Nxe5 retakes on e5: Black won the knight, not a bishop
    caps = [(chess.BLACK, chess.KNIGHT, chess.D4, 1), (chess.WHITE, chess.BISHOP, chess.E5, 4), (chess.BLACK, chess.BISHOP, chess.E5, 5)]
    assert EV.pair(caps, chess.BLACK) == (["n"], [])


def test_pair_takes_only_an_immediate_recapture_first():
    # the same captures with a move between the two on e5: no recapture, the latest of the same value is paired (LIFO)
    caps = [(chess.BLACK, chess.KNIGHT, chess.D4, 1), (chess.WHITE, chess.BISHOP, chess.E5, 4), (chess.BLACK, chess.BISHOP, chess.E5, 7)]
    assert EV.pair(caps, chess.BLACK) == (["b"], [])


def test_a_mate_todays_card_names_silences_the_line():
    # White mates in 2 by Rd8+ Re8 Rxe8#; today's card says "This forces mate in 2.": nothing is said, not the rook won by the mate
    item = {"today": "This forces mate in 2.", "lines": {"own": {"root": "6k1/5ppp/8/4r3/8/8/5PPP/3R2K1 w - - 0 1",
            "ucis": ["d1d8", "e5e8", "d8e8"], "x": "white", "sc": None}}, "kinds": ["G"], "ply": 0, "key": "t", "phase": "endgame", "colour": "white",
            "label": "best", "san": "Rd8+"}
    R = CA.reads(item, EV.ALL)
    a = CA.analyse({**item, "_kind": "G"}, "own", R, EV.ALL)
    assert any(e["kind"] == "E5" and e["how"] == "mate" for e in R["own"]["events"])
    assert a["events"] == [] and a["tactic"] is None
    assert CA.analyse({**item, "today": None, "_kind": "G"}, "own", R, EV.ALL)["events"] or \
        CA.analyse({**item, "today": None, "_kind": "G"}, "own", R, EV.ALL)["tactic"]


def test_a_tactic_does_not_claim_a_gain_made_before_it():
    # White takes a pawn (index 2), then a "tactic" at index 4 that wins nothing more: the pawn is not its gain
    line = EV1.make_line("4k3/8/8/p7/8/8/8/3QK3 w - - 0 1", ["d1a4", "e8f8", "a4a5", "f8e8", "a5c7"], True)
    assert EV.window_gain(line, {"kind": "fork", "i": 2, "targets": []}, True, 9.0, False) is not None
    assert EV.window_gain(line, {"kind": "fork", "i": 4, "targets": []}, True, 9.0, False) is None


# C's sample (c_lines.out): the line's wording


def test_the_effect_s_own_but_clause_is_cut():
    it = fork_item(effect="defends your pawn on h7 but lets them off with a hanging pawn", kinds=("L",))
    assert CA.good_bad(it)[0] == "1... h6 defends your pawn on h7, but lets them fork your king and rook (2. Nc7+): you lose a rook (3. Nxa8)"


def test_a_queen_trade_into_a_lost_ending_is_said_once(monkeypatch):
    monkeypatch.setattr(CA, "cost", lambda item, sw=None, R=None: (
        {"but": "lets them trade queens into an ending they win", "alone": " lets them trade queens into an ending they win"}, []))
    it = fork_item(effect="trades queens", kinds=("L",))
    assert CA.good_bad(it) == ("1... h6 trades queens, but into an ending they win", "but")


def test_the_line_s_cost_is_the_punishment_even_where_today_s_card_names_it():
    it = fork_item(effect="defends your pawn on h7", kinds=("L",), today="Nc7+ forks the king and rook.")
    assert CA.good_bad(it)[0] == "1... h6 defends your pawn on h7, but lets them fork your king and rook (2. Nc7+): you lose a rook (3. Nxa8)"


def test_the_line_s_then_form_after_but(monkeypatch):
    # Q5's "then" in the line's "but" form reads "but after {move} it lets them …" (checker C, 1); off since E round 1
    monkeypatch.setattr(CA, "THEN", True)
    pun = ucis(THEN, ["h6", "Kf1", "Rxd2", "Rxd2"])
    mis = ucis(THEN, ["Kf8", "Kf2"])
    it = item(THEN, pun[0], {"punish": (pun, "white", 4.0), "missed": (mis, "black", 0.0)}, effect="makes room for your king",
              kinds=("L",))
    assert CA.good_bad(it) == ("1... h6 makes room for your king, but after 2... Rxd2 it lets them win a rook for the pawn a move later "
                               "(3. Rxd2)", "but")
    it["effect"] = None
    assert CA.good_bad(it) == ("1... h6, then 2... Rxd2, lets them win a rook for the pawn a move later (3. Rxd2)", "cost (no effect)")


def test_the_line_s_cost_is_a_loss_before_a_mate_threat(monkeypatch):
    # checker C (2): a mate threat beside a loss of material on the punishment: the line says the loss
    evs = [{"kind": "E5", "how": "threat", "index": 1, "move": "2. Qh5", "mate": "Qxh7#"},
           {"kind": "E1", "index": 3, "net": 3, "took": ["b"], "gave": [], "move": "3. Qxb5", "later": 1}]
    real = CA.analyse
    monkeypatch.setattr(CA, "analyse", lambda it, role, R, sw: {"events": evs, "tactic": None, "then": None, "forecast": None,
                                                                 "why": []} if role == "punish" else real(it, role, R, sw))
    line, form = CA.good_bad(fork_item(effect="defends your pawn on h7", kinds=("L",)))
    assert form == "but" and "mate threat" not in line and line.endswith("but lets them win a bishop a move later (3. Qxb5)")


# E's markers, round 1 (EXPLANATIONS.md "COST-2 E"): the fixes


def test_then_and_mate_threats_are_off():
    assert CA.THEN is False and CA.THREATS is False
    pun = ucis(THEN, ["h6", "Kf1", "Rxd2", "Rxd2"])
    mis = ucis(THEN, ["Kf8", "Kf2"])
    it = item(THEN, pun[0], {"punish": (pun, "white", 4.0), "missed": (mis, "black", 0.0)})
    assert CA.new_sentences(it, "M") == ["1... h6 lets White win a rook for the pawn a move later (3. Rxd2)."]
    u = ucis(BACK, ["a6", "Re1", "a5", "Kf1"])
    mis2 = ucis(BACK, ["h6", "Kf1"])
    it2 = item(BACK, u[0], {"punish": (u, "white", 0.3), "missed": (mis2, "black", 0.0)})
    assert not any("mate threat" in s for s in CA.new_sentences(it2, "M"))


def test_the_gain_is_named_on_the_capture_that_completes_it():
    # X takes a bishop (index 0), the other side a pawn (1), X a pawn back (2): the bishop's capture completes the gain, not the pawn's
    caps = [(True, chess.BISHOP, chess.D7, 0), (False, chess.PAWN, chess.A2, 1), (True, chess.PAWN, chess.C6, 2)]
    left = EV.unpaired(caps)
    assert [c[3] for c in left if c[0]] == [0]


def test_a_queen_won_is_not_a_queen_trade():
    q = chess.QUEEN
    assert EV.unpaired([(True, q, chess.D8, 0), (False, q, chess.D1, 3)]) == []
    assert EV.unpaired([(True, q, chess.D8, 0)]) == [(True, q, chess.D8, 0)]


@pytest.mark.parametrize("effect,want", [
    ("aims your bishop at their king", None),
    ("takes safe squares from your knights", None),
    ("checks their king and saves your knight", "checks their king and saves your knight"),
    ("wins a pawn and aims your queen at their king", "wins a pawn"),
    ("threatens their bishop and develops your knight", "threatens their bishop and develops your knight"),
    ("protects your knight and leaves fewer squares around your king under fire", "protects your knight"),
    ("aims your knight at their king and threatens their two rooks", "threatens their two rooks"),
])
def test_the_line_drops_the_effect_s_listed_positional_clauses(effect, want):
    assert CA.concrete(effect) == want


def test_the_concrete_clauses_are_a_constant():
    assert CA.CONCRETE is True


# Black plays h6; White wins the b8 rook for the bishop (2. Bxb8 Qxb8), then the queens come off for each other (3. Qd8+ Qxd8 4. Rxd8+)
BESIDE = "1r1q2k1/5ppp/8/8/8/6B1/3Q1PPP/3R2K1 b - - 0 1"


def test_a_queen_trade_is_not_said_beside_material_won():
    pun = ucis(BESIDE, ["h6", "Bxb8", "Qxb8", "Qd8+", "Qxd8", "Rxd8+", "Kh7"])
    assert [e["kind"] for e in EV.read(BESIDE, pun, True, 6.0)["events"]] == ["E2", "E1"]
    mis = ucis(BESIDE, ["Qxd2", "Rxd2"])
    it = item(BESIDE, pun[0], {"punish": (pun, "white", 6.0), "missed": (mis, "black", 0.0)})
    assert CA.new_sentences(it, "M") == ["1... h6 lets White win a rook for the bishop at once (2. Bxb8)."]


# White takes a pawn (1. Bxe4), Black a bishop (1... Bxe4), White a pawn (2. Rxe6), then the bishop back (3. Rxe4): two pawns, complete
# only at 3. Rxe4 (F's checker, card 11)
LATE = "7k/1b6/R3p3/8/4p3/5B2/8/6K1 w - - 0 1"


def test_the_gain_is_named_where_the_material_reaches_it():
    u = ucis(LATE, ["Bxe4", "Bxe4", "Rxe6", "Kg8", "Rxe4"])
    line = EV.EV.make_line(LATE, u, True)
    assert EV.gain_index(line, True) == 2
    assert EV.gain_index(line, True, 2) == 4


# White takes a knight (1. Bxc6), Black a knight back elsewhere (1... Bxf3): Q9 pairs them, nothing is won (F's checker, card 18)
TRADE = "7k/8/2n5/1B6/6b1/5N2/8/6K1 w - - 0 1"


def test_a_trapped_piece_whose_capture_is_paired_is_not_won():
    line = EV.EV.make_line(TRADE, ucis(TRADE, ["Bxc6", "Bxf3"]), True)
    assert EV.trap_paired(line, True, 0)
    alone = EV.EV.make_line(TRADE, ucis(TRADE, ["Bxc6", "Kg8"]), True)
    assert not EV.trap_paired(alone, True, 0)

"""COST-3 B (EXPLANATIONS.md "COST-3"): COST-2's code in the core (`zugzwang/core/cost/`), the hard cap and the trigger, and the app's
reading of one stored move (`cost/item.py`). Constructed positions only (the test is published); no engine (the searches are stubs).
His 20 read cards are tests/test_cost3_read.py (not published)."""
from __future__ import annotations

from types import SimpleNamespace as NS

import chess
import pytest

from zugzwang.core.cost import cards as CA
from zugzwang.core.cost import events as EV
from zugzwang.core.cost import events1 as EV1
from zugzwang.core.cost import item as IT
from zugzwang.core.cost import tactics as TA

#: Black's bishop b4 hits White's knight c3; White's queen guards it from d4, and from e3 along the third rank
ROOT = "r4rk1/pp3ppp/8/8/1b1Q4/2N5/P4PPP/6K1 w - - 0 1"
#: a rook against a knight: every move of White's keeps "Rxa5" on, so the line is forcing (Q3) to its end
LADDER = "7k/8/8/n7/8/8/8/R5K1 w - - 0 1"
LADDER_LINE = ["g1f1", "h8g8", "f1e1", "g8h8", "e1d1", "h8g8", "d1e1", "g8h8", "e1f1", "h8g8", "f1g1", "g8h8", "a1a5"]


@pytest.fixture(autouse=True)
def _switches(monkeypatch):
    monkeypatch.setattr(EV, "CAP", True)
    monkeypatch.setattr(TA, "TRIGGER", True)
    monkeypatch.setattr(CA, "NEAR", False)                   # COST-3's own texts; COST-6 F's rules: tests/test_cost6_cells.py


def row(ply, fen, uci, label, pv, best=None, sb=(0, None), sa=(0, None), book=False):
    return NS(ply=ply, fen_before=fen, played_uci=uci, classification=label, is_book=book, pv_uci=pv, best_uci=best,
              score_before_cp=sb[0], score_before_mate=sb[1], score_after_cp=sa[0], score_after_mate=sa[1])


def game(label="blunder"):
    """1. Qe3, his blunder: the stored line after it is 1... Rae8 2. Qf4 Bxc3; the stored best was 1. Qd3."""
    b = chess.Board(ROOT)
    b.push_uci("d4e3")
    return {41: row(41, ROOT, "d4e3", label, "d4d3 a8e8 c3e4", best="d4d3", sb=(-150, None), sa=(-500, None)),
            42: row(42, b.fen(), "a8e8", "best", "a8e8 e3f4 b4c3")}


def black_up_six(board):
    """A stub end search: Black six pawns up, from the side to move's view."""
    return (-600 if board.turn == chess.WHITE else 600), None


# ── the trigger ──────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_the_trigger_is_named_first():
    """His COST-2 read, 8: the move that attacks (1... Rae8 hits the queen on the e-file) is named before what falls."""
    it = IT.fill(IT.read_item(game(), 41, None, "white", None), end_search=black_up_six)
    assert IT.say(it)["sentence"] == ("1. Qe3 lets Black hit your queen on the e-file (1... Rae8): when it moves, you lose your knight "
                                      "on c3 (2... Bxc3).")


def test_without_the_trigger_the_sentence_is_cost2s(monkeypatch):
    monkeypatch.setattr(TA, "TRIGGER", False)
    it = IT.fill(IT.read_item(game(), 41, None, "white", None), end_search=black_up_six)
    assert IT.say(it)["sentence"] == "1. Qe3 lets Black win a knight a move later (2... Bxc3)."


def test_the_trigger_needs_the_piece_to_move_or_fall():
    """An attack the other side answers without moving the piece (the bishop on c3 is guarded instead) is not a trigger."""
    line = EV1.make_line(ROOT, ["d4e3", "a8e8", "a2a3", "b4c3"], chess.BLACK)
    assert [t for t in TA.find_all(line, 1) if t["kind"] == "attack"] == []


def test_an_attacking_capture_is_not_a_trigger():
    """A move that takes something and attacks a piece is an exchange: the loss it names would be its own capture (1... Bxc3 takes the
    knight and attacks the rook on a1, which moves)."""
    line = EV1.make_line("r5k1/pp3ppp/8/8/1b6/2N5/P4PPP/R5K1 b - - 0 1", ["b4c3", "a1c1"], chess.BLACK)
    assert len(line.moves) == 2 and line.boards[0].is_capture(line.moves[0])
    assert TA._attack(TA.theme_line(line, 0), line, 1) is None


def test_the_triggers_loss_comes_after_its_move():
    """Checker B round 2: `_hits` takes an attack only where what it wins comes after the attacking move."""
    t = {"kind": "attack", "i": 3, "moved": True, "piece": chess.QUEEN}
    assert not CA._hits(t, {"took": ["b"], "gave": [], "index": 3})
    assert CA._hits(t, {"took": ["b"], "gave": [], "index": 5})
    assert not CA._hits(t, {"took": [], "gave": [], "index": 5})
    assert not CA._hits({**t, "moved": False}, {"took": ["b"], "gave": [], "index": 5})     # neither moved nor the piece lost
    assert CA._hits({**t, "moved": False}, {"took": ["q"], "gave": [], "index": 5})


def test_a_trigger_must_explain_the_loss():
    """COST-3 D (the replay of 40): the attacked piece must be the one lost, or have guarded what falls; else the trigger is not said.
    Here the queen on e3 is hit and moves, but the knight on a3 was never guarded by it (the pawn on c3 blocks the rank)."""
    root = "r4rk1/pp3ppp/8/8/1b1Q4/N1P5/P4PPP/6K1 w - - 0 1"
    line = EV1.make_line(root, ["d4e3", "a8e8", "e3f4", "b4a3"], chess.BLACK)
    assert len(line.moves) == 4
    t = TA.find_all(line, 1)
    att = [x for x in t if x["kind"] == "attack"]
    assert att and att[0]["piece"] == chess.QUEEN and att[0]["moved"]
    assert not TA.trigger_holds(line, att[0], {"took": ["n"], "gave": [], "index": 3})
    # the knight on c3, guarded by the queen along the third rank: the trigger holds (tests' ROOT)
    line2 = EV1.make_line(ROOT, ["d4e3", "a8e8", "e3f4", "b4c3"], chess.BLACK)
    att2 = [x for x in TA.find_all(line2, 1) if x["kind"] == "attack"]
    assert TA.trigger_holds(line2, att2[0], {"took": ["n"], "gave": [], "index": 3})


def test_the_guard_is_of_the_very_square_that_falls():
    """LEVEL-1 D5 (COST-3's #23): the attacked piece must have guarded the square of the piece that falls, not just a square an X piece
    lands on later. 1... Bb4 hits the rook on d2, which moves; 3... d3 lands on a square the rook guarded; 5... exf3 takes the pawn on
    f3, which the rook never guarded: the attack does not explain the loss, so it is not the trigger."""
    root = "5bk1/8/8/8/3pp3/5P2/P2R3P/6K1 w - - 0 1"
    line = EV1.make_line(root, ["g1h1", "f8b4", "d2c2", "d4d3", "h2h3", "e4f3"], chess.BLACK)
    assert len(line.moves) == 6
    att = [x for x in TA.find_all(line, 1) if x["kind"] == "attack"]
    assert att and att[0]["piece"] == chess.ROOK and att[0]["square"] == chess.D2 and att[0]["moved"]
    assert not TA.trigger_holds(line, att[0], {"took": ["p"], "gave": [], "index": 5})
    # the same attack where the pawn that falls stood on a square the rook guarded (d3): the trigger holds
    root2 = "5bk1/8/8/8/2p1p3/3P4/P2R3P/6K1 w - - 0 1"
    line2 = EV1.make_line(root2, ["g1h1", "f8b4", "d2c2", "e4e3", "h2h3", "c4d3"], chess.BLACK)
    assert len(line2.moves) == 6
    att2 = [x for x in TA.find_all(line2, 1) if x["kind"] == "attack"]
    assert att2 and att2[0]["square"] == chess.D2
    assert TA.trigger_holds(line2, att2[0], {"took": ["p"], "gave": [], "index": 5})


def test_no_trigger_once_the_loss_has_happened():
    """X already ahead in material when the attacking move is played (the piece was lost before it): not the trigger."""
    line = EV1.make_line(ROOT, ["d4d1", "b4c3", "a2a3", "a8e8"], chess.BLACK)
    assert TA.balance_now(line, 3) == 3
    t = {"kind": "attack", "i": 3, "piece": chess.QUEEN, "square": chess.D1, "moved": True}
    assert not TA.trigger_holds(line, t, {"took": ["n"], "gave": [], "index": 3})


def test_a_king_is_not_a_triggers_attacker():
    """1... Kf7 attacks the loose rook on e6 (it moves away): a king's attack is not named as the trigger."""
    line = EV1.make_line("6k1/8/4R3/8/8/8/8/6K1 b - - 0 1", ["g8f7", "e6e1"], chess.BLACK)
    assert len(line.moves) == 2
    assert TA._attack(TA.theme_line(line, 0), line, 1) is None


def test_the_trigger_is_only_in_the_punishment():
    """In a line the side starts (the missed line, a good move's), no trigger: it is the cause of a loss of his."""
    line = EV1.make_line(ROOT, ["d4e3", "a8e8", "e3f4", "b4c3"], chess.WHITE)
    assert all(t["kind"] != "attack" for t in TA.find_all(line, 0))


def test_along_names_the_file_and_the_rank():
    e8, e3, a3, h3, b4, c3 = (chess.parse_square(s) for s in ("e8", "e3", "a3", "h3", "b4", "c3"))
    assert TA.along(e8, chess.ROOK, e3) == "on the e-file"
    assert TA.along(a3, chess.QUEEN, h3) == "on the third rank"
    assert TA.along(b4, chess.BISHOP, c3) is None
    assert TA.along(b4, chess.QUEEN, c3) is None


# ── the cap ──────────────────────────────────────────────────────────────────────────────────────────────────────────────


def ladder_item():
    return {"fen": LADDER, "uci": "g1f1", "colour": "white", "kinds": ["G"], "today": None,
            "lines": {"own": {"root": LADDER, "ucis": LADDER_LINE, "x": "white", "sc": 4.0}}}


def test_the_cap_stops_a_forcing_line_at_five_moves():
    """His COST-2 read, 18: "wins two pawns nine moves later" passed as forcing. Past index 10 nothing is named, forcing or not."""
    line = EV1.make_line(LADDER, LADDER_LINE, chess.WHITE)
    assert EV.cut(line) == (10, 12)               # F = 12: every move of White's is forcing
    assert CA.new_sentences(ladder_item(), "G") == []


def test_without_the_cap_the_forcing_line_runs_on(monkeypatch):
    monkeypatch.setattr(EV, "CAP", False)
    line = EV1.make_line(LADDER, LADDER_LINE, chess.WHITE)
    assert EV.cut(line) == (12, 12)
    assert CA.new_sentences(ladder_item(), "G") == ["1. Kf1 wins a knight six moves later (7. Rxa5)."]


#: the ladder as the punishment of his (Black's) 1... Kg8: White's Rxa5 comes at index 13, past the cap
PUNISH_ROOT = "7k/8/8/n7/8/8/8/R5K1 b - - 0 1"
PUNISH = ["h8g8", "g1f1", "g8h8", "f1e1", "h8g8", "e1d1", "g8h8", "d1e1", "h8g8", "e1f1", "g8h8", "f1g1", "h8g8", "a1a5"]


def punish_item(stable):
    return {"fen": PUNISH_ROOT, "uci": "h8g8", "colour": "black", "kinds": ["M"], "today": None, "_kind": "M",
            "score_before": [-40, None], "score_after": [-60, None],
            "lines": {"punish": {"root": PUNISH_ROOT, "ucis": PUNISH, "x": "white", "sc": 4.0, "stable": stable}}}


def test_past_the_cap_a_mistake_gets_only_the_forecast():
    """Past the cap no event is named (the knight won at index 13); the stable forecast is said where its band differs from the stored
    score's, in the punishment's direction (Q7), and nothing else."""
    it = punish_item(None)
    R = CA.reads(it, EV.ALL)
    assert R["punish"]["c"] == 10 and R["punish"]["events"] == [] and [e["kind"] for e in R["punish"]["beyond"]] == ["E1"]
    a = CA.analyse(it, "punish", R, EV.ALL)
    assert a["events"] == [] and a["tactic"] is None and a["needs_stable"] and a["forecast"] is None
    it = punish_item(5.0)                      # White's view: +5, so his (Black's) -5, "clearly worse"; the stored -0.60 is not
    R = CA.reads(it, EV.ALL)
    a = CA.analyse(it, "punish", R, EV.ALL)
    assert a["forecast"] == "worse" and a["events"] == []
    assert CA.sentence("punish", it, R, a, EV.ALL) == "1... Kg8 leaves you clearly worse by the line's end."


def test_past_the_cap_no_forecast_in_the_stored_band():
    """The stable read in the band the stored score already shows: nothing (Q7: said only where its band differs)."""
    it = punish_item(5.0)
    it["score_after"] = [-300, None]
    R = CA.reads(it, EV.ALL)
    a = CA.analyse(it, "punish", R, EV.ALL)
    assert a["forecast"] is None and CA.sentence("punish", it, R, a, EV.ALL) is None


# ── the app's item ───────────────────────────────────────────────────────────────────────────────────────────────────────


def test_read_item_sets_and_reads():
    it = IT.read_item(game(), 41, None, "white", None)
    assert it["sets"] == ["M", "L"] and it["phase"] == "endgame" and it["m_kind"] == "no_card"
    assert it["lines"]["punish"]["ucis"] == ["d4e3", "a8e8", "e3f4", "b4c3"]
    assert it["lines"]["missed"]["ucis"] == ["d4d3", "a8e8", "c3e4"]
    assert set(IT.needs_end(it)) == {"punish"}
    assert IT.pending(it)
    # before its read the sentence says less, never more
    assert IT.say(it)["sentence"] is None
    IT.fill(it, end_search=black_up_six)
    assert not IT.pending(it)


def test_a_middlegame_mistake_gets_no_sentence_but_its_line(monkeypatch):
    """M middlegame stayed below the bar (35/40): no sentence; L met it: the line, the cost alone (the effect says nothing kept)."""
    import zugzwang.core.review_extras as RX
    monkeypatch.setattr(RX, "phase_of_plies", lambda fens: ["middlegame"] * len(fens))
    monkeypatch.setattr(IT, "SETS", frozenset({"M", "L"}))       # COST-3's rules alone (COST-5's: tests/test_cost5_app.py)
    it = IT.fill(IT.read_item(game(), 41, None, "white", None), end_search=black_up_six)
    assert it["sets"] == ["L"]
    s = IT.say(it)
    assert s["sentence"] is None
    assert s["line"] == ("1. Qe3 lets them hit your queen on the e-file (1... Rae8): when it moves, you lose your knight on c3 "
                         "(2... Bxc3).")


def test_the_line_does_not_repeat_the_card():
    """Decided (COST-3 C): where the card says the M sentence, the cost alone is not said again under it."""
    it = IT.fill(IT.read_item(game(), 41, None, "white", None), end_search=black_up_six)
    s = IT.say(it)
    assert s["sentence"] is not None and s["form"] == "cost (no effect)" and s["line"] is None


@pytest.mark.parametrize("colour,label,expect", [
    ("black", "blunder", None),          # the opponent's move: nothing
    (None, "blunder", None),             # a game whose side is unknown: nothing
    ("white", "best", None),             # a good move: G stays silent
    ("white", "inaccuracy", ["L"]),      # an inaccuracy: the line only
])
def test_read_item_only_his_bad_moves(colour, label, expect):
    it = IT.read_item(game(label), 41, None, colour, None)
    assert (it["sets"] if it else None) == expect


def test_an_explained_mistake_gets_no_sentence():
    """Today's card names what is lost (a knight, worth the drop's half or more): COST-1's P3 "explained", no M sentence."""
    it = IT.read_item(game(), 41, None, "white", "This drops the knight on c3 — Bxc3 takes it.")
    assert it["m_kind"] == "explained" and it["sets"] == ["L"]


def test_a_book_move_is_skipped():
    g = game()
    g[41] = row(41, ROOT, "d4e3", "blunder", "", book=True)
    assert IT.read_item(g, 41, None, "white", None) is None


def test_the_old_names_are_the_core_modules():
    """The tools import the moved modules by their old names; a switch set there is set here."""
    from tools.cost1 import cards as C1
    from tools.cost1 import events as E1
    from tools.cost2 import cards as C2
    from tools.cost2 import events as E2
    from tools.cost2 import tactics as T2
    from zugzwang.core.cost import cards1
    assert (C1, E1, C2, E2, T2) == (cards1, EV1, CA, EV, TA)

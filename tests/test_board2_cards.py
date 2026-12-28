"""BOARD-2 B (EXPLANATIONS.md "BOARD-2: the cards", owner 2026-11-29): the card's marks each on the board they are true on,
no mark of the played move, and the line its button plays into the move list as a variation (rooted before the move for a
better move's line, after it for the opponent's; a better move with no line a one-move "Show <SAN>"). The cases are the
F11 mockups' S1-S4 (S5 and S6 are S4's line played) and a no-line card; their stored rows are copied in
tests/fixtures/board2_cards.json (keys: review/ui_fixtures/board2_fixtures.json's meta)."""
import json
from pathlib import Path

import chess

from zugzwang.core import card as CARD
from zugzwang.core.compose import explain_ply_full

CASES = json.loads((Path(__file__).parent / "fixtures" / "board2_cards.json").read_text())


def _card(name):
    c = CASES[name]
    rows = {int(p): r for p, r in c["rows"].items()}
    full = explain_ply_full(rows, c["ply"], c["col"], final_lines=None)
    return CARD.build_card(rows, c["ply"], c["col"], full, depth=c["depth"], final_lines=None), rows[c["ply"]]


def _marks(card):
    return [(m["kind"], m.get("from", m.get("sq")), m.get("to"), m["color"], m["position"], m["step"]) for m in card["marks"]]


def _all_true(card, row):
    """Every mark true on the board it is drawn on (independently of card.py's own filter: the board rebuilt here)."""
    mover = chess.Board(row["fen_before"]).turn
    line = card["line"]
    for m in card["marks"]:
        b = chess.Board(row["fen_before"])
        if m["position"] == "after":
            b.push_uci(row["played_uci"])
        seq = line["ucis"] if line and line["root"] == m["position"] else []
        assert m["step"] <= len(seq) or m["step"] == 0
        for u in seq[: m["step"]]:
            b.push_uci(u)
        assert CARD.true_on(m, b, mover), m


def test_no_mark_of_the_played_move_on_any_card(unchecked):
    for name in CASES:
        if name.startswith("_"):
            continue
        card, row = _card(name)
        assert all(m["field"] != "played" for m in card["marks"])
        assert not any(m["kind"] == "arrow" and m["from"] + m["to"] == row["played_uci"][:4] for m in card["marks"])
        _all_true(card, row)


def test_s1_a_piece_dropped_drawn_after_the_move(unchecked):
    card, _ = _card("S1")
    assert card["sentence"] == "This drops the bishop on g5 — Qxg5 takes it."
    assert _marks(card) == [("arrow", "d8", "g5", "red", "after", 0), ("square", "g5", None, "red", "after", 0)]
    assert card["line"] is None


def test_s2_the_threat_after_the_move_and_its_line_rooted_after():
    card, row = _card("S2")
    assert _marks(card) == [("arrow", "d5", "b6", "red", "after", 0), ("square", "b6", None, "red", "after", 0)]
    assert card["line"]["root"] == "after" and card["line"]["sans"] == ["Nxb6", "Nxb6"]
    assert card["line"]["label"] == "Show the line"
    b = chess.Board(row["fen_before"])
    b.push_uci(row["played_uci"])
    assert card["line"]["startFen"] == b.fen()


def test_s3_the_mate_allowed_drawn_after_the_move_no_button():
    card, _ = _card("S3")
    assert card["sentence"] == "This does not stop mate in 1: 16...Qe2#."   # EXPLAIN-FIX F15: Qe2# was there before the move
    assert _marks(card) == [("arrow", "b5", "e2", "red", "after", 0)]
    assert card["line"] is None   # one move of the opponent's: no button (S3)


def test_s4_s5_s6_the_better_move_before_its_tactic_on_the_lines_first_move():
    card, row = _card("S4")
    assert card["sentence"] == "g2+ forks the rook and bishop and uncovers a check from your queen."
    assert card["grey"] == "Qxe4+ only won a pawn."
    # S4: nothing on the move's own board (after, step 0)
    assert [m for m in card["marks"] if (m["position"], m["step"]) == ("after", 0)] == []
    # S5: on g2+ (before, step 1) the check uncovered and the forked rook and bishop
    assert sorted(_marks(card)) == sorted([
        ("arrow", "g3", "g2", "green", "before", 0),
        ("square", "h1", None, "red", "before", 1), ("square", "f1", None, "red", "before", 1),
        ("arrow", "h4", "e1", "yellow", "before", 1)])
    line = card["line"]
    assert line["root"] == "before" and line["startFen"] == row["fen_before"]
    assert line["sans"] == ["g2+", "Nxh4", "gxh1=Q"] and line["label"] == "Show the tactic"
    # S6: the line's end draws nothing
    assert not [m for m in card["marks"] if m["step"] == 3]


def test_a_better_move_with_no_line_is_a_one_move_show_san(unchecked):
    card, row = _card("SAN")
    assert card["sentence"] == "Rxe4 would have won the pawn on e4."
    assert card["line"]["root"] == "before" and len(card["line"]["ucis"]) == 1
    assert card["line"]["label"] == "Show Rxe4"
    assert card["line"]["ucis"][0] != row["played_uci"]


def test_an_opponents_line_the_game_played_is_rooted_after_the_move():
    # check-B round 1: a good move's tactic whose line the game then followed (Ke2 Qxh1): rooted after the move
    card, row = _card("GAME")
    assert card["line"]["root"] == "after" and card["line"]["sans"] == ["Ke2", "Qxh1"]
    assert _marks(card) == [("square", "h1", None, "red", "after", 0)]
    _all_true(card, row)


def test_a_one_move_line_is_labelled_show_san():
    # check-B round 1: a missed mate in 1 is one move, "Show Qxe1#", not "Show the line"
    card, _ = _card("MATE1")
    assert card["line"]["ucis"] == ["e5e1"] and card["line"]["label"] == "Show Qxe1#"


def test_true_on_arrows_checks_and_squares():
    b = chess.Board("rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5")
    mover = b.turn
    assert CARD.true_on({"kind": "arrow", "from": "g3", "to": "g2", "color": "green"}, b, mover)
    # a white move drawn green (the mover's colour) is not true
    assert not CARD.true_on({"kind": "arrow", "from": "f3", "to": "h4", "color": "green"}, b, mover)
    # red, the opponent's, as if White were to move: Nxh4 is legal for White
    assert CARD.true_on({"kind": "arrow", "from": "f3", "to": "h4", "color": "red"}, b, mover)
    # the check from h4 is not given while g3 blocks it; after g2+ it is
    chk = {"kind": "arrow", "from": "h4", "to": "e1", "color": "yellow", "dashed": True}
    assert not CARD.true_on(chk, b, mover)
    b.push_uci("g3g2")
    assert CARD.true_on(chk, b, mover)
    assert CARD.true_on({"kind": "square", "sq": "h1", "piece": "R", "pieceColor": "white"}, b, mover)
    assert not CARD.true_on({"kind": "square", "sq": "h1", "piece": "B", "pieceColor": "white"}, b, mover)


def test_a_line_starting_with_the_played_move_continues_after_it():
    # a good move's card whose better line begins with the move played: re-rooted after it, marks one step earlier
    marks = [CARD._arrow("e2e4", "green", "proof.line[0]", "before", 0),
             CARD._square("d5", "proof.line[2] (took)", "before", 2, "P", False)]
    m, line, root, start = CARD._after_played(marks, ["e2e4", "d7d5", "e4d5"], chess.STARTING_FEN, "e2e4")
    assert root == "after" and line == ["d7d5", "e4d5"]
    assert [(x["position"], x["step"]) for x in m] == [("after", 1)]

"""SHIP-3 C (EXPLANATIONS.md "SHIP-3"): the ten sentences he approved come out word for word, but for the class of his note (V2) and those whose kind is off; and that class. Positions with their
searches recorded (tests/data/ship3_ten.json, written by tools/ship3/ten.py), so nothing here needs an engine."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from zugzwang.core.chain import item as IT
from zugzwang.core.chain import words as WO

TEN = json.loads((Path(__file__).resolve().parent / "data" / "ship3_ten.json").read_text(encoding="utf-8"))
#: his note, 2026-12-27: "we do kind of need to say why d5 is necessarily wrong here"; the words are his
HIS_NOTE = {"B3": "8...d5 forks the bishop and knight too early: 9.Nxf6+ gets away with check. First 8...Nxe4 9.Nxe4 d5 wins a piece."}
#: "36.Nc3 lets Black draw your king away from your knight: 36...Rd2+ 37.Kb1 Bxc3.": the markers of C2 found its kind false, 0 of 5 (the check drives the king off, nothing draws it), so the
#: kind is off by name and the move silent
SILENT = {"B4": "off: chain lure"}


def judged(case, **change):
    s = case["searches"]
    return IT.judge({**case["item"], **change}, lambda b, n: s[f"{b.fen()}|{n}"], lambda b, m=None: s[f"{b.fen()}|{m.uci() if m else ''}|test"])


@pytest.mark.parametrize("case", TEN, ids=[c["n"] for c in TEN])
def test_the_ten_he_approved(case):
    if case["n"] in SILENT:
        assert judged(case)["silent"] == SILENT[case["n"]]
        return
    assert judged(case)["sentence"] == HIS_NOTE.get(case["n"], case["approved"])


@pytest.mark.parametrize("n", sorted(SILENT))
def test_a_kind_that_is_off_keeps_its_words(monkeypatch, n):
    """Taking the kind out of `OFF` brings his approved sentence back, word for word."""
    case, = [c for c in TEN if c["n"] == n]
    monkeypatch.setattr(IT, "OFF", IT.OFF - {tuple(SILENT[n].removeprefix("off: ").split(" ", 1))})
    assert judged(case)["sentence"] == case["approved"]


def test_ten_of_them():
    assert len(TEN) == 10 and set(HIS_NOTE) <= {c["n"] for c in TEN}


B3 = next(c for c in TEN if c["n"] == "B3")


def test_his_note_marks_the_pieces_forked_now():
    got = judged(B3)
    assert got["marks"]["red"] == ["c4", "e4"] and got["marks"]["missed"] == ["f6", "e4"]


def test_where_the_reply_does_not_show_why_the_sentence_stays_as_approved():
    """8...d5 with a stored line that only steps aside, or one move of it: nothing is proven, so the approved sentence stands."""
    dr = next(d for d in IT.drafts(B3["item"]) if d["role"] == "missed" and d["span"] == "chain")
    s = B3["searches"]
    assert IT.prove(B3["item"], dr, lambda b, n: s[f"{b.fen()}|{n}"], lambda b, m=None: s[f"{b.fen()}|{m.uci() if m else ''}|test"]) is None
    assert WO.say(B3["item"], dr)["sentence"] == HIS_NOTE["B3"]
    for after in (["c4e2", "f6e4", "c3e4", "d5e4", "h2h4", "g8h8"], B3["item"]["after"][:1]):
        assert WO.say({**B3["item"], "after": after}, dr)["sentence"] == B3["approved"]


def test_at_most_two_short_sentences_and_only_after_a_miss():
    for c in TEN:
        if c["n"] in SILENT:
            continue
        got = judged(c)
        assert got["sentence"].count(". ") + 1 <= 2
        assert (got.get("why") is None) or got["sentence"] == HIS_NOTE.get(c["n"])


MENDS = {c["what"]: c for c in json.loads((Path(__file__).resolve().parent / "data" / "ship3_mends.json").read_text(encoding="utf-8"))}


def _drafted(item):
    return [WO.say(item, {**d, "fell": [d["unit"]]})["sentence"] for d in IT.drafts(item)]


@pytest.mark.parametrize("what", ["a piece comes back a move later", "as much comes back", "a queen for a queen and more"])
def test_no_loss_is_named_where_a_piece_comes_back(what):
    """The last checker: "you lose your bishop (10...Qxc4)" with 12.exf6 a knight for it says too much; the fork alone is said."""
    case = MENDS[what]
    assert ": you lose your " in case["before"]
    assert _drafted(case["item"]) == [case["before"].split(": you lose your ")[0] + "."]


def test_a_clean_piece_keeps_its_clause():
    case = MENDS["a clean piece keeps its clause"]
    assert _drafted(case["item"]) == [case["before"]]


def test_a_trap_his_own_line_plays_later_is_not_missed():
    """6.Bd3 d6 7.h3 c5 8.g4 cxd4 9.Nb1 Qa5+ 10.Bd2 Qd5 11.gxh5: the knight falls to the same move all the same."""
    case = MENDS["his own line plays the same trap later"]
    assert "traps the knight" in case["before"] and _drafted(case["item"]) == []


def test_a_piece_gets_away_only_where_it_cannot_be_won(monkeypatch):
    """9...f5 hits the queen; 10.Qe2 gets away, 10.Qxe4 fxe4 does not."""
    monkeypatch.setattr(WO, "_wins_nothing", lambda it: True)
    it = {"fen": "r2qk2r/ppp2ppp/8/3pP3/1b2n1Q1/8/PPP2PPP/RNBK1BNR b kq - 0 9", "uci": "f7f5"}
    line = type("Line", (), {"moves": []})()
    dr = {"line": line, "tactic": {"i": 0}, "unit": 30}       # g4
    assert WO.same_idea({**it, "after": ["g4e2", "d8e7", "g1h3"]}, dr) == "9...f5 hits the queen too, but it just moves away: 10.Qe2."
    assert WO.same_idea({**it, "after": ["g4e4", "f5e4", "g1h3"]}, dr) is None

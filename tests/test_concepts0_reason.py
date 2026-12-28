"""CONCEPTS-0 C: the quiet pair's walk and the candidate's rules, on hand-made positions (tools/concepts0/). No engine, no game of anyone's."""
from __future__ import annotations

import chess
import pytest

pytest.importorskip("tools.points0.measure")

from tools.concepts0 import detectors as D  # noqa: E402
from tools.concepts0 import pairs as P  # noqa: E402
from tools.concepts0 import reason as R  # noqa: E402

FEN = "4k3/pp3ppp/8/8/8/8/PP3PPP/R3K3 w - - 0 1"
OPEN = ["a1d1", "a7a6", "h2h3", "h7h6", "a2a3", "g7g6"]
SHUT = ["h2h3", "a7a6", "g2g3", "h7h6", "a2a3", "g7g6"]


def test_walk_stops_at_the_first_settled_ply():
    boards, t, caps = P.walk(FEN, OPEN + ["g2g3"])
    assert t == 6 and len(boards) == 7 and not caps


def test_walk_refuses():
    assert P.walk(FEN, OPEN[:4]) == "line short"
    assert P.walk(FEN, ["a1d5"] + OPEN[1:]) == "line illegal"
    assert P.walk("4k3/pp3ppp/8/8/8/8/PP3PPP/R3K2r w - - 0 1", ["e1d2", "h1a1", "h2h3", "h7h6", "a2a3", "g7g6"]) == "a capture not retaken at once"


def test_the_second_definition_reads_both_sides_threats_and_races():
    assert P.won_by_either(chess.Board("4k3/8/8/8/8/2n5/1P6/4K3 b - - 0 1"))            # White, not to move, can take the knight
    assert not P.won_by_either(chess.Board(FEN))
    assert P.racing(chess.Board("4k3/8/3P4/8/8/8/8/4K3 w - - 0 1")) and not P.racing(chess.Board("4k3/8/8/3P4/8/8/8/4K3 w - - 0 1"))


def item(**kw):
    b = chess.Board(FEN)
    a, z = R.replay(FEN, OPEN)[0], R.replay(FEN, SHUT)[0]
    d = [x - y for x, y in zip(D.net(a[-1], b.turn), D.net(z[-1], b.turn))]
    d1 = [x - y for x, y in zip(D.net(a[1], b.turn), D.net(z[1], b.turn))]
    return {"fen": FEN, "a": OPEN, "b": SHUT, "y": 0.10, "d": d, "d1": d1, "g_stm": 0.0, "g": {"rook_open": 0.08, "space": 0.01}} | kw


def test_a_candidate_names_the_rook_on_the_open_file():
    r = R.candidate(item())
    assert r["concept"] == "rook_open" and r["lead"] == "own-a" and r["side"] == "white" and r["immediate"] and r["moved"]
    assert r["claim"] == "In its line Rd1 gains White a rook on an open file; h3 does not."


@pytest.mark.parametrize("kw,why", [
    ({"y": 0.30}, "the model explains little of the gap"),
    ({"g": {"rook_open": 0.05, "space": 0.051}}, "it"),
    ({"g": {"rook_open": 0.03, "space": 0.02, "centre": 0.02}}, "no concept holds most of it"),
])
def test_silences(kw, why):
    r = R.candidate(item(**kw), 0)
    assert "silent" in r
    if why != "it":
        assert r["silent"] == why


def test_the_amended_rule_speaks_where_the_plans_is_silent():
    it = item(y=0.30)
    assert "silent" in R.candidate(it, 0) and R.candidate(it, 1)["concept"] == "rook_open"


def test_a_sign_against_the_plain_meaning_is_silent():
    it = item()
    it["d"][D.NAMES.index("rook_open")] = -1.0
    assert R.candidate(it)["silent"] == "the model's sign is against the plain meaning"


def test_not_the_moves_own():
    # the rook goes to the open file two moves later on the better line: a cause reached for further back
    late = ["h2h3", "a7a6", "a1d1", "h7h6", "a2a3", "g7g6"]
    other = ["g2g3", "a7a6", "h2h3", "h7h6", "a2a3", "g7g6"]
    b = chess.Board(FEN)
    a, z = R.replay(FEN, late)[0], R.replay(FEN, other)[0]
    it = item(a=late, b=other, d=[x - y for x, y in zip(D.net(a[-1], b.turn), D.net(z[-1], b.turn))], d1=[x - y for x, y in zip(D.net(a[1], b.turn), D.net(z[1], b.turn))])
    assert R.candidate(it)["silent"] == "not the move's own"


def test_the_claims_verb_follows_the_side_the_line_and_the_meaning():
    b = chess.Board(FEN)

    def say(n, who, line, too=False):
        return R.claim(n, (who, line), who == "own", b, "a1d1", "h2h3", too)
    assert say("space", "own", "a") == "In its line Rd1 gains White space; h3 does not."
    assert say("space", "own", "b") == "In its line h3 costs White space; Rd1 does not."
    assert say("space", "opp", "a") == "In its line Rd1 takes space from Black; h3 does not."
    assert say("space", "opp", "b", True) == "In its line h3 allows Black space; Rd1 does so less."
    assert say("holes", "own", "a") == "In its line Rd1 rids White of weak squares; h3 does not."
    assert say("holes", "own", "b") == "In its line h3 leaves White with weak squares; Rd1 does not."
    assert say("holes", "opp", "a") == "In its line Rd1 gives Black weak squares; h3 does not."
    assert say("holes", "opp", "b") == "In its line h3 rids Black of weak squares; Rd1 does not."


def test_every_concept_has_a_noun():
    assert set(R.NOUN) == set(D.NAMES)

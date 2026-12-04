"""CHECK-2 C (owner, 2026-12-04; CHECK.md "CHECK-2: the plan, fixed before any result"): a verdict only when it is stable,
else "Unclear: the engine's lines disagree here." naming the move it could not settle. S1 (two searches agree), S2 (Win
material from the engine's score, with a margin either side of its threshold), S3 (both), each a switch; on constructed
positions with scripted searches (no engine).

Constructed positions only: no game ids or player names (the test is published).
"""
import chess
import pytest

from zugzwang.core import line_check as LC
from zugzwang.core.line_check import Line

# a rook can take a knight the e6 pawn protects (White's balance at the start: 5 - 3 - 1 = +1)
GUARDED = "4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1"
# a rook can take a loose queen (White's balance at the start: 5 - 9 = -4)
LOOSE = "4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1"


def fen_after(start: str, *moves: str) -> str:
    b = chess.Board(start)
    for u in moves:
        b.push_uci(u)
    return b.fen()


def scripted(table):
    """A search answering each position (by FEN) with its scripted lines (move, cp, mate, pv), the side to move's view."""
    calls = []

    def search(board, depth, multipv, seconds):
        calls.append((board.fen(), depth, multipv, seconds))
        rows = table.get(board.fen())
        if rows is None:
            raise AssertionError(f"no scripted lines for {board.fen()}")
        return [Line(chess.Move.from_uci(m), cp, mate, [chess.Move.from_uci(u) for u in pv]) for m, cp, mate, pv in rows]
    search.calls = calls
    return search


def guarded(after_cp: int, after_pv: list[str]):
    """GUARDED, one move (Rxd5): the start, and the position after it (Black to move) with the scripted best line."""
    return {GUARDED: [("d1d5", 0, None, ["d1d5", "e8e7"])],
            fen_after(GUARDED, "d1d5"): [(after_pv[0], after_cp, None, after_pv)]}


def loose(after_cp: int | None, after_mate: int | None = None):
    return {LOOSE: [("d1d5", 900, None, ["d1d5", "e8e7"])],
            fen_after(LOOSE, "d1d5"): [("e8e7", after_cp, after_mate, ["e8e7", "e1e2"])]}


# ── the constants: the plan's numbers ──

def test_the_reading_kept_is_s2_and_the_numbers_are_the_plans():
    # CHECK-2 E: round 3 kept S2 (the score read), at setting A alone (review/scratch/check2/ROUND3.md)
    assert LC.TWO_SEARCHES is False and LC.SCORE_READ is True
    assert LC.reading_name(LC.TWO_SEARCHES, LC.SCORE_READ) == "S2"
    assert (LC.MOVE_DEPTH, LC.STABLE_DEPTH, LC.STABLE_HASH_MB, LC.STABLE_SEARCH_SECONDS) == (18, 22, 64, 60.0)
    assert LC.SEARCH_SECONDS == 10.0
    assert LC.SCORE_MARGIN == 0.75
    assert LC.UNCLEAR == "Unclear: the engine's lines disagree here."
    assert [LC.reading_name(a, b) for a, b in ((False, False), (True, False), (False, True), (True, True))] == \
        ["R0", "S1", "S2", "S3"]


# ── S2: the score read ──

def test_score_pawns_reads_the_engines_score_for_you():
    b = chess.Board(fen_after(LOOSE, "d1d5"))         # Black to move; White is "you"
    assert LC.score_pawns(Line(chess.Move.from_uci("e8e7"), -350, None, []), b, chess.WHITE) == 3.5
    assert LC.score_pawns(Line(chess.Move.from_uci("e8e7"), None, -3, []), b, chess.WHITE) == float("inf")
    assert LC.score_pawns(Line(chess.Move.from_uci("e8e7"), None, 2, []), b, chess.WHITE) == float("-inf")
    assert LC.score_pawns(None, b, chess.WHITE, "stalemate") == 0.0


@pytest.mark.parametrize("cp,verdict", [
    # base = -4; T = base + 1 - 0.75 = -3.75: holds at -3.0 or more, fails under -4.5, unclear between
    (-900, "holds"),            # +9.0 for White
    (300, "holds"),             # -3.0: exactly base + 1
    (310, "unclear"),           # -3.1
    (450, "unclear"),           # -4.5: not under T - margin
    (451, "breaks"),            # -4.51
])
def test_s2_holds_fails_or_is_unclear_by_the_margin(cp, verdict):
    r = LC.check_line(scripted(loose(cp)), LOOSE, ["d1d5"], "material", score_read=True)
    assert r["verdict"] == verdict
    assert r["reading"] == "S2"
    if verdict == "unclear":
        assert r["title"] == LC.UNCLEAR and r["at"] == 0
        assert r["sentences"] == ["It could not settle 1. Rxd5."]
        assert r["rows"] == [{"index": 0, "label": "1. Rxd5", "side": "you", "ok": None, "reason": LC.UNCLEAR_ROW}]
        assert r["marks"] == [] and r["show"] is None


def test_s2_reads_the_score_not_the_material_at_the_end_of_one_line():
    # the engine's line after Rxd5 recaptures (the material reading: no material won, it breaks) but its score is +3 for White
    t = guarded(-300, ["e6d5", "e1e2"])
    assert LC.check_line(scripted(t), GUARDED, ["d1d5"], "material", score_read=False)["verdict"] == "breaks"
    r = LC.check_line(scripted(t), GUARDED, ["d1d5"], "material", score_read=True)
    assert r["verdict"] == "holds"
    assert "at least the point of material you expected" in " ".join(r["sentences"])


def test_s2_mate_is_a_mate_score_and_never_unclear():
    t = loose(None, -2)                                # Black to move is mated in 2: a mate for White
    assert LC.check_line(scripted(t), LOOSE, ["d1d5"], "mate", score_read=True)["verdict"] == "holds"
    t = loose(-2000)                                   # +20 for White, no mate found
    assert LC.check_line(scripted(t), LOOSE, ["d1d5"], "mate", score_read=True)["verdict"] == "breaks"


# ── S1: two searches agree ──

def test_s1_gives_the_verdict_both_settings_give():
    a, b = scripted(guarded(200, ["e6d5", "e1e2"])), scripted(guarded(250, ["e6d5", "e1e2"]))
    r = LC.check_line(a, GUARDED, ["d1d5"], "material", two_searches=True, search_b=b, score_read=False)
    assert (r["verdict"], r["at"], r["reading"]) == ("breaks", 0, "S1")
    assert r["settings"] == {"A": {"verdict": "breaks", "at": 0, "depth": 18}, "B": {"verdict": "breaks", "at": 0, "depth": 22}}
    # every position searched at each setting's depth, MultiPV 3, with its own cap
    assert {(d, m, s) for _f, d, m, s in a.calls} == {(18, 3, 10.0)}
    assert {(d, m, s) for _f, d, m, s in b.calls} == {(22, 3, 60.0)}
    # the sentences come from the deeper setting
    assert r["depth"] == 22 and r["endDepth"] == 22


def test_s1_is_unclear_when_the_settings_disagree_and_names_the_move():
    a = scripted(guarded(200, ["e6d5", "e1e2"]))           # A: Black recaptures, the line breaks at Rxd5
    b = scripted(guarded(-400, ["e8e7", "e1e2"]))          # B: no recapture in its line, the rook is kept: holds
    r = LC.check_line(a, GUARDED, ["d1d5"], "material", two_searches=True, search_b=b)
    assert (r["verdict"], r["at"], r["title"]) == ("unclear", 0, LC.UNCLEAR)
    assert r["settings"]["A"]["verdict"] == "breaks" and r["settings"]["B"]["verdict"] == "holds"
    assert r["sentences"] == ["It could not settle 1. Rxd5."]


def test_s1_needs_setting_bs_search():
    with pytest.raises(ValueError):
        LC.check_line(scripted(loose(-900)), LOOSE, ["d1d5"], "material", two_searches=True)


def test_combine_names_the_earlier_move_or_the_one_that_is_named():
    assert LC._combine(("breaks", 2), ("breaks", 2), 4) == ("breaks", 2)
    assert LC._combine(("breaks", 2), ("assumes", 1), 4) == ("unclear", 1)
    assert LC._combine(("holds", None), ("breaks", 4), 4) == ("unclear", 4)
    assert LC._combine(("holds", None), ("same", None), 4) == ("unclear", 4)
    assert LC._combine(("unclear", 2), ("breaks", 0), 4) == ("unclear", 0)


# ── S3: the score read at both settings ──

def test_s3_needs_both_settings_score_reads_to_agree():
    a, b = scripted(loose(-900)), scripted(loose(-800))
    r = LC.check_line(a, LOOSE, ["d1d5"], "material", two_searches=True, score_read=True, search_b=b)
    assert (r["verdict"], r["reading"]) == ("holds", "S3")
    a, b = scripted(loose(-900)), scripted(loose(350))     # B's score sits inside the margin: unclear there
    r = LC.check_line(a, LOOSE, ["d1d5"], "material", two_searches=True, score_read=True, search_b=b)
    assert (r["verdict"], r["at"]) == ("unclear", 0)
    assert r["settings"]["B"] == {"verdict": "unclear", "at": 0, "depth": 22}


# ── the walk with an unclear position ──

def test_an_unclear_reply_check_after_a_bad_reply_is_unclear_not_assumed():
    """m1 fails against their best; their move is not their best; after it the score sits in the margin: unclear, at m1.
    1. Rd4 (no capture: -1.0 for White against Nf4, it fails) Ke7 (not their best) 2. Rxd5."""
    t = {
        GUARDED: [("d1d4", 0, None, ["d1d4", "d5f4"])],
        fen_after(GUARDED, "d1d4"): [("d5f4", 100, None, ["d5f4", "e1e2"])],               # E fails: no material
        # base +1: holds at +2.0 or more, fails under +0.5; after Ke7 and after Rxd5 the score is +1.0 for White: between
        fen_after(GUARDED, "d1d4", "e8e7"): [("d4d5", 100, None, ["d4d5", "e6d5"])],
        fen_after(GUARDED, "d1d4", "e8e7", "d4d5"): [("e6d5", -100, None, ["e6d5", "e1e2"])],
    }
    r = LC.check_line(scripted(t), GUARDED, ["d1d4", "e8e7", "d4d5"], "material", score_read=True)
    assert (r["verdict"], r["at"]) == ("unclear", 0)
    assert [row["ok"] for row in r["rows"]] == [None, None, None]
    assert r["rows"][1]["reason"] == "Not judged: the move before it could not be settled."
    # the same line with the score clear after Ke7 and Rxd5 assumes the reply, as the material reading's walk does
    t[fen_after(GUARDED, "d1d4", "e8e7")] = [("d4d5", 300, None, ["d4d5", "e6d5"])]
    t[fen_after(GUARDED, "d1d4", "e8e7", "d4d5")] = [("e6d5", -300, None, ["e6d5", "e1e2"])]
    r = LC.check_line(scripted(t), GUARDED, ["d1d4", "e8e7", "d4d5"], "material", score_read=True)
    assert (r["verdict"], r["at"]) == ("assumes", 1)


def test_the_reading_is_named_in_the_result_and_r0_is_unchanged():
    t = guarded(200, ["e6d5", "e1e2"])
    r = LC.check_line(scripted(t), GUARDED, ["d1d5"], "material", score_read=False)
    assert r["reading"] == "R0" and "settings" not in r
    assert r["verdict"] == "breaks" and r["title"] == "Your line breaks at 1. Rxd5"


# ── S2: a line ending on their move is judged at its end (B1; the C checker's round 1) ──

def _guarded_two(after_end_cp: int):
    """GUARDED, 1. Rd4 Ke7: after Rd4 +3 for White (holds: base + 1 is +2), the end (White to move) scripted"""
    return {GUARDED: [("d1d4", 0, None, ["d1d4", "e8e7"])],
            fen_after(GUARDED, "d1d4"): [("e8e7", -300, None, ["e8e7", "d4d5"])],
            fen_after(GUARDED, "d1d4", "e8e7"): [("d4d5", after_end_cp, None, ["d4d5", "e6d5"])]}


@pytest.mark.parametrize("end_cp,verdict", [(300, ("holds", None)), (100, ("unclear", 0)), (-300, ("breaks", 0))])
def test_s2_judges_the_end_of_a_line_that_ends_on_their_move(end_cp, verdict):
    r = LC.check_line(scripted(_guarded_two(end_cp)), GUARDED, ["d1d4", "e8e7"], "material", score_read=True)
    assert (r["verdict"], r["at"]) == verdict
    if verdict[0] == "unclear":
        assert r["sentences"] == ["It could not settle 1. Rd4."]
        assert r["rows"][0]["reason"] == LC.UNCLEAR_ROW and r["rows"][1]["ok"] is None
    if verdict[0] == "breaks":
        # their last move answers it, and the end's search (you to move) says why: the score there, not after Rd4 (C checker,
        # round 2: the sentence read the position after Rd4, where it holds)
        assert r["title"] == "Your line breaks at 1. Rd4"
        assert r["sentences"][0] == "1... Ke7 answers it: 2. Rxd5 exd5."
        assert r["sentences"][1] == ("Against the best defence the engine's score is about -3.0 for you: "
                                     "not the material you expected.")
        assert r["rows"][0]["ok"] is False and r["rows"][0]["reason"].endswith("1... Ke7 answers it.")
        assert r["rows"][1]["ok"] is True and r["rows"][1]["reason"].startswith("Black's best reply.")
        fen_end = fen_after(GUARDED, "d1d4")
        assert {"fen": fen_end, "kind": "arrow", "from": "e8", "to": "e7", "colour": "red"} in r["marks"]


def test_r0_is_unchanged_on_a_line_that_ends_on_their_move():
    # CHECK-1's walk does not read the end of such a line (found by the C checker; R0 is kept as CHECK-1 shipped it)
    r = LC.check_line(scripted(_guarded_two(-300)), GUARDED, ["d1d4", "e8e7"], "material", score_read=False)
    assert (r["reading"], r["verdict"], r["at"]) == ("R0", "holds", None)


def test_the_app_reads_s2_by_default():
    # CHECK-2 E: with no reading asked, check_line reads as the app does (S2, setting A alone)
    r = LC.check_line(scripted(guarded(-300, ["e6d5", "e1e2"])), GUARDED, ["d1d5"], "material")
    assert (r["reading"], r["verdict"]) == ("S2", "holds")
    assert "settings" not in r

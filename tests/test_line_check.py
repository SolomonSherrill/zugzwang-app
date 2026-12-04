"""Check my line's checker (CHECK-1 B1, B6; CHECK.md "The checker's definitions"): the verdicts on constructed positions
with a scripted search (no engine), and on the boards' cases CK1 and CK2 with Stockfish 18 (skipped without it).

Constructed positions only: no game ids or player names (the test is published). CK1 and CK2 are cited by their case keys.
"""
import chess
import pytest

from zugzwang.core import line_check as LC
from zugzwang.core.line_check import Line, Searched



@pytest.fixture(autouse=True)
def _chk1_reading(monkeypatch):
    """These tests are CHECK-1's reading (R0, the material on the board along the line). The app reads S2 since CHECK-2 E
    (line_check.SCORE_READ); its tests are tests/test_check2_stable.py and tests/test_check2_cases.py."""
    monkeypatch.setattr(LC, "SCORE_READ", False)
    monkeypatch.setattr(LC, "TWO_SEARCHES", False)

def scripted(table: dict[str, list[tuple[str, int | None, int | None, list[str]]]]):
    """A search that answers each position (by FEN) with its scripted lines: (move, cp, mate, pv), the side to move's view."""
    calls: list[tuple[str, int, int]] = []

    def search(board: chess.Board, depth: int, multipv: int, seconds: float) -> list[Line]:
        calls.append((board.fen(), depth, multipv))
        rows = table.get(board.fen())
        if rows is None:
            raise AssertionError(f"no scripted lines for {board.fen()}")
        return [Line(chess.Move.from_uci(m), cp, mate, [chess.Move.from_uci(u) for u in pv]) for m, cp, mate, pv in rows]
    search.calls = calls  # type: ignore[attr-defined]
    return search


def fen_after(start: str, *moves: str) -> str:
    b = chess.Board(start)
    for u in moves:
        b.push_uci(u)
    return b.fen()


# a rook can take a knight the e6 pawn protects, or a loose queen
GUARDED = "4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1"
LOOSE = "4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1"
MATE1 = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def guarded_table():
    return {
        GUARDED: [("e1e2", 0, None, ["e1e2"]), ("d1d5", -200, None, ["d1d5", "e6d5"])],
        fen_after(GUARDED, "d1d5"): [("e6d5", 200, None, ["e6d5", "e1e2"])],
        fen_after(GUARDED, "d1d5", "e8e7"): [("d5d1", 400, None, ["d5d1"])],
        fen_after(GUARDED, "d1d5", "e8e7", "d5d1"): [("e7e8", -400, None, ["e7e8"])],
        fen_after(GUARDED, "e1e2"): [("e8e7", 0, None, ["e8e7"])],
    }


# ── the board's facts ──

def test_balance_counts_material_for_the_side_named():
    b = chess.Board(LOOSE)
    assert LC.balance(b, chess.WHITE) == 5 - 9
    assert LC.balance(b, chess.BLACK) == 9 - 5


def test_settled_takes_the_position_after_the_last_capture_within_the_window():
    b = chess.Board(GUARDED)
    pv = [chess.Move.from_uci(u) for u in ("d1d5", "e6d5", "e1e2")]
    sb, eb, k = LC.settled(b, pv, chess.WHITE)
    assert (sb, eb, k) == (-1, -1, 2)


def test_parse_line_names_the_illegal_move():
    with pytest.raises(ValueError, match="Move 2 of the line"):
        LC.parse_line(GUARDED, ["d1d5", "d5d4"])
    with pytest.raises(ValueError, match="not a move"):
        LC.parse_line(GUARDED, ["zz"])


def test_what_a_move_does_in_words():
    b = chess.Board(LOOSE)
    assert LC.what_it_does(b, chess.Move.from_uci("d1d5")) == "Takes the queen on d5."
    assert LC.what_it_does(chess.Board(MATE1), chess.Move.from_uci("a1a8")) == "Checkmate."
    assert LC.move_label(chess.Board(fen_after(GUARDED, "d1d5")), chess.Move.from_uci("e6d5")) == "1... exd5"


# ── the verdicts ──

def test_winning_a_loose_queen_holds():
    s = scripted({LOOSE: [("d1d5", 900, None, ["d1d5"])], fen_after(LOOSE, "d1d5"): [("e8e7", -900, None, ["e8e7"])]})
    r = LC.check_line(s, LOOSE, ["d1d5"], "material")
    assert r["verdict"] == "holds" and r["title"] == "Your line holds"
    assert r["rows"][0]["ok"] is True and "Takes the queen on d5." in r["rows"][0]["reason"]
    assert r["sentences"][0].startswith("After the exchanges you are 9 points up on the start")


def test_taking_a_guarded_knight_breaks_at_the_capture_with_the_refutation_marked():
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5"], "material")
    assert r["verdict"] == "breaks" and r["at"] == 0
    assert r["title"] == "Your line breaks at 1. Rxd5"
    assert r["rows"][0]["ok"] is False and "1... exd5 answers it." in r["rows"][0]["reason"]
    after = fen_after(GUARDED, "d1d5")
    assert {"fen": after, "kind": "arrow", "from": "e6", "to": "d5", "colour": "red"} in r["marks"]
    assert all(m["fen"] == after for m in r["marks"])        # every mark is true on the position it names
    assert r["show"]["label"] == "Show 1. Ke2" and r["show"]["fromIndex"] == 0


def test_a_line_that_needs_a_bad_reply_assumes_it():
    def maia(start, moves, plies, we, be):
        assert plies == [1]
        return [{"moves": [["e8e7", 0.42], ["e6d5", 0.5]]}]
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5", "e8e7", "d5d1"], "material",
                      maia=maia, ratings=(1500, 1500))
    assert r["verdict"] == "assumes" and r["at"] == 1
    assert r["title"] == "Your line assumes 1... Ke7"
    assert r["rows"][1]["ok"] is False and r["rows"][1]["reason"].startswith("Not forced: 1... exd5 breaks your idea.")
    assert "Players at their level play 1... Ke7 42% of the time." in r["sentences"]
    assert r["maia"] == {"1": 0.42}


def test_a_reply_after_which_the_idea_fails_at_once_is_not_assumed():
    """CHECK.md "The walk": a line assumes their reply only when E holds right after it too (B2 round 1, two items)."""
    t = guarded_table()
    t[fen_after(GUARDED, "d1d5", "e8e7")] = [("d5d1", -50, None, ["d5d1", "e7f6", "d1d5", "e6d5"])]   # no gain after the reply
    r = LC.check_line(scripted(t), GUARDED, ["d1d5", "e8e7", "d5d1"], "material")
    assert r["verdict"] == "breaks" and r["at"] == 0


def test_a_reply_maia_was_not_asked_about_is_left_out_never_zero():
    """The checker's review (CHECK-1 B, mismatch 6): a reply missing from Maia's answer says nothing about players at
    their level; it is never "0%". The sidecar asks Maia for every legal move (check.py: top=None)."""
    def maia(start, moves, plies, we, be):
        return [{"moves": [["e6d5", 0.9]]}]
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5", "e8e7", "d5d1"], "material",
                      maia=maia, ratings=(1500, 1500))
    assert r["maia"] == {}
    assert not any("Players at their level" in s or "(0%)" in s for s in r["sentences"])
    assert not any("0%" in (row.get("reason") or "") for row in r["rows"])


def test_a_reply_few_players_choose_is_under_1_percent_never_zero():
    """B checker round 2: a share that rounds to 0 is said as "under 1%", not "0%"."""
    def maia(start, moves, plies, we, be):
        return [{"moves": [["e8e7", 0.003], ["e6d5", 0.9]]}]
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5", "e8e7", "d5d1"], "material",
                      maia=maia, ratings=(1500, 1500))
    assert "Players at their level play 1... Ke7 under 1% of the time." in r["sentences"]
    assert not any("0%" in s for s in r["sentences"])
    assert not any("0%" in (row.get("reason") or "") for row in r["rows"])
    assert any("Few players at their level play it (under 1%)." in (row.get("reason") or "") for row in r["rows"])


def test_the_sidecar_asks_maia_for_every_legal_move():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "sidecar" / "features" / "check.py").read_text(encoding="utf-8")
    assert "top=None" in src and "top=5" not in src


def test_without_maia_no_likelihood_is_guessed():
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5", "e8e7", "d5d1"], "material")
    assert r["maia"] == {} and not any("Players at their level" in s for s in r["sentences"])


def test_mate_in_one_holds_without_searching_the_mated_position():
    s = scripted({MATE1: [("a1a8", None, 1, ["a1a8"])]})
    r = LC.check_line(s, MATE1, ["a1a8"], "mate")
    assert r["verdict"] == "holds" and r["sentences"][0] == "Checkmate."
    assert [c[0] for c in s.calls] == [MATE1]


def test_why_not_that_a_worse_move_names_the_better_one():
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5"], "unsure")
    assert r["verdict"] == "worse" and r["title"] == "1. Ke2 is better"
    assert r["show"] == {"label": "Show 1. Ke2", "fromIndex": 0, "moves": ["e1e2"]}


def test_why_not_that_draws_his_move_and_the_best_on_the_start_position():
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5"], "unsure")
    assert {"fen": GUARDED, "kind": "arrow", "from": "d1", "to": "d5", "colour": "purple"} in r["marks"]
    assert {"fen": GUARDED, "kind": "arrow", "from": "e1", "to": "e2", "colour": "green"} in r["marks"]


def test_why_not_that_the_best_move_is_the_best_move():
    r = LC.check_line(scripted(guarded_table()), GUARDED, ["e1e2"], "unsure")
    assert r["verdict"] == "about" and r["title"] == "The best move"


def test_better_position_inside_the_margin_is_about_the_same():
    start = Searched(GUARDED, [Line(chess.Move.from_uci("e1e2"), 0, None, [])], 14)
    wp0 = LC.wp_you(start.lines[0], chess.Board(GUARDED), chess.WHITE)
    e = LC.judge_at("better", start, chess.WHITE, LC.balance(chess.Board(GUARDED), chess.WHITE), wp0)
    assert e.state == "same" and e.holds
    up = Searched(GUARDED, [Line(chess.Move.from_uci("e1e2"), 300, None, [])], 14)
    assert LC.judge_at("better", up, chess.WHITE, 1, wp0).state == "better"
    down = Searched(GUARDED, [Line(chess.Move.from_uci("e1e2"), -300, None, [])], 14)
    assert not LC.judge_at("better", down, chess.WHITE, 1, wp0).holds


def test_a_cancelled_check_returns_nothing():
    assert LC.check_line(scripted(guarded_table()), GUARDED, ["d1d5"], "material", is_cancelled=lambda: True) is None


def test_the_last_position_gets_the_end_depth():
    s = scripted(guarded_table())
    LC.check_line(s, GUARDED, ["d1d5"], "material", end_depth=22)
    assert s.calls == [(GUARDED, LC.MOVE_DEPTH, 3), (fen_after(GUARDED, "d1d5"), 22, 1)]


def test_an_unknown_expectation_or_an_empty_line_is_refused():
    with pytest.raises(ValueError):
        LC.check_line(scripted({}), GUARDED, ["d1d5"], "draw")
    with pytest.raises(ValueError):
        LC.check_line(scripted({}), GUARDED, [], "material")


# ── the boards' cases with Stockfish 18 (CHECK.md: CK1Breaks, CK2WhyNot) ──

CK_START = "rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5"


@pytest.fixture(scope="module")
def engine_search():
    from zugzwang.core.engine_locator import find_stockfish, popen_engine
    try:
        path = find_stockfish()
    except Exception:
        path = None
    if not path:
        pytest.skip("no Stockfish (tools/get_stockfish.sh)")
    eng = popen_engine(path)
    eng.configure({"Threads": 1, "Hash": 16})
    yield LC.engine_search(eng)
    eng.quit()


def test_ck1_queening_on_f1_breaks_at_the_promotion(engine_search):
    r = LC.check_line(engine_search, CK_START, ["g3g2", "f3h4", "g2f1q"], "material")
    assert r["verdict"] == "breaks" and r["title"] == "Your line breaks at 6... gxf1=Q+"


def test_ck1_queening_on_h1_holds(engine_search):
    r = LC.check_line(engine_search, CK_START, ["g3g2", "f3h4", "g2h1q"], "material")
    assert r["verdict"] == "holds"


def test_ck2_bb4_check_is_about_as_good_as_the_best(engine_search):
    r = LC.check_line(engine_search, CK_START, ["f8b4"], "unsure")
    assert r["verdict"] == "about"


def test_let_them_answer_finds_the_capture(engine_search):
    fen = fen_after(CK_START, "g3g2")
    assert LC.best_reply(engine_search, fen)["san"] == "Nxh4"

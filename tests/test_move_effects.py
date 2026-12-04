"""EFFECTS-3 B (EVAL.md "EFFECTS-3"): the "what the move does" line in the core (zugzwang/core/move_effects/) and in
rpc_explain_move's answer. Constructed positions only, no owner data, no engine (the stored lines are written by hand)."""
import chess
import pytest

import sidecar.main as sidecar
from zugzwang.core.database import Database, MoveAnalysis
from zugzwang.core.move_effects import effects as EF
from zugzwang.core.move_effects import line as L

# 1.e4 e5 2.Nf3: the e5 pawn is attacked by the knight and undefended
AFTER_NF3 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"


def test_a_cover_defends_and_the_studies_said_saves():
    # R15's note (EFFECTS-2's read): 2...Nc6 covers the pawn: "defends", not "saves"
    assert L.move_line(AFTER_NF3, "b8c6", ["f1b5", "a7a6"], "opening") == "defends your pawn and develops your knight"
    assert L.move_line(AFTER_NF3, "b8c6", ["f1b5", "a7a6"], "opening", switches=EF.ALL) == "saves your pawn and develops your knight"


def test_the_unit_moving_away_saves_it():
    # the knight on f6 is attacked by the pawn on e5; ...Nd5 moves it away: "saves your knight"
    fen = "rnbqkb1r/pppp1ppp/5n2/4P3/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 3"
    got = L.move_line(fen, "f6d5", ["d2d4", "d7d6"], "opening") or ""
    assert got.startswith("saves your knight"), got


def test_saved_by_taking_the_attacker_is_not_said():
    units = [(chess.E5, chess.PAWN)]
    b = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2")
    # a made-up move that neither moves the pawn nor covers it: the verb is "defends" with nothing to say
    y = chess.Move.from_uci("a7a6")
    a = b.copy()
    a.push(y)
    from zugzwang.core.move_effects import wording as W
    assert W.saved_how(b, y, a, units) == ("defends", [])


def test_only_shown_in_the_phases_that_passed():
    """EFFECTS-2B: the opening; EFFECTS-3 C: the middlegame 28 of 30 true, the endgame 29 of 30 (bar 27 of 30)."""
    assert L.SHOWN_PHASES == {"opening", "middlegame", "endgame"}
    assert L.shown_in("middlegame") and L.shown_in("endgame") and not L.shown_in(None)


def test_an_illegal_move_or_no_effect_gives_none():
    assert L.move_line(AFTER_NF3, "e1e2", [], "opening") is None


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "t.db")
    yield d
    d.close()


@pytest.fixture
def stored(db: Database):
    """1.e4 e5 2.Nf3 Nc6 3.Bb5, analysed by hand: every ply "best", the first two book moves."""
    moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"]
    pvs = [["e2e4", "e7e5"], ["e7e5", "g1f3"], ["g1f3", "b8c6"], ["b8c6", "f1b5", "a7a6"], ["f1b5", "a7a6", "b5a4"]]
    pgn = '[Event "t"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 *\n'
    b = chess.Board()
    gid = db.save_game(played_at="2026-12-04T00:00:00", player_color="black", skill_level=0, result="*",
                       termination="unterminated", move_count=5, pgn=pgn, final_fen=b.fen(), source="imported")
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    plies = []
    for i, mv in enumerate(moves):
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=pvs[i][0], pv_uci=" ".join(pvs[i]),
            score_before_cp=20, score_before_mate=None, score_after_cp=-20, score_after_mate=None,
            second_best_uci=None, second_best_cp=None, second_best_mate=None, classification="best",
            is_book=i < 2, lines=[{"cp": 20, "mate": None, "uci": pvs[i], "san": []}]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies)
    srv = object.__new__(sidecar.Server)
    srv._db = db
    return srv, gid


def test_the_answer_carries_the_line(stored):
    srv, gid = stored
    assert srv.rpc_explain_move(gid, 3)["effects_line"] == "defends your pawn and develops your knight"
    assert srv.rpc_explain_move(gid, 0)["effects_line"] is None                  # a book move


def test_a_phase_not_shown_has_no_line(stored, monkeypatch):
    srv, gid = stored
    monkeypatch.setattr(L, "SHOWN_PHASES", frozenset())
    assert srv.rpc_explain_move(gid, 3)["effects_line"] is None


def test_a_failure_costs_the_line_not_the_card(stored, monkeypatch):
    srv, gid = stored

    def boom(*_a, **_k):
        raise RuntimeError("x")
    monkeypatch.setattr(L, "move_line", boom)
    got = srv.rpc_explain_move(gid, 3)
    assert got["analysed"] is True and got["effects_line"] is None


def test_the_line_in_the_cards_voice():
    """EFFECTS-3 D: second person on the user's own moves and with no game, the sides' names otherwise (explain_text.voice_for's
    rule), on both sides where the game's side is unknown."""
    from zugzwang.core.explain_text import UNKNOWN_SIDE
    from zugzwang.core.move_effects.line import voiced
    w = chess.STARTING_FEN
    b = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    s = "threatens their queen (they can take back), gives you a passed pawn and leaves something of yours hanging"
    assert voiced(s, w, None) == s and voiced(s, w, "white") == s and voiced(s, b, "black") == s
    assert voiced(s, w, "black") == ("threatens Black's queen (Black can take back), gives White a passed pawn and leaves something "
                                     "of White's hanging")
    assert voiced("develops your knight and aims your bishop at their king", b, "white") == \
        "develops Black's knight and aims Black's bishop at White's king"
    assert voiced("develops your knight", w, UNKNOWN_SIDE) == "develops White's knight"
    assert voiced(None, w, "black") is None
    assert voiced("takes back the bishop", w, "black") == "takes back the bishop"


def test_rpc_the_opponents_move_names_the_sides(stored):
    srv, gid = stored
    mine = srv.rpc_explain_move(gid, 3)["effects_line"]          # the user plays Black: 2...Nc6 is his
    theirs = srv.rpc_explain_move(gid, 2)["effects_line"]        # 2.Nf3, the opponent's
    assert mine == "defends your pawn and develops your knight"
    assert theirs and "your" not in theirs and "their" not in theirs and "White's" in theirs

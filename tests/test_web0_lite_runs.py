"""WEB-0 B6 (WEB.md W2): a run of the website's lite engine is never standard. `standard_run_sql` counted every engine
other than 'Stockfish' as standard (for Lichess's own evals), so a lite run would have passed as a finished desktop run and
the game would never be analysed by the app. A lite run at any depth: not standard, the game stays pending, it replaces
no standard run and no standard run replaces it; Lichess's evals stay standard."""
import pytest

from zugzwang.core.database import Database, MoveAnalysis, run_slot, standard_run_sql
from zugzwang.core.db.model import LITE_ENGINE_PREFIX, is_lite_engine

PGN = '[Event "t"]\n[White "alice"]\n[Black "bob"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'
FENS = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"]
UCIS = ["e2e4", "e7e5"]
LITE = "Stockfish lite"


def _plies():
    return [MoveAnalysis(ply=i, fen_before=FENS[i], played_uci=UCIS[i], best_uci=UCIS[i], pv_uci=UCIS[i],
                         score_before_cp=20, score_before_mate=None, score_after_cp=-20, score_after_mate=None,
                         second_best_uci=None, second_best_cp=None, second_best_mate=None, classification="best",
                         is_book=False) for i in range(2)]


def _game(db, ext="1"):
    return db.save_game(played_at="2026-11-20T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                        termination="resignation", move_count=2, pgn=PGN, final_fen=FENS[1], source="chesscom",
                        external_id=ext)


def _run(db, gid, engine, depth):
    rid = db.save_analysis_run(game_id=gid, engine_name=engine, depth=depth)
    db.complete_analysis_run(rid, {}, white_accuracy=80.0, black_accuracy=70.0, plies=_plies())
    return rid


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "w.db")
    yield d
    d.close()


def test_the_lite_engine_has_its_own_slot_at_every_depth():
    assert LITE_ENGINE_PREFIX == LITE
    for depth in (14, 16, 18):
        assert run_slot(LITE, depth) == f"lite-depth-{depth}"
        assert run_slot(LITE + " 18 (web)", depth) != "standard"
    assert run_slot("Stockfish", 14) == "standard"
    assert run_slot("Lichess evals", 0) == "standard"
    assert is_lite_engine("stockfish LITE") and not is_lite_engine("Stockfish") and not is_lite_engine(None)


@pytest.mark.parametrize("depth", [14, 16, 18])
def test_a_lite_run_is_not_standard_and_the_game_stays_pending(db, depth):
    gid = _game(db)
    _run(db, gid, LITE, depth)
    assert db.load_standard_run(gid) is None
    assert [(r.engine_name, r.standard) for r in db.list_complete_runs(gid)] == [(LITE, False)]
    assert [g.id for g in db.games_pending_analysis("chesscom")] == [gid]
    assert db.games_with_standard_run([gid]) == set()


def test_a_lite_run_and_a_standard_run_never_replace_each_other(db):
    gid = _game(db)
    std = _run(db, gid, "Stockfish", 14)
    lite = _run(db, gid, LITE, 14)
    assert {r.id for r in db.list_complete_runs(gid)} == {std, lite}
    assert db.load_standard_run(gid).id == std
    std2 = _run(db, gid, "Stockfish", 14)
    assert {r.id for r in db.list_complete_runs(gid)} == {std2, lite}
    lite2 = _run(db, gid, LITE, 14)          # a new lite run at the same depth replaces the lite one only
    assert {r.id for r in db.list_complete_runs(gid)} == {std2, lite2}
    assert db.games_pending_analysis("chesscom") == []


def test_lichess_evals_stay_standard(db):
    gid = _game(db)
    rid = _run(db, gid, "Lichess evals", 0)
    assert db.load_standard_run(gid).id == rid
    assert db.games_pending_analysis("chesscom") == []


def test_the_sql_term_reads_the_prefix_case_insensitively(db):
    gid = _game(db)
    _run(db, gid, "STOCKFISH LITE", 14)
    n = db._conn.execute(f"SELECT COUNT(*) FROM analysis_runs r WHERE {standard_run_sql()}").fetchone()[0]
    assert n == 0

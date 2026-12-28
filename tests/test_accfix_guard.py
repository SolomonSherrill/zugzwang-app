"""ACC-FIX C4 (WEB.md "ACC-FIX", AF6-AF8; owner's go 2026-12-13): the accuracy guard (core/real_guard.py) at every step, the other
REAL values' ranges, and the start's repair (core/accuracy_repair.py) on a library holding a bad value.

The bad value is the one the owner's iPhone showed: 0x33333333 as a whole number, the low 32 bits of 67.3."""
import hashlib
import importlib.util
import json
import math
import shutil
import sqlite3
from pathlib import Path

import pytest

from zugzwang.core import accuracy_repair, labelling, real_guard
from zugzwang.core.database import Database, MoveAnalysis

_REPO = Path(__file__).resolve().parents[1]
BAD = float(0x33333333)
MADEUP = _REPO / "review" / "scratch" / "accfix" / "b3" / "madeup.db"     # B3: the made-up game reviewed by the desktop's core

PGN = '[Event "t"]\n[White "alice"]\n[Black "bob"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 Nc6 1-0\n'
FENS = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
        "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"]
UCIS = ["e2e4", "e7e5", "g1f3", "b8c6"]
SCORES = [(20, 35), (-35, -10), (10, 90), (-90, -95)]      # (before, after) from the mover's side: two costly moves


def _plies():
    return [MoveAnalysis(ply=i, fen_before=FENS[i], played_uci=UCIS[i], best_uci=UCIS[i], pv_uci=UCIS[i],
                         score_before_cp=SCORES[i][0], score_before_mate=None, score_after_cp=SCORES[i][1],
                         score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None,
                         classification="best", is_book=False) for i in range(4)]


def _game(db):
    return db.save_game(played_at="2026-12-13T01:05:00+00:00", player_color="black", skill_level=0, result="1-0",
                        termination="resignation", move_count=4, pgn=PGN, final_fen=FENS[3], source="chesscom",
                        external_id="accfix-1")


def _complete(db, white=None, black=None, summary=None):
    gid = _game(db)
    rid = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    s = summary if summary is not None else labelling.summary(_plies())
    db.complete_analysis_run(rid, s, white_accuracy=s["white"]["accuracy"] if white is None else white,
                             black_accuracy=s["black"]["accuracy"] if black is None else black, plies=_plies())
    return gid, rid


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "a.db")
    yield d
    d.close()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ── the guard's words ─────────────────────────────────────────────────────────────────────────────────────────────────


def test_the_value_the_iphone_showed_is_the_low_word_of_67_3():
    assert real_guard.low_word(67.3) == 0x33333333 == int(BAD)
    assert real_guard.relation(BAD, 67.3) == "the computed value's low 32 bits read as an integer"
    assert real_guard.describe(BAD) == "a whole number, over a million"


@pytest.mark.parametrize("x, ok", [(0.0, True), (100.0, True), (67.3, True), (100.01, False), (-0.1, False), (BAD, False),
                                   (math.nan, False), (math.inf, False), ("67.3", False), (True, False), (None, False)])
def test_an_accuracy_is_a_number_in_0_100(x, ok):
    assert real_guard.ok("accuracy", x) is ok


def test_a_report_keeps_the_reason_no_long_number():
    _w, b, s = real_guard.guard_accuracies({"white": {"accuracy": 84.5}, "black": {"accuracy": 67.3}}, 84.5, BAD)
    why = s["accuracyFault"]["black"]
    assert b is None and str(int(BAD)) not in why and "low 32 bits" in why
    assert not any(ch.isdigit() for ch in why.replace("32", ""))


# ── write ─────────────────────────────────────────────────────────────────────────────────────────────────────────────


def test_a_bad_accuracy_is_never_stored(db):
    good = labelling.summary(_plies())
    good["black"]["accuracy"] = 67.3                     # the summary's own value: the column's is its low word, as on the iPhone
    gid, rid = _complete(db, black=BAD, summary=good)
    row = db._conn.execute("SELECT white_accuracy, black_accuracy, payload_json FROM analysis_runs WHERE id=?",
                           (rid,)).fetchone()
    assert row[0] == good["white"]["accuracy"] and row[1] is None
    assert "low 32 bits" in json.loads(row[2])["accuracyFault"]["black"]
    run = db.load_latest_run(gid)
    assert run.black_accuracy is None and "low 32 bits" in run.accuracy_fault["black"]


@pytest.mark.parametrize("bad", [math.nan, math.inf, -1.0, 100.5])
def test_no_non_number_or_out_of_range_accuracy_is_stored(db, bad):
    _gid, rid = _complete(db, white=bad)
    assert db._conn.execute("SELECT white_accuracy FROM analysis_runs WHERE id=?", (rid,)).fetchone()[0] is None


def test_a_summary_holding_a_bad_accuracy_is_never_stored(db):
    s = labelling.summary(_plies())
    s["white"]["accuracy"] = BAD
    _gid, rid = _complete(db, white=50.0, summary=s)
    row = db._conn.execute("SELECT white_accuracy, payload_json FROM analysis_runs WHERE id=?", (rid,)).fetchone()
    assert row[0] is None and json.loads(row[1])["white"]["accuracy"] is None


def test_update_analysis_summary_and_the_relabel_go_through_the_guard(db):
    _gid, rid = _complete(db)
    db.update_analysis_summary(rid, {"white": {"accuracy": BAD}, "black": {"accuracy": 50.0}}, white_accuracy=BAD,
                               black_accuracy=50.0)
    assert tuple(db._conn.execute("SELECT white_accuracy, black_accuracy FROM analysis_runs WHERE id=?",
                                  (rid,)).fetchone()) == (None, 50.0)


# ── read ──────────────────────────────────────────────────────────────────────────────────────────────────────────────


def _poison(db, rid, white=None, black=BAD):
    db._conn.execute("UPDATE analysis_runs SET white_accuracy=COALESCE(?, white_accuracy), black_accuracy=? WHERE id=?",
                     (white, black, rid))
    db._conn.commit()


def test_a_stored_bad_accuracy_is_never_handed_on(db):
    s = labelling.summary(_plies())
    s["black"]["accuracy"] = 67.3
    gid, rid = _complete(db, summary=s)
    _poison(db, rid)
    run = db.load_latest_run(gid)
    assert run.black_accuracy is None and run.white_accuracy is not None
    assert run.accuracy_fault["black"].startswith("caught when read back: a whole number, over a million")
    assert "low 32 bits" in run.accuracy_fault["black"]
    for loader in (db.load_standard_run, lambda g: db.load_review_run(g, rid)):
        assert loader(gid).black_accuracy is None
    (_rec, summ), = db.list_games_with_runs()
    assert summ.black_accuracy is None


def test_the_games_list_home_and_insights_never_show_a_bad_accuracy(db):
    from zugzwang.core import games_list as GL, home_summary as HS
    gid, rid = _complete(db)
    _poison(db, rid, white=BAD)
    page = GL.games_page(db._conn, GL.GamesQuery())
    g = next(x for x in page["games"] if x["id"] == gid)
    assert (g["whiteAccuracy"], g["blackAccuracy"]) == (None, None)
    rows = [(gid, "2026-12-13T01:05:00+00:00", "black", "1-0", "resignation", "chesscom", "blitz", PGN, None, None,
             BAD, BAD, 1)]
    out = HS.summarize(rows, HS.parse_time("2026-12-13T02:00:00+00:00"))
    assert out["recent"][0]["accuracy"] is None and out["recent"][0]["opponentAccuracy"] is None
    assert [r[4] for r in db.insights_game_details()] == [None]


def test_the_games_list_and_home_name_the_runs_for_the_report(tmp_path):
    spec = importlib.util.spec_from_file_location("zugzwang_sidecar_main_accfix2", _REPO / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    app = object.__new__(sidecar.Server)
    app._db = Database(tmp_path / "s.db")
    try:
        _gid, rid = _complete(app._db)
        assert app.rpc_games_page()["accuracyFaults"] == []
        _poison(app._db, rid)
        f = app.rpc_games_page()["accuracyFaults"]
        assert [x["run"] for x in f] == [rid] and "over a million" in f[0]["why"] and str(int(BAD)) not in f[0]["why"]
        assert app.rpc_home_summary(now="2026-12-13T02:00:00+00:00")["accuracyFaults"] == f
    finally:
        app._db.close()


def test_a_bad_summary_accuracy_reaches_the_page_as_a_fault(tmp_path):
    spec = importlib.util.spec_from_file_location("zugzwang_sidecar_main_accfix3", _REPO / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    app = object.__new__(sidecar.Server)
    app._db = Database(tmp_path / "s.db")
    app._db_path = tmp_path / "s.db"
    app._openings = None
    app._coach = None
    try:
        gid, rid = _complete(app._db)
        p = json.loads(app._db._conn.execute("SELECT payload_json FROM analysis_runs WHERE id=?", (rid,)).fetchone()[0])
        p["white"]["accuracy"] = BAD
        app._db._conn.execute("UPDATE analysis_runs SET payload_json=? WHERE id=?", (json.dumps(p), rid))
        a = app.rpc_get_game(gid)["analysis"]
        assert a["summary"]["white"]["accuracy"] is None and "summary" in a["accuracyFault"]["white"]
    finally:
        app._db.close()


def test_get_game_hands_the_page_the_fault(tmp_path):
    spec = importlib.util.spec_from_file_location("zugzwang_sidecar_main_accfix", _REPO / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    app = object.__new__(sidecar.Server)
    app._db = Database(tmp_path / "s.db")
    app._db_path = tmp_path / "s.db"
    app._openings = None
    app._coach = None
    try:
        s = labelling.summary(_plies())
        s["black"]["accuracy"] = 67.3
        gid, rid = _complete(app._db, summary=s)
        _poison(app._db, rid)
        a = app.rpc_get_game(gid)["analysis"]
        assert a["blackAccuracy"] is None and "low 32 bits" in a["accuracyFault"]["black"]
        assert a["whiteAccuracy"] == labelling.summary(_plies())["white"]["accuracy"]
    finally:
        app._db.close()


# ── the other REAL values, by their ranges ────────────────────────────────────────────────────────────────────────────


def test_the_puzzle_rating_is_refused_out_of_range_and_never_read_out_of_range(db):
    db.save_puzzle_rating(1500.0, 80.0, 0.06)
    assert db.get_puzzle_rating() == (1500.0, 80.0, 0.06)
    for args in ((BAD, 80.0, 0.06), (1500.0, math.nan, 0.06), (1500.0, 80.0, 2.0)):
        with pytest.raises(real_guard.RealOutOfRange):
            db.save_puzzle_rating(*args)
    assert db.get_puzzle_rating() == (1500.0, 80.0, 0.06)
    # a bad stored rating is repaired when read: from the attempt log's newest rating in range, else the start
    db._conn.execute("UPDATE puzzle_rating SET rating=?, volatility=? WHERE id=1", (BAD, math.inf))
    assert db.get_puzzle_rating() == (800.0, 80.0, 0.06)
    db.save_puzzle_attempt(puzzle_id="p", session_id=None, mode="rated", solved=True, failed=False, used_hint=False,
                           gave_up=False, solve_time_s=12.5, rating_before=1500.0, rating_after=1512.5)
    db._conn.execute("UPDATE puzzle_rating SET rating=? WHERE id=1", (BAD,))
    assert db.get_puzzle_rating() == (1512.5, 80.0, 0.06)
    assert tuple(db._conn.execute("SELECT rating, rd, volatility FROM puzzle_rating WHERE id=1").fetchone()) == (
        1512.5, 80.0, 0.06)


def test_home_never_shows_a_bad_puzzle_rating():
    from zugzwang.core import home_summary as HS
    now = HS.parse_time("2026-12-13T02:00:00+00:00")
    assert HS.puzzle_row([("2026-12-12T01:00:00+00:00", 800.0, 810.0)], BAD, now) is None
    row = HS.puzzle_row([("2026-12-12T01:00:00+00:00", 800.0, BAD), ("2026-12-12T02:00:00+00:00", 800.0, 810.0)], 810.0, now)
    assert [p["rating"] for p in row["series"]] == [810]


@pytest.mark.parametrize("call", [
    lambda db: db.save_trainer_completion(eco="C20", name="x", color="white", mode="test", terminal_zobrist_hex="0",
                                            moves_played=5, errors_made=0, accuracy=BAD),
    lambda db: db.save_maia_run(1, "m", 1000, 1000, [{"ply": 0, "p_best": BAD, "p_played": 0.5, "top": []}], 1.0),
    lambda db: db.save_maia_run(1, "m", 1000, 1000, [], -1.0),
    lambda db: db.save_opponent_game(game_id=1, opponent="coach", engine="maia", model=None, label=None, target=None,
                                     shown=None, option=None, aim=None, speed=None, score=BAD, moments=[], reason=None),
    lambda db: db.save_timeline([(1, 1, 1, 1, "x", [("k", "w", "[]", "[]", "e4", "P", BAD, 0, "", "", "", "{}")], [])]),
])
def test_the_other_reals_are_refused_out_of_range(db, call):
    with pytest.raises(real_guard.RealOutOfRange):
        call(db)


def test_a_puzzle_attempt_and_a_practice_answer_are_refused_out_of_range(db):
    with pytest.raises(real_guard.RealOutOfRange):
        db.save_puzzle_attempt(puzzle_id="x", session_id=None, mode="rated", solved=True, failed=False, used_hint=False,
                               gave_up=False, solve_time_s=-1.0, rating_before=800.0, rating_after=810.0)
    with pytest.raises(real_guard.RealOutOfRange):
        db.add_practice_attempt(item_id=1, kind="moment", source="coach", at="2026-12-13T00:00:00Z", answer_uci="e2e4",
                                correct=False, time_ms=100, hint=False, revealed=False, loss=BAD, session=None)
    assert db._conn.execute("SELECT COUNT(*) FROM puzzle_attempts").fetchone()[0] == 0
    assert db._conn.execute("SELECT COUNT(*) FROM practice_attempts").fetchone()[0] == 0


# ── the repair at the start ───────────────────────────────────────────────────────────────────────────────────────────


def _moves(db, rid):
    return db._conn.execute("SELECT * FROM move_analyses WHERE run_id=? ORDER BY ply", (rid,)).fetchall()


def test_the_repair_works_the_accuracy_out_again_from_the_stored_moves(db):
    gid, rid = _complete(db)
    good = labelling.summary(_plies())
    moves = _moves(db, rid)
    _poison(db, rid, white=BAD, black=BAD)
    assert accuracy_repair.find(db) == [rid]
    out = accuracy_repair.repair(db)
    assert out == {"repaired": [rid], "failed": []}
    run = db.load_latest_run(gid)
    assert (run.white_accuracy, run.black_accuracy) == (good["white"]["accuracy"], good["black"]["accuracy"])
    assert run.accuracy_fault is None
    s = json.loads(run.payload_json)
    assert s["white"] == good["white"] and s["black"] == good["black"]
    assert "low 32 bits" in s["accuracyRepaired"]["white"] or "another value" in s["accuracyRepaired"]["white"]
    assert _moves(db, rid) == moves                                   # no move, label or score changed
    assert accuracy_repair.repair(db) == {"repaired": [], "failed": []}  # once: a second pass finds nothing


def test_the_repair_records_a_bad_summary_value_alone(db):
    gid, rid = _complete(db)
    p = json.loads(db._conn.execute("SELECT payload_json FROM analysis_runs WHERE id=?", (rid,)).fetchone()[0])
    p["black"]["accuracy"] = BAD
    db._conn.execute("UPDATE analysis_runs SET payload_json=? WHERE id=?", (json.dumps(p), rid))
    assert accuracy_repair.repair(db)["repaired"] == [rid]
    s = json.loads(db._conn.execute("SELECT payload_json FROM analysis_runs WHERE id=?", (rid,)).fetchone()[0])
    assert s["black"]["accuracy"] == labelling.summary(_plies())["black"]["accuracy"]
    assert s["accuracyRepaired"]["black"].startswith("the summary's: a whole number, over a million")


def test_the_repair_fixes_a_fault_the_write_guard_recorded(db):
    gid, rid = _complete(db, black=BAD)
    assert accuracy_repair.find(db) == [rid]
    accuracy_repair.repair(db)
    run = db.load_latest_run(gid)
    assert run.black_accuracy == labelling.summary(_plies())["black"]["accuracy"] and run.accuracy_fault is None


def test_the_repair_leaves_a_clean_library_byte_for_byte(tmp_path):
    p = tmp_path / "clean.db"
    d = Database(p)
    _complete(d)
    d._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    before = _sha(p)
    assert accuracy_repair.repair(d) == {"repaired": [], "failed": []}
    d._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert _sha(p) == before
    d.close()


def test_a_library_import_repairs_a_bad_accuracy(tmp_path):
    from zugzwang.core import library
    src = Database(tmp_path / "lib.db")
    _gid, rid = _complete(src)
    _poison(src, rid, white=BAD, black=BAD)
    src._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    src.close()
    d = Database(tmp_path / "main.db")
    try:
        out = library.import_library(d, str(tmp_path / "lib.db"))
        assert out["reviews"] == 1
        good = labelling.summary(_plies())
        assert tuple(d._conn.execute("SELECT white_accuracy, black_accuracy FROM analysis_runs").fetchone()) == (
            good["white"]["accuracy"], good["black"]["accuracy"])
    finally:
        d.close()


def test_a_library_import_brings_a_bad_practice_loss_in_as_none(tmp_path):
    """Checker round 3: the import's copy of practice_attempts holds the loss to 0-1 as add_practice_attempt does."""
    from zugzwang.core import library
    src = Database(tmp_path / "lib.db")
    gid = _game(src)
    item = src._conn.execute(
        "INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply, puzzle_id, created_at)"
        " VALUES ('game', 'find', 'fork', 'chance:fork', ?, 'e2e4', ?, NULL, 3, NULL, '2026-12-01T00:00:00+00:00')",
        (FENS[0], gid)).lastrowid
    for at, loss in (("2026-12-02T00:00:00+00:00", BAD), ("2026-12-03T00:00:00+00:00", 0.25)):
        src._conn.execute("INSERT INTO practice_attempts (item_id, kind, source, at, answer_uci, correct, loss)"
                          " VALUES (?, 'find', 'game', ?, 'e2e4', 0, ?)", (item, at, loss))
    src._conn.commit()
    src._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    src.close()
    d = Database(tmp_path / "main.db")
    try:
        out = library.import_library(d, str(tmp_path / "lib.db"))
        assert out["attempts"] == 2
        assert [r[0] for r in d._conn.execute("SELECT loss FROM practice_attempts ORDER BY at")] == [None, 0.25]
    finally:
        d.close()


@pytest.mark.skipif(not MADEUP.exists(), reason="B3's made-up library is not in this tree")
def test_the_repair_on_the_made_up_game_gives_the_desktops_accuracies(tmp_path):
    """B3: the desktop's core reviewed the made-up copy of the game at 84.5 / 67.3; the iPhone showed 0x33333333 for both."""
    p = tmp_path / "madeup.db"
    shutil.copy(MADEUP, p)
    con = sqlite3.connect(p)
    want = con.execute("SELECT id, white_accuracy, black_accuracy FROM analysis_runs WHERE completed_at IS NOT NULL").fetchall()
    con.execute("UPDATE analysis_runs SET white_accuracy=?, black_accuracy=?", (BAD, BAD))
    con.commit()
    con.close()
    d = Database(p)
    try:
        out = accuracy_repair.repair(d)
        assert out["failed"] == [] and sorted(out["repaired"]) == sorted(r[0] for r in want)
        got = d._conn.execute("SELECT id, white_accuracy, black_accuracy FROM analysis_runs WHERE completed_at IS NOT NULL"
                              ).fetchall()
        assert [tuple(r) for r in got] == want == [(want[0][0], 84.5, 67.3)]
        assert accuracy_repair.repair(d) == {"repaired": [], "failed": []}
    finally:
        d.close()

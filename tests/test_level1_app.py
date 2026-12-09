"""LEVEL-1 C (COACH.md "LEVEL-1"): difficulty at his level in the app. Maia's probabilities stored per move of his (schema v35)
by the sidecar's background fill, only with the model installed; Review's card on his misses ("Players at your level play
<move> N% of the time.", a second line, his time), the report's moments (PEER-FIND), Focus by the findable cost (P6, B3) and
Practice's order (findable misses after the focus themes). Maia itself is a stub here (no model, no numpy); constructed games
only (the test is published)."""
from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import chess
import pytest

from zugzwang.core import coach as CO
from zugzwang.core import level as LV
from zugzwang.core import practice as PR
from zugzwang.core.database import SCHEMA_VERSION, Database
from zugzwang.core.db.model import MoveAnalysis

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_level1", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

from features import level as FL  # noqa: E402

MOVES = ["e2e4", "e7e5", "a2a3", "b8c6"]
PGN = """[Event "Live Chess"]
[Site "Chess.com"]
[White "a"]
[Black "b"]
[Result "*"]
[WhiteElo "1034"]
[BlackElo "1100"]
[TimeControl "300"]

1. e4 {[%clk 0:04:58.5]} 1... e5 {[%clk 0:04:59]} 2. a3 {[%clk 0:04:57.1]} 2... Nc6 {[%clk 0:04:55]} *
"""
#: Maia's answer per ply (a stub): at ply 2 most players at his level play Nf3 (0.83)
MAIA = {0: [["e2e4", 0.6], ["d2d4", 0.3], ["c2c4", 0.1]],
        2: [["g1f3", 0.83], ["b1c3", 0.1], ["a2a3", 0.02]]}


class FakeRuntime:
    def __init__(self):
        self.calls = []

    def predict(self, *, model, start_fen, moves, plies, white_elo, black_elo, top, on_done, on_error, value=False):
        self.calls.append({"model": model, "moves": list(moves), "plies": list(plies), "white": white_elo, "black": black_elo})
        on_done([{"ply": p, "fen": "", "moves": MAIA.get(p, [["h2h3", 1.0]])} for p in plies])


def _game(db, *, source="chesscom", pgn=PGN, colour="white", ext="111"):
    gid = db.save_game(played_at="2026-12-01T10:00:00", player_color=colour, skill_level=0, result="*",
                       termination="unterminated", move_count=4, pgn=pgn, final_fen=chess.STARTING_FEN, source=source,
                       external_id=ext)
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    b = chess.Board()
    plies = []
    for i, mv in enumerate(MOVES):
        best = "g1f3" if i == 2 else mv
        cls = "mistake" if i == 2 else "best"
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=best, pv_uci=best,
            score_before_cp=80 if i == 2 else 30, score_before_mate=None, score_after_cp=-60 if i == 2 else 30,
            score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None, classification=cls,
            is_book=False, lines=[{"cp": 30, "mate": None, "uci": [best], "san": []}]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies)
    return gid, run


@pytest.fixture
def server(tmp_path, monkeypatch):
    db = Database(tmp_path / "l.db")
    s = object.__new__(sidecar.Server)
    s._db = db
    s._db_path = tmp_path / "l.db"
    rt = FakeRuntime()
    s._maia_runtime = lambda: rt
    s.post_call = lambda fn: fn()
    monkeypatch.setattr(FL, "ready", lambda: True)
    yield s, db, rt
    db.close()


def test_the_texts():
    assert LV.share(0.83169) == ("85%", 85)          # P4: the nearest 5 %
    assert LV.share(0.149) == ("less than 15%", 15)
    assert LV.share(0.95) == ("more than 95%", 95)
    easy = LV.lines("Rxa4+", 0.83169, [("Kc6", 0.05)], practised=True)
    assert easy == {"line": "Players at your level play Rxa4+ 85% of the time.", "share": 85,
                    "detail": "Most players at your level find this: Practice brings it back sooner."}
    assert LV.lines("Rxa4+", 0.6, [])["detail"] == "Most players at your level find this."
    hard = LV.lines("Rf1+", 0.0879, [("g5", 0.30), ("Ke5", 0.28), ("Ra3", 0.15)])
    assert hard["line"] == "A hard one: players at your level play Rf1+ less than 15% of the time."
    assert hard["detail"] == "More than half play g5 or Ke5 here."
    assert LV.lines("Rf1+", 0.2, [("g5", 0.2), ("Ke5", 0.2), ("Ra3", 0.05)])["detail"] is None
    assert LV.time_line(1.4, round(109.5)) == "You moved in 1.4 seconds, with 1:50 left."
    assert LV.time_line(0.7, 114.0) == "You moved in 0.7 seconds, with 1:54 left."
    assert LV.time_line(75, 3725) == "You moved in 1:15, with 1:02:05 left."
    assert LV.time_line(None, 30) is None


def test_the_ratings():
    from zugzwang.core.explorer import chesscom_to_lichess
    assert LV.ratings("chesscom", "blitz", PGN) == (chesscom_to_lichess(1034, "blitz")[0], chesscom_to_lichess(1100, "blitz")[0])
    # daily and classical by the rapid column (decided for the owner)
    assert LV.ratings("chesscom", "daily", PGN) == (chesscom_to_lichess(1034, "rapid")[0], chesscom_to_lichess(1100, "rapid")[0])
    assert LV.ratings("lichess", "blitz", PGN) == (1034, 1100)
    assert LV.ratings("imported", "blitz", PGN) is None
    assert LV.ratings("chesscom", "blitz", PGN.replace('[WhiteElo "1034"]\n', "")) is None


def test_schema_35_has_the_tables(server):
    _s, db, _rt = server
    assert SCHEMA_VERSION >= 35
    assert [r[1] for r in db._conn.execute("PRAGMA table_info(maia_moves)")] == ["run_id", "ply", "p_best", "p_played", "top_json"]
    assert "elo" in [r[1] for r in db._conn.execute("PRAGMA table_info(maia_runs)")]


def test_the_fill_stores_his_moves_once(server):
    s, db, rt = server
    gid, run = _game(db)
    s._start_level_fill()
    assert len(rt.calls) == 1 and rt.calls[0]["plies"] == [0, 2] and rt.calls[0]["moves"] == MOVES
    assert rt.calls[0]["model"] == LV.MODEL == "23m"
    rows = db.maia_moves(run)
    assert sorted(rows) == [0, 2]
    assert rows[2]["p_best"] == pytest.approx(0.83) and rows[2]["p_played"] == pytest.approx(0.02)
    assert rows[2]["top"][0] == ["g1f3", 0.83]
    assert db.runs_without_maia(LV.MODEL) == []
    s._start_level_fill()                              # nothing left: no prediction
    assert len(rt.calls) == 1
    assert s._level_busy is False


def test_the_fill_rebuilds_focus_when_it_ends(server):
    s, db, _rt = server
    _game(db)
    asked = []
    s._coach = type("C", (), {"rebuild": lambda self, pending=0: asked.append(pending)})()
    s._start_level_fill()
    assert asked == [0]


def test_a_game_with_no_rating_is_marked_and_not_predicted(server):
    s, db, rt = server
    _gid, run = _game(db, source="imported")
    s._start_level_fill()
    assert rt.calls == [] and db.maia_run_done(run) and db.maia_moves(run) == {}


def test_without_the_model_nothing_runs_or_shows(server, monkeypatch):
    s, db, rt = server
    gid, run = _game(db)
    monkeypatch.setattr(FL, "ready", lambda: False)
    s._start_level_fill()
    assert rt.calls == []
    assert s.rpc_explain_move(gid, 2, run)["level"] is None


def test_the_card_on_his_miss(server):
    s, db, _rt = server
    gid, run = _game(db)
    s._start_level_fill()
    lv = s.rpc_explain_move(gid, 2, run)["level"]
    assert lv["line"] == "Players at your level play Nf3 85% of the time."
    assert lv["detail"] == "Most players at your level find this."
    assert lv["time"] == "You moved in 1.4 seconds, with 4:57 left."
    assert s.rpc_explain_move(gid, 0, run)["level"] is None      # his best move: no line
    assert s.rpc_explain_move(gid, 1, run)["level"] is None      # the opponent's move


def test_the_report_moments_get_the_line(server):
    s, db, _rt = server
    gid, run = _game(db)
    s._start_level_fill()
    rep = {"moments": {"shown": [{"ply": 2, "yours": True}, {"ply": 1, "yours": False}]}}
    s._report_levels(gid, run, rep)
    assert rep["moments"]["shown"][0]["level"]["line"] == "Players at your level play Nf3 85% of the time."
    assert "level" not in rep["moments"]["shown"][1]


def test_black_moves_first_from_a_set_position():
    fen = "4k3/8/8/8/8/8/4P3/4K3 b - - 0 1"
    pgn = f'[Event "t"]\n[SetUp "1"]\n[FEN "{fen}"]\n[WhiteElo "1500"]\n[BlackElo "1500"]\n\n1... Kd7 2. e4 *\n'
    inp = {"colour": "black", "source": "lichess", "speed": "blitz", "pgn": pgn,
           "plies": [(0, "e8d7", "e8d7"), (1, "e2e4", "e2e4")]}
    plan = FL.fill_plan(inp)
    assert plan["start"] == fen and [p for p, _, _ in plan["mine"]] == [0]
    inp["colour"] = "white"
    assert [p for p, _, _ in FL.fill_plan(inp)["mine"]] == [1]


def _gm(gid, run_id, losses, played_at="2026-11-30T10:00:00"):
    ms = [CO.Moment(ply=p, kind="chance", outcome="missed", themes=["hanging"], fen=chess.STARTING_FEN, line=["e2e4"],
                    played="a2a3", key_move="e2e4", move_type="pawn", mate=False, gain=1.0) for p in losses]
    return CO.GameMoments(game_id=gid, key=str(gid), played_at=played_at, colour="white", opponent=None, fens={},
                          moments=ms, losses=dict(losses), run_id=run_id, source="chesscom")


def test_focus_weighs_the_loss_by_findability(server):
    _s, db, _rt = server
    gid, run = _game(db)
    db.save_maia_run(run, LV.MODEL, 1400, 1450, [{"ply": 2, "p_best": 0.5, "p_played": 0.1, "top": []}], 0.1)
    g = _gm(gid, run, {2: 0.4, 4: 0.2})
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    out, findable = FL.findable_losses(db, [g], now=now)
    assert findable and out[0].losses == {2: pytest.approx(0.2), 4: 0.0}      # a ply with no row counts p 0 (B3)
    other = _gm(gid + 100, run + 100, {2: 0.3})
    out, findable = FL.findable_losses(db, [g, other], now=now)                 # a window game without rows: CF1
    assert not findable and out[1].losses == {2: 0.3}


def test_practice_serves_findable_misses_after_the_focus_themes():
    def item(i, grp, day):
        return PR.Item(id=i, source="game", kind="find", theme=grp.split(":")[1], grp=grp, fen=chess.STARTING_FEN,
                       answer_uci="e2e4", played_at=f"2026-11-{day:02d}T10:00:00", ply=i)
    items = [item(1, "chance:fork", 20), item(2, "chance:hanging", 10), item(3, "chance:pin", 25), item(4, "chance:fork", 5)]
    now = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
    q = PR.build_queue(items, {}, now, focus_keys=["chance:fork"], findable={2})
    assert [it.id for it in q.new] == [1, 4, 2, 3]
    q = PR.build_queue(items, {}, now, focus_keys=["chance:fork"])
    assert [it.id for it in q.new] == [1, 4, 3, 2]

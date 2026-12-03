"""TRAINER-2 (DESIGN.md "TRAINER-2"): the v30 records and the sidecar's lines, choices, Replies and coverage."""
from __future__ import annotations
from tests.sidecar_patch import patch_sidecar

import sqlite3
import sys
import types
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sidecar"))
import main as sidecar  # noqa: E402

from zugzwang.core import open_schedule as OS  # noqa: E402
from zugzwang.core import trainer_lines as TL  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402
from tests.test_trainer_lines import BERLIN, ELITE, EXCH, LEVEL, MORPHY, RUY, board_of  # noqa: E402

D0 = date(2026, 12, 1)


def _sched(db, eco, name, color, step, due, clean=0, lapses=0):
    s = OS.Schedule(step=step, interval_days=OS.LADDER[step], due_on=due, state=OS._state_for(OS.LADDER[step]),
                    lapses=lapses, clean_runs=clean)
    db._write_schedule((eco, name, color), s, now="2026-12-01T00:00:00+00:00", source="test", last_run_at=None)


def test_merged_rows_keep_the_most_advanced_state_and_the_earliest_due_date(tmp_path):
    db = Database(tmp_path / "t.db")
    _sched(db, "C60", "Ruy Lopez", "white", 0, date(2026, 12, 5))
    _sched(db, "C70", "Ruy Lopez: Morphy Defense", "white", 3, date(2026, 12, 20), clean=4)
    _sched(db, "C78", "Ruy Lopez: Morphy Defense, x", "white", 1, date(2026, 12, 3))
    n = db.merge_line_schedules("Ruy Lopez", "white", ("C60", "Ruy Lopez"),
                                [("C70", "Ruy Lopez: Morphy Defense"), ("C78", "Ruy Lopez: Morphy Defense, x")])
    assert n == 2
    rows = db.all_line_schedules()
    assert list(rows) == [("C60", "Ruy Lopez", "white")]
    s = rows[("C60", "Ruy Lopez", "white")]["schedule"]
    assert (s.step, s.interval_days, s.state, s.clean_runs, s.due_on) == (3, 14, "learned", 4, date(2026, 12, 3))
    ev = db.trainer_line_events()
    assert [(e["kind"], e["name"], e["into_name"]) for e in ev] == [
        ("merge", "Ruy Lopez: Morphy Defense", "Ruy Lopez"), ("merge", "Ruy Lopez: Morphy Defense, x", "Ruy Lopez")]
    with pytest.raises(sqlite3.DatabaseError):
        db._conn.execute("DELETE FROM trainer_line_events")
    db.close()


def test_a_reset_line_is_new_again_and_recorded(tmp_path):
    db = Database(tmp_path / "t.db")
    _sched(db, "C65", "Ruy Lopez: Berlin Defense", "white", 2, date(2026, 12, 9))
    assert db.reset_line_schedule("Ruy Lopez", "white", "C65", "Ruy Lopez: Berlin Defense", why="choice")
    assert db.get_line_schedule("C65", "Ruy Lopez: Berlin Defense", "white") is None
    assert db.trainer_line_events()[0]["kind"] == "reset"
    assert not db.reset_line_schedule("Ruy Lopez", "white", "C65", "Ruy Lopez: Berlin Defense", why="choice")
    db.close()


def test_choices_replies_and_checks_are_stored(tmp_path):
    db = Database(tmp_path / "t.db")
    db.set_trainer_choice("Ruy Lopez", "white", "epd", "d2d3")
    assert db.trainer_choices("Ruy Lopez", "white") == {"epd": "d2d3"}
    db.set_trainer_choice("Ruy Lopez", "white", "epd", None)
    assert db.trainer_choices("Ruy Lopez", "white") == {}
    assert db.trainer_replies("Ruy Lopez") == "level"
    db.set_trainer_replies("Ruy Lopez", "elite")
    assert db.trainer_replies("Ruy Lopez") == "elite"
    with pytest.raises(ValueError):
        db.set_trainer_replies("Ruy Lopez", "random")
    db.put_trainer_checks({"e1": {"best": "e2e4", "loss": {"e2e4": 0.0, "d2d4": 0.01}}}, 14)
    assert db.trainer_checks() == {"e1": {"best": "e2e4", "loss": {"d2d4": 0.01, "e2e4": 0.0}}}
    db.close()


class _Fam:
    def __init__(self, name, names):
        self.name, self.names, self.lines = name, names, names
        self.eco_lo = self.eco_hi = names[0][0]
        self.first_move, self.total_weight, self.line_count = "e4", 100, len(names)
        self.threshold, self.available, self.sample_moves, self.shared_moves = 0.1, True, "", ""


FAMS = [_Fam("Ruy Lopez", [RUY, MORPHY, EXCH, BERLIN])]


@pytest.fixture
def srv(tmp_path, monkeypatch):
    s = object.__new__(sidecar.Server)
    s._db = Database(tmp_path / "t.db")
    s._trainer_openings = types.SimpleNamespace(family_index=lambda: FAMS, has_book=True)
    s._openings = s._trainer_openings
    s._coverage = types.SimpleNamespace(running=lambda: False)
    patch_sidecar(monkeypatch, sidecar, "_today", lambda: D0)
    monkeypatch.setattr(TL, "MIN_LINE_SHARE", 0.0)
    place = {"files": ["level-blitz-5"], "label": "Lichess blitz games 1400–1599", "lichessRating": 1500, "speed": "blitz"}

    def sources(family, replies=None):
        r = replies or s._db.trainer_replies(family)
        return (TL.Sources(elite=ELITE, level=LEVEL, replies=r),
                {"place": place, "levelInstalled": True, "levelMissing": [], "strongInstalled": False,
                 "strongMissing": [], "strongBytes": 0, "eliteFrom": "elite", "replies": r})
    monkeypatch.setattr(s, "_t2_sources", sources, raising=False)
    yield s
    s._db.close()


def test_the_family_payload_has_extended_lines_and_progress(srv):
    f = srv.rpc_trainer_family("Ruy Lopez", "white")
    names = {l["name"] for l in f["lines"]}
    assert "Ruy Lopez: Exchange Variation" not in names                    # the user's alternative to 4.Ba4
    berlin = next(l for l in f["lines"] if l["name"] == "Ruy Lopez: Berlin Defense")
    assert berlin["san"][:8] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6", "O-O", "Bc5"] and berlin["named"] == 6
    assert berlin["steps"][7]["share"] == 0.6
    assert f["progress"] == {"lines": len(f["lines"]), "learned": 0, "learning": 0, "due": 0, "covered": 0.0,
                             "coveredLearning": 0.0}
    assert f["replies"] == "level" and f["level"]["installed"]


def test_learned_lines_cover_their_share_and_learning_ones_show_apart(srv):
    _sched(srv._db, "C65", "Ruy Lopez: Berlin Defense", "white", 3, date(2026, 12, 20))   # learned
    _sched(srv._db, "C70", "Ruy Lopez: Morphy Defense", "white", 0, date(2026, 12, 2))    # learning
    f = srv.rpc_trainer_family("Ruy Lopez", "white")
    p = f["progress"]
    assert (p["learned"], p["learning"]) == (1, 1)
    assert p["covered"] == pytest.approx(0.2)                               # every 3...Nf6 game (one Berlin line)
    assert p["coveredLearning"] == pytest.approx(0.3)                       # 3...a6
    lobby = srv.rpc_trainer_lobby()
    ruy = lobby["families"][0]
    assert ruy["color"] == "white" and ruy["progress"]["covered"] == pytest.approx(0.2)


def test_use_this_move_instead_rebuilds_the_line_and_it_starts_new(srv):
    _sched(srv._db, "C65", "Ruy Lopez: Berlin Defense", "white", 2, date(2026, 12, 9))
    _sched(srv._db, "C70", "Ruy Lopez: Morphy Defense", "white", 2, date(2026, 12, 9))
    fen = board_of("e4 e5 Nf3 Nc6 Bb5 Nf6").fen()
    out = srv.rpc_trainer_choose("Ruy Lopez", "white", fen, "d2d3")
    berlin = next(l for l in out["lines"] if l["name"] == "Ruy Lopez: Berlin Defense")
    assert berlin["san"][6] == "d3" and berlin["steps"][6]["source"] == "choice"
    assert out["reset"] == [{"eco": "C65", "name": "Ruy Lopez: Berlin Defense"}]
    assert berlin["schedule"]["white"]["state"] == "new"
    morphy = next(l for l in out["lines"] if l["name"] == "Ruy Lopez: Morphy Defense")
    assert morphy["schedule"]["white"]["state"] == "learning"               # a line before the change keeps its progress
    back = srv.rpc_trainer_choose("Ruy Lopez", "white", fen, None)
    assert next(l for l in back["lines"] if l["name"] == "Ruy Lopez: Berlin Defense")["san"][6] == "O-O"
    with pytest.raises(ValueError):
        srv.rpc_trainer_choose("Ruy Lopez", "white", fen, "e1e8")


def test_replies_switch_to_the_main_line(srv):
    f = srv.rpc_trainer_replies("Ruy Lopez", "elite", "white")
    assert f["replies"] == "elite"
    berlin = next(l for l in f["lines"] if l["name"].startswith("Ruy Lopez: Berlin"))
    assert berlin["san"][7] == "Nxe4"                                        # the elite book's reply after 4.O-O

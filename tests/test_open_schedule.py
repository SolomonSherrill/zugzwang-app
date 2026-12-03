"""OPEN-2 B (DESIGN.md "OPEN-2: Learn, Test, Review and the schedule"): the review schedule's rule, version 1, on dates
with a fixed clock; the run log (append-only); migration v29's mapping of today's records; the sidecar's trainer_run,
trainer_due and the lobby's counts."""
import importlib.util
import sqlite3
import types
from datetime import date, timedelta
from pathlib import Path
from tests.sidecar_patch import patch_sidecar

import pytest

import zugzwang.config as C
from zugzwang.core import open_schedule as OS
from zugzwang.core.database import SCHEMA_VERSION, Database

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_os", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

D0 = date(2026, 12, 1)
SCANDI = ("B01", "Scandinavian Defense")


def day(n: int) -> date:
    return D0 + timedelta(days=n)


# ── the rule (pure) ────────────────────────────────────────────────────────────

def test_the_ladder_and_learned_are_as_recorded():
    assert OS.LADDER == (1, 3, 7, 14, 30, 60, 120)
    assert OS.LEARNED_DAYS == 14


def test_learn_leaves_a_new_line_learning_and_due_tomorrow():
    s = OS.after_learn(None, D0)
    assert (s.step, s.interval_days, s.due_on, s.state) == (0, 1, day(1), "learning")
    assert OS.shown_state(s, D0) == "learning"
    assert OS.shown_state(s, day(1)) == "due"


def test_clean_runs_on_their_due_dates_climb_the_ladder_to_learned():
    s = OS.after_learn(None, D0)
    seen = []
    t = s.due_on
    for _ in range(3):
        s = OS.after_test(s, t, errors=0, hints=0)
        seen.append((s.interval_days, OS.shown_state(s, t)))
        t = s.due_on
    assert seen == [(3, "learning"), (7, "learning"), (14, "learned")]
    assert s.due_on == day(1 + 3 + 7 + 14)


def test_a_clean_run_before_its_due_date_changes_nothing_but_the_count():
    s = OS.after_test(OS.after_learn(None, D0), day(1), errors=0, hints=0)      # interval 3, due day 4
    early = OS.after_test(s, day(2), errors=0, hints=0)
    assert (early.step, early.interval_days, early.due_on) == (s.step, s.interval_days, s.due_on)
    assert early.clean_runs == s.clean_runs + 1


@pytest.mark.parametrize("errors,hints", [(1, 0), (3, 2)])
def test_a_miss_brings_the_line_back_tomorrow(errors, hints):
    s = OS.after_learn(None, D0)
    t = s.due_on
    for _ in range(4):                                       # to 30 days
        s = OS.after_test(s, t, errors=0, hints=0)
        t = s.due_on
    assert s.interval_days == 30 and OS.shown_state(s, t - timedelta(days=1)) == "learned"
    missed = OS.after_test(s, t, errors=errors, hints=hints)
    assert (missed.step, missed.interval_days, missed.due_on) == (0, 1, t + timedelta(days=1))
    assert missed.interval_days < s.interval_days and missed.lapses == s.lapses + 1
    assert OS.shown_state(missed, t) == "learning"


def test_a_miss_before_the_due_date_also_brings_it_back_sooner():
    s = OS.Schedule(step=4, interval_days=30, due_on=day(20), state="learned")
    m = OS.after_test(s, D0, errors=1, hints=0)
    assert m.due_on == day(1) < s.due_on


def test_a_first_test_of_a_new_line():
    clean = OS.after_test(None, D0, errors=0, hints=0)
    miss = OS.after_test(None, D0, errors=1, hints=0)
    assert (clean.interval_days, clean.due_on, clean.clean_runs, clean.lapses) == (1, day(1), 1, 0)
    assert (miss.interval_days, miss.due_on, miss.clean_runs, miss.lapses) == (1, day(1), 0, 1)


def test_learn_never_lengthens_an_interval_nor_moves_a_due_date_later():
    learned = OS.Schedule(step=4, interval_days=30, due_on=day(20), state="learned")
    s = OS.after_learn(learned, D0)
    assert (s.step, s.interval_days, s.state) == (4, 30, "learned") and s.due_on == day(1)   # brought to tomorrow
    overdue = OS.Schedule(step=1, interval_days=3, due_on=day(-2), state="learning")
    s = OS.after_learn(overdue, D0)
    assert s.due_on == day(-2) and s.interval_days == 3                                      # never later


def test_the_top_of_the_ladder_holds():
    s = OS.Schedule(step=6, interval_days=120, due_on=D0, state="learned")
    assert OS.after_test(s, D0, errors=0, hints=0).interval_days == 120


def test_a_runs_own_accuracy():
    assert OS.run_accuracy(8, 1, 1) == pytest.approx(0.75)
    assert OS.run_accuracy(2, 3, 0) == 0.0
    assert OS.run_accuracy(0, 0, 0) is None


def test_after_run_dispatches_by_mode_and_refuses_others():
    assert OS.after_run(None, D0, "learn", errors=5, hints=5).due_on == day(1)
    assert OS.after_run(None, D0, "review", errors=0, hints=0).clean_runs == 1
    with pytest.raises(ValueError):
        OS.after_run(None, D0, "drill", errors=0, hints=0)


# ── the database: the run log and the mapping ──────────────────────────────────

def test_a_run_is_logged_with_its_own_accuracy_and_the_schedule_moves(tmp_path):
    db = Database(tmp_path / "t.db")
    after, run = db.record_trainer_run(eco=SCANDI[0], name=SCANDI[1], color="black", mode="test", today=D0, moves=8,
                                       errors=1, hints=1, ended="line_end", accept="line", replies="pinned")
    assert run["accuracy"] == pytest.approx(0.75) and run["result"] == "miss"
    assert (run["mode"], run["moves"], run["errors"], run["hints"], run["ended"]) == ("test", 8, 1, 1, "line_end")
    assert (run["due_before"], run["due_after"], run["interval_after"], run["on_day"]) == (None, "2026-12-02", 1, "2026-12-01")
    assert db.get_line_schedule(*SCANDI, "black") == after
    assert db.get_line_schedule(*SCANDI, "white") is None
    _, learn = db.record_trainer_run(eco=SCANDI[0], name=SCANDI[1], color="black", mode="learn", today=D0, moves=8,
                                     errors=2, hints=0, ended="line_end")
    assert learn["accuracy"] is None and learn["result"] == "learned"
    assert [r["mode"] for r in db.trainer_runs(*SCANDI, "black")] == ["test", "learn"]
    db.close()


def test_the_run_log_is_append_only(tmp_path):
    db = Database(tmp_path / "t.db")
    db.record_trainer_run(eco=SCANDI[0], name=SCANDI[1], color="white", mode="test", today=D0, moves=4, errors=0,
                          hints=0, ended="book_end")
    for sql in ("UPDATE opening_trainer_runs SET errors = 9", "DELETE FROM opening_trainer_runs"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            db._conn.execute(sql)
    db.close()


def _progress(db, eco, name, color, attempts, completions, distinct, best):
    db._conn.execute(
        "INSERT INTO opening_trainer_progress (eco, name, color, attempts, completions, distinct_lines, best_accuracy)"
        " VALUES (?,?,?,?,?,?,?)", (eco, name, color, attempts, completions, distinct, best))


def test_the_mapping_keeps_every_record_and_spreads_mastered_lines(tmp_path):
    db = Database(tmp_path / "t.db")
    db._conn.execute("DELETE FROM opening_line_schedule")
    m = C.TRAINER_MASTERY_MIN_ACCURACY
    for i in range(9):                                       # nine mastered
        _progress(db, f"C{i:02d}", "Mastered line", "white", 5, 4, 3, m)
    _progress(db, "B01", "Finished line", "black", 2, 1, 1, 0.5)
    _progress(db, "B02", "Tried line", "white", 1, 0, 0, None)
    _progress(db, "B03", "Ends but weak", "white", 6, 5, 4, m - 0.01)
    before = [tuple(r) for r in db._conn.execute("SELECT * FROM opening_trainer_progress ORDER BY eco").fetchall()]
    assert db.map_trainer_progress_to_schedule(D0) == 12
    assert db.map_trainer_progress_to_schedule(D0) == 0                 # once per row
    after = [tuple(r) for r in db._conn.execute("SELECT * FROM opening_trainer_progress ORDER BY eco").fetchall()]
    assert before == after                                              # nothing changed in the record
    rows = db.all_line_schedules()
    mastered = sorted((k, v["schedule"]) for k, v in rows.items() if k[1] == "Mastered line")
    assert all(s.state == "learned" and s.interval_days == 14 for _, s in mastered)
    assert [s.due_on for _, s in mastered] == [day(1 + i % 7) for i in range(9)]
    for name in ("Finished line", "Tried line", "Ends but weak"):
        (s,) = [v["schedule"] for k, v in rows.items() if k[1] == name]
        assert (s.state, s.interval_days, s.due_on) == ("learning", 1, D0)
        assert OS.shown_state(s, D0) == "due"
    db.close()


def test_the_migration_maps_an_older_database_once(tmp_path):
    path = tmp_path / "old.db"
    db = Database(path)
    _progress(db, "B01", "Scandinavian Defense", "white", 3, 3, 3, 1.0)
    db._conn.execute("DROP TABLE opening_line_schedule")                 # as before v29
    db._conn.commit()
    db.close()
    db = Database(path)
    (row,) = db.all_line_schedules().values()
    assert row["schedule"].state == "learned"
    db._conn.execute("UPDATE opening_line_schedule SET due_on = '2030-01-01'")
    db._conn.commit()
    db.close()
    db = Database(path)                                                  # opened again: not mapped again
    (row,) = db.all_line_schedules().values()
    assert row["schedule"].due_on == date(2030, 1, 1)
    assert db._conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == str(SCHEMA_VERSION)
    db.close()


# ── the sidecar ────────────────────────────────────────────────────────────────

class _Fam:
    def __init__(self, name, lines):
        self.name, self.lines = name, lines
        self.names = lines                  # TRAINER-2: every name of the family (extended and merged by the trainer)
        self.eco_lo = self.eco_hi = lines[0][0]
        self.first_move, self.total_weight, self.line_count = "e4", 100, len(lines)
        self.threshold, self.available, self.sample_moves, self.shared_moves = 0.1, True, "1. e4 d5", "1. e4 d5"


START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
FAMS = [
    _Fam("Scandinavian Defense", [("B01", "Scandinavian Defense", START, "1. e4 d5"),
                                  ("B01", "Scandinavian Defense: Main Line", START, "1. e4 d5 2. exd5 Qxd5")]),
    _Fam("Sicilian Defense", [("B20", "Sicilian Defense", START, "1. e4 c5")]),
]


@pytest.fixture
def srv(tmp_path, monkeypatch):
    s = object.__new__(sidecar.Server)
    s._db = Database(tmp_path / "t.db")
    s._trainer_openings = types.SimpleNamespace(family_index=lambda: FAMS, has_book=True)
    s._openings = s._trainer_openings
    s._coverage = types.SimpleNamespace(running=lambda: False)
    clock = {"today": D0}
    patch_sidecar(monkeypatch, sidecar, "_today", lambda: clock["today"])
    s.clock = clock
    yield s
    s._db.close()


def _run(s, name, color, mode, errors=0, hints=0, eco="B01"):
    return s.rpc_trainer_run(eco=eco, name=name, color=color, mode=mode, moves=4, errors=errors, hints=hints,
                             ended="line_end", accept="line", replies="pinned")


def test_each_mode_moves_the_schedule_through_the_rpc(srv):
    name = "Scandinavian Defense"
    out = _run(srv, name, "white", "learn")
    assert out["schedule"]["white"] == {"state": "learning", "dueOn": "2026-12-02", "intervalDays": 1, "dueInDays": 1}
    assert out["schedule"]["black"]["state"] == "new"
    srv.clock["today"] = day(1)
    out = _run(srv, name, "white", "test")
    assert out["schedule"]["white"]["intervalDays"] == 3 and out["run"]["result"] == "clean"
    srv.clock["today"] = day(4)
    out = _run(srv, name, "white", "review", errors=1)
    assert out["schedule"]["white"] == {"state": "learning", "dueOn": "2026-12-06", "intervalDays": 1, "dueInDays": 1}
    assert [r["mode"] for r in srv._db.trainer_runs("B01", name, "white")] == ["learn", "test", "review"]


def test_review_takes_the_oldest_due_first_and_home_matches_the_lobby(srv):
    _run(srv, "Scandinavian Defense", "white", "learn")                         # due day 1
    srv.clock["today"] = day(-3)
    _run(srv, "Sicilian Defense", "black", "learn", eco="B20")                   # due day -2
    _run(srv, "Scandinavian Defense: Main Line", "black", "learn")             # due day -2
    srv.clock["today"] = day(5)
    due = srv.rpc_trainer_due()
    # TRAINER-2 B2: the two names extend to one line (no book here: 1...d5 is a prefix of the Main Line), so the Main
    # Line's black row merged into the line's kept name, the most general, and the merge is recorded
    assert [(q["name"], q["color"], q["dueOn"]) for q in due["queue"]] == [
        ("Sicilian Defense", "black", "2026-11-29"),                           # same day: run longer ago first
        ("Scandinavian Defense", "black", "2026-11-29"),
        ("Scandinavian Defense", "white", "2026-12-02"),
    ]
    assert due["queue"][1]["uci"] == ["e2e4", "d7d5", "e4d5", "d8d5"] and due["queue"][1]["family"] == "Scandinavian Defense"
    ev = srv._db.trainer_line_events()
    assert [(e["kind"], e["name"], e["into_name"], e["color"]) for e in ev] == [
        ("merge", "Scandinavian Defense: Main Line", "Scandinavian Defense", "black")]
    lobby = srv.rpc_trainer_lobby()
    assert lobby["due"] == due["count"] == 3
    by = {f["name"]: f for f in lobby["families"]}
    assert (by["Scandinavian Defense"]["due"], by["Sicilian Defense"]["due"]) == (2, 1)


def test_nothing_is_due_before_its_day_and_a_line_outside_the_book_is_not_offered(srv):
    _run(srv, "Scandinavian Defense", "white", "learn")
    _run(srv, "Not in the book (from Analysis)", "white", "learn", eco="C00")
    assert srv.rpc_trainer_due()["count"] == 0
    srv.clock["today"] = day(1)
    due = srv.rpc_trainer_due()
    assert [q["name"] for q in due["queue"]] == ["Scandinavian Defense"]
    assert srv.rpc_trainer_lobby()["due"] == 1


def test_the_family_lines_carry_their_schedule(srv):
    _run(srv, "Scandinavian Defense", "black", "learn")
    fam = srv.rpc_trainer_family("Scandinavian Defense")
    assert fam["color"] == "black"                                         # the colour of its schedule rows
    sched = {l["name"]: l["schedule"] for l in fam["lines"]}
    assert sched["Scandinavian Defense"]["black"]["state"] == "learning"
    assert sched["Scandinavian Defense"]["white"]["state"] == "new"
    assert fam["lines"][0]["also"] == [{"eco": "B01", "name": "Scandinavian Defense: Main Line"}]
    assert fam["lines"][0]["uci"] == ["e2e4", "d7d5", "e4d5", "d8d5"]
    assert fam["progress"]["learning"] == 1 and fam["progress"]["lines"] == 1
    assert fam["today"] == "2026-12-01"


def test_a_bad_mode_or_colour_is_refused(srv):
    with pytest.raises(ValueError):
        _run(srv, "Scandinavian Defense", "white", "drill")
    with pytest.raises(ValueError):
        _run(srv, "Scandinavian Defense", "green", "test")


# ── version 2 (TRAINER-2 E1, owner 2026-12-01: "i agree with b"): a hint alone is "hard" ─────────────────────────────

def test_a_hint_is_hard_the_interval_stays_and_the_line_is_not_sent_back():
    s = OS.after_learn(None, D0)                                      # step 0, due day 1
    s = OS.after_test(s, day(1), errors=0, hints=0)                   # step 1: 3 days, due day 4
    s = OS.after_test(s, day(4), errors=0, hints=0)                   # step 2: 7 days, due day 11
    hard = OS.after_test(s, day(11), errors=0, hints=1)
    assert (hard.step, hard.interval_days, hard.due_on, hard.lapses) == (2, 7, day(18), 0)
    assert hard.clean_runs == s.clean_runs                           # not a clean run
    early = OS.after_test(s, day(9), errors=0, hints=2)               # before its date: nothing changes
    assert early == s
    missed = OS.after_test(s, day(11), errors=1, hints=1)             # a wrong move is still a miss
    assert (missed.interval_days, missed.due_on, missed.lapses) == (1, day(12), 1)
    new = OS.after_test(None, D0, errors=0, hints=1)                  # a new line: the first step, no lapse
    assert (new.step, new.due_on, new.lapses, new.clean_runs) == (0, day(1), 0, 0)
    assert OS.result_of("review", 0, 1) == "hard" and OS.result_of("test", 1, 0) == "miss"
    assert OS.result_of("test", 0, 0) == "clean" and OS.result_of("learn", 3, 0) == "learned"
    assert OS.SCHEDULE_VERSION == 2


def test_the_run_log_records_a_hard_run(tmp_path):
    db = Database(tmp_path / "t.db")
    db.record_trainer_run(eco="B01", name="Scandinavian Defense", color="white", mode="learn", today=D0, moves=3,
                          errors=0, hints=0, ended="line_end")
    _after, run = db.record_trainer_run(eco="B01", name="Scandinavian Defense", color="white", mode="test", today=day(1),
                                        moves=3, errors=0, hints=1, ended="line_end")
    assert run["result"] == "hard" and run["interval_after"] == 1 and run["due_after"] == day(2).isoformat()
    assert run["schedule_version"] == 2
    db.close()

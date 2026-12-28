"""REAL-FIX C4 (WEB.md "REAL-FIX", RF6; owner's go 2026-12-13): the website's REAL reader (a REAL as SQLite's own text, parsed by
Python: desktop/web/sql/sqlApi.js, zugzwang/web/sqlite_shim.py) on every REAL kind, the puzzle rating's Glicko-2 replay against a
library with known attempts, and the repair (core/real_repair.py) on a library holding bad values. The decimals test page's own
checks run in the gate's render step (tools/realfix/phone_check.mjs, both browsers).

The bad value is the one his iPhone read: 0x33333333, the low 32 bits of 67.3, as a whole number."""
import hashlib
import json
import random
import sqlite3 as real
import struct
import sys
import types

import pytest

from zugzwang.core import real_guard, real_repair
from zugzwang.core.database import Database
from zugzwang.core.puzzle_core import glicko2_update
from zugzwang.web import sqlite_shim as shim

BAD = float(0x33333333)
BITS = lambda x: struct.pack(">d", x).hex()  # noqa: E731


# ── the reader ────────────────────────────────────────────────────────────────────────────────────────────────────────

class _JsList(list):
    def to_py(self, depth=-1):
        return list(self)


class TextRealSqlApi:
    """sqlApi.js's shape after REAL-FIX over the stdlib's sqlite3 (SQLite 3.55 here, as the site's WASM build): a REAL comes back
    as SQLite's own text for it (what sqlite3_column_text gives), its index listed."""
    version = real.sqlite_version
    reader = "sqlite3_column_text (REAL-FIX)"

    def __init__(self):
        self.dbs, self.next = {}, 1

    def open(self, _name):
        self.dbs[self.next] = real.connect(":memory:", isolation_level=None)
        self.next += 1
        return self.next - 1

    def close(self, i):
        self.dbs.pop(i).close()

    def run(self, i, sql, params):
        d = self.dbs[i]
        cur = d.execute(sql, params or ())
        rows = [list(r) for r in cur.fetchall()]
        cols = [c[0] for c in cur.description] if cur.description else []
        reals = []
        for r in rows:
            idx = [j for j, v in enumerate(r) if isinstance(v, float)]
            for j in idx:
                r[j] = d.execute("SELECT CAST(? AS TEXT)", (r[j],)).fetchone()[0]     # SQLite's text for the REAL
            reals.append(idx or None)
        return _JsList([cols, rows, reals, d.total_changes, cur.lastrowid or 0, 0 if d.in_transaction else 1])

    def script(self, i, sql):
        self.dbs[i].executescript(sql)

    def total(self, i):
        return self.dbs[i].total_changes

    def autocommit(self, i):
        return 0 if self.dbs[i].in_transaction else 1


@pytest.fixture
def con(monkeypatch):
    ffi = types.ModuleType("pyodide.ffi")
    ffi.to_js = lambda x, **_k: x
    ffi.jsnull = None
    monkeypatch.setitem(sys.modules, "pyodide", types.ModuleType("pyodide"))
    monkeypatch.setitem(sys.modules, "pyodide.ffi", ffi)
    monkeypatch.setattr(shim, "_api", TextRealSqlApi())
    c = shim.Connection("t.db")
    yield c
    c.close()


def _kinds():
    """Every REAL kind's ends and a value inside, the run's named values (RF1) and the extremes."""
    vals = [67.3, 84.5, 1617.5573672717453, 0.1, -0.5, 1e-7, 123456.789, 1500.0, 350.0, 0.06, 1 / 3, -1e300, 5e-324,
            1.7976931348623157e308, 2.0 ** 31 + 0.5, float("inf"), float("-inf")]
    for lo, hi in real_guard.RANGES.values():
        vals += [lo, hi, lo + (hi - lo) / 3]
    return vals


def test_every_real_kind_reads_back_bit_for_bit_through_the_shim(con):
    con.execute("CREATE TABLE r (k INTEGER, v REAL, i INTEGER, t TEXT)")
    vals = _kinds()
    con.executemany("INSERT INTO r VALUES (?, ?, ?, ?)", [(k, v, k * 7, "x") for k, v in enumerate(vals)])
    got = con.execute("SELECT k, v, i, t FROM r ORDER BY k").fetchall()
    assert [type(r[1]) for r in got] == [float] * len(vals)
    assert [BITS(r[1]) for r in got] == [BITS(v) for v in vals]
    assert [(r[2], r[3]) for r in got] == [(k * 7, "x") for k in range(len(vals))]      # the other columns as before
    # computed REALs come back as REALs, whole ones included (3.0 stays a float)
    assert con.execute("SELECT 3.0, 67.3 * 1, 1 / 3.0, CAST(2 AS REAL)").fetchone() == (3.0, 67.3, 1 / 3.0, 2.0)
    assert [type(x) for x in con.execute("SELECT 3.0, 3").fetchone()] == [float, int]


def test_sqlite_text_for_a_real_round_trips_on_random_doubles():
    """200,000 doubles of random bits (every finite one is a REAL SQLite can store), SQLite's own text for each (the stdlib's
    SQLite 3.55, as the site's), parsed as the shim parses it: the same bits every time."""
    rng = random.Random(20261213)
    vals = []
    while len(vals) < 200_000:
        x = struct.unpack("<d", rng.getrandbits(64).to_bytes(8, "little"))[0]
        if x == x and abs(x) != float("inf"):
            vals.append(x)
    d = real.connect(":memory:")
    d.execute("CREATE TABLE r (v REAL)")
    d.executemany("INSERT INTO r VALUES (?)", [(v,) for v in vals])
    texts = [r[0] for r in d.execute("SELECT CAST(v AS TEXT) FROM r ORDER BY rowid")]
    d.close()
    bad = [(v, t) for v, t in zip(vals, texts) if BITS(shim._real_from_text(t)) != BITS(v)]
    assert bad == []


def test_a_real_whose_text_is_not_a_number_is_refused_not_guessed():
    with pytest.raises(shim.DataError):
        shim._real_from_text("67.3%")
    assert shim._py_value("67.3", True) == 67.3 and shim._py_value(67.3, True) == 67.3   # text (REAL-FIX) or a number (before)
    assert shim._py_value("Inf", True) == float("inf") and shim._py_value("-Inf", True) == float("-inf")


def test_sqlapi_js_reads_a_real_as_text():
    js = (shim.__file__.rsplit("zugzwang", 1)[0] + "desktop/web/sql/sqlApi.js")
    src = open(js).read()
    assert "capi.sqlite3_column_text(st, i)" in src and "st.get([])" not in src


# ── the puzzle rating's replay ────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "a.db")
    yield d
    d.close()


PUZZLES = [("p1", 900, 80), ("p2", 1100, 75), ("p3", 700, 90), ("p4", 1300, 100)]
# (puzzle, mode, solved, failed): a known history, two rated, a theme, a rush (unrated), a miss, a hint
HISTORY = [("p1", "rated", 1, 0), ("p2", "rated", 0, 1), ("p3", "theme", 1, 0), ("p4", "rush", 1, 0), ("p2", "rated", 1, 1),
           ("p4", "rated", 1, 0)]


def _puzzles(db):
    for pid, r, rd in PUZZLES:
        db._conn.execute("INSERT INTO puzzles (id, fen, moves_uci, rating, rating_deviation, imported_at) VALUES (?,?,?,?,?,?)",
                         (pid, "8/8/8/8/8/8/8/K6k w - - 0 1", "a1a2", r, rd, "2026-12-13"))


def _expected():
    r, rd, v = 800.0, 350.0, 0.06
    rows = []
    for pid, mode, solved, failed in HISTORY:
        if mode in ("rated", "theme"):
            pr, prd = next((x[1], x[2]) for x in PUZZLES if x[0] == pid)
            nr, nrd, nv = glicko2_update(r, rd, v, pr, prd, 1.0 if solved and not failed else 0.0)
            rows.append((r, nr))
            r, rd, v = nr, nrd, nv
        else:
            rows.append((None, r))
    return (r, rd, v), rows


def _attempts(db, rows):
    for (pid, mode, solved, failed), (before, after) in zip(HISTORY, rows):
        db._conn.execute(
            "INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
            " VALUES (?,?,?,?,?,?,?)", (pid, mode, "2026-12-13T10:00:00", solved, failed, before, after))
    db._conn.commit()


def test_the_replay_rebuilds_the_rating_from_the_attempts_as_the_app_rates(db):
    _puzzles(db)
    state, rows = _expected()
    # what a bad read left: 800.0 read as 0 (its low 32 bits) and rated from there, in range; the deviation as 0
    bad_rows = [(0.0 if b is not None else None, 0.0 + i) for i, (b, _a) in enumerate(rows)]
    _attempts(db, bad_rows)
    db.save_puzzle_rating(5.0, 0.0, 0.06)
    out = real_repair.repair_rating(db)
    assert out["replayed"] and out["why"] == "the stored rating or deviation exactly 0 (a whole number's low 32 bits)"
    assert (out["rated"], out["replayedAttempts"], out["anchored"], out["unrated"]) == (5, 5, 0, 1)
    assert db.get_puzzle_rating() == state
    got = db._conn.execute("SELECT rating_before, rating_after FROM puzzle_attempts ORDER BY id").fetchall()
    assert [tuple(g) for g in got] == rows
    assert json.loads(db._conn.execute("SELECT value FROM meta WHERE key='real_fix_rating'").fetchone()[0])["attemptsChanged"] == 6
    assert real_repair.repair_rating(db) == {"replayed": False}                 # once: the marks are gone
    assert real_repair.repair_rating(db, force=True)["nothingToChange"] is True   # asked again: the same, nothing written


def test_a_clean_history_is_left_as_it_is(db):
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    db.save_puzzle_rating(*state)
    assert real_repair.repair_rating(db) == {"replayed": False}
    assert real_repair.repair_rating(db, force=True) == {"replayed": False, "why": "asked", "nothingToChange": True}
    assert db._conn.execute("SELECT count(*) FROM meta WHERE key = 'real_fix_rating'").fetchone()[0] == 0


def test_a_clean_library_whose_log_lacks_an_update_is_not_replayed(db):
    """Checker round 1: a miss is rated at once and its attempt saved later; a tab closed in between keeps the update without its
    row. Such a library carries no mark of a bad read and is left as it is."""
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    lost = glicko2_update(*state, 900, 80, 0.0)        # one more miss, its attempt never saved
    db.save_puzzle_rating(*lost)
    assert real_repair.rating_needs_replay(db) is None
    assert real_repair.repair(db, rating=True)["rating"] == {"replayed": False}
    assert db.get_puzzle_rating() == lost


@pytest.mark.parametrize("mark, why", [
    ("UPDATE puzzle_rating SET rating = 0", "the stored rating or deviation exactly 0 (a whole number's low 32 bits)"),
    ("UPDATE puzzle_rating SET rd = 350.0, volatility = 0.06", "the start's deviation and volatility after rated puzzles"),
    ("UPDATE puzzle_attempts SET rating_before = 0 WHERE id = 2", "an attempt's rating out of range or exactly 0"),
    ("UPDATE puzzle_attempts SET rating_after = 1e9 WHERE id = 3", "an attempt's rating out of range or exactly 0"),
])
def test_each_mark_of_a_bad_read_brings_the_replay(db, mark, why):
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    db.save_puzzle_rating(*state)
    db._conn.execute(mark)
    db._conn.commit()
    assert real_repair.rating_needs_replay(db).startswith(why)
    real_repair.repair_rating(db)
    assert db.get_puzzle_rating() == state
    assert [tuple(g) for g in db._conn.execute("SELECT rating_before, rating_after FROM puzzle_attempts ORDER BY id")] == rows


def test_an_attempt_whose_puzzle_is_not_here_keeps_its_own_rating(db):
    """Its rating_after is the rating from there on; its deviation and volatility are the replay's (none is stored per attempt:
    a gap the report names)."""
    _puzzles(db)
    db._conn.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
                     " VALUES ('gone', 'rated', '2026-12-13', 1, 0, 1180.0, 1200.5)")
    db._conn.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
                     " VALUES ('p1', 'rated', '2026-12-13', 1, 0, NULL, NULL)")
    db._conn.commit()
    out = real_repair.repair_rating(db, force=True)
    assert (out["anchored"], out["replayedAttempts"]) == (1, 1)
    want = glicko2_update(1200.5, 350.0, 0.06, 900, 80, 1.0)
    assert db.get_puzzle_rating() == want


def test_a_read_repair_followed_by_an_update_is_replayed(db):
    """Checker round 2: ACC-FIX's read repair resets the deviation and volatility to the start's and the update that follows moves
    the row on; its own record (meta) brings the replay at the next start, once."""
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    db.save_puzzle_rating(*state)
    db._conn.execute("UPDATE puzzle_rating SET volatility = ?", (float(0x3851EB85),))    # 0.06's low 32 bits, as read
    db._conn.commit()
    r, rd, v = db.get_puzzle_rating()                         # the read repair: the volatility reset to the start's
    assert (r, rd, v) == (state[0], state[1], 0.06)
    db.save_puzzle_rating(*glicko2_update(r, rd, v, 900, 80, 1.0))     # the update moves the row on
    db._conn.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
                     " VALUES ('p1', 'rated', 'x', 1, 0, ?, ?)", (r, db.get_puzzle_rating()[0]))
    db._conn.commit()
    assert real_repair.rating_needs_replay(db) == "a read repair reset the rating since the last replay"
    real_repair.repair_rating(db)
    want = glicko2_update(*state, 900, 80, 1.0)
    assert db.get_puzzle_rating() == want
    assert real_repair.rating_needs_replay(db) is None        # once


def test_a_reset_an_update_moved_on_is_seen_by_its_deviation(db):
    """A reset with no record (before REAL-FIX): the stored deviation lies far above the replay's."""
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    reset = glicko2_update(state[0], 350.0, 0.06, 1100, 75, 0.0)
    db.save_puzzle_rating(*reset)
    db._conn.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
                     " VALUES ('p2', 'rated', 'x', 0, 1, ?, ?)", (state[0], reset[0]))
    db._conn.commit()
    assert real_repair.rating_needs_replay(db) == "the stored deviation above the replay's (a reset an update moved on)"
    real_repair.repair_rating(db)
    assert db.get_puzzle_rating() == glicko2_update(*state, 1100, 75, 0.0)
    assert real_repair.rating_needs_replay(db) is None


def test_a_deviation_read_as_0_then_rated_is_replayed(db):
    """Checker round 4: 350.0 read as its low 32 bits (0, in range, no read repair) and rated in the same call: stored at the
    clamp, 30.0; the attempt row's ratings are right. The deviation under any real history's brings the replay."""
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    bad = glicko2_update(state[0], 0.0, state[2], 900, 80, 1.0)
    assert bad[1] == 30.0
    db.save_puzzle_rating(*bad)
    db._conn.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
                     " VALUES ('p1', 'rated', 'x', 1, 0, ?, ?)", (state[0], bad[0]))
    db._conn.commit()
    assert real_repair.rating_needs_replay(db) == "the stored deviation under any real history's (a value read as 0, then rated)"
    real_repair.repair_rating(db)
    assert db.get_puzzle_rating() == glicko2_update(*state, 900, 80, 1.0)
    assert real_repair.rating_needs_replay(db) is None


def test_a_mark_the_replay_cannot_clear_writes_nothing_the_second_time(db):
    """Checker round 2: every rated attempt's puzzle gone: the replay ends at (its rating, 350, 0.06), the mark itself; the
    second pass finds the same and writes nothing."""
    db._conn.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solved, failed, rating_before, rating_after)"
                     " VALUES ('gone', 'rated', 'x', 1, 0, 1180.0, 1200.5)")
    db.save_puzzle_rating(0.0, 300.0, 0.06)
    assert real_repair.repair_rating(db)["ratingChanged"] is True
    meta = db._conn.execute("SELECT value FROM meta WHERE key = 'real_fix_rating'").fetchone()[0]
    assert real_repair.repair_rating(db)["nothingToChange"] is True
    assert db._conn.execute("SELECT value FROM meta WHERE key = 'real_fix_rating'").fetchone()[0] == meta


def test_an_out_of_range_rating_is_replayed_again(db):
    _puzzles(db)
    state, rows = _expected()
    _attempts(db, rows)
    db.save_puzzle_rating(*state)
    real_repair.repair_rating(db)
    db._conn.execute("UPDATE puzzle_rating SET volatility = ?", (float(0x3851EB85),))   # 0.06's low 32 bits
    db._conn.commit()
    assert real_repair.rating_needs_replay(db) == "the stored rating out of range"
    real_repair.repair_rating(db)
    assert tuple(db._conn.execute("SELECT rating, rd, volatility FROM puzzle_rating").fetchone()) == state


# ── the repair on a library holding bad values ───────────────────────────────────────────────────────────────────────

def _run(db):
    gid = db.save_game(played_at="2026-12-13T01:05:00+00:00", player_color="black", skill_level=0, result="0-1",
                       termination="resignation", move_count=4, pgn='[Result "0-1"]\n\n1. e4 e5 0-1\n',
                       final_fen="8/8/8/8/8/8/8/K6k w - - 0 1", source="coach", external_id="realfix-1")
    rid = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    return gid, rid


def _poison(db):
    gid, rid = _run(db)
    c = db._conn
    c.execute("INSERT INTO maia_runs (run_id, model, moves, seconds, created_at) VALUES (?, 'm', 1, ?, 'x')", (rid, -1.0))
    c.execute("INSERT INTO maia_moves (run_id, ply, p_best, p_played, top_json) VALUES (?, 1, ?, 0.25, '[]')", (rid, BAD))
    c.execute("INSERT INTO puzzle_attempts (puzzle_id, mode, attempted_at, solve_time_s) VALUES ('x', 'rush', 'x', ?)", (BAD,))
    c.execute("INSERT INTO opening_trainer_progress (eco, name, color, best_accuracy) VALUES ('C20', 'n', 'white', ?)", (BAD,))
    c.execute("INSERT INTO opponent_games (game_id, opponent, engine, score, at) VALUES (?, 'coach', 'maia', ?, 'x')", (gid, BAD))
    c.execute("INSERT INTO timeline_runs VALUES (?, 3, 1, 1, 'x', 1, 0, 'x')", (rid,))
    c.execute("INSERT INTO timeline_ideas (run_id, idea_key, side, themes_json, targets_json, value, mate, line, follow_up, fen,"
              " source_json) VALUES (?, 'k', 'white', '[]', '[]', ?, 0, '', '', '', '{}')", (rid, BAD))
    c.commit()
    return gid, rid


def test_the_repair_nulls_or_recomputes_every_bad_real_and_deletes_nothing(db):
    gid, rid = _poison(db)
    counts = {t: db._conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
              for t in ("maia_runs", "maia_moves", "puzzle_attempts", "opening_trainer_progress", "opponent_games",
                        "timeline_runs", "timeline_ideas")}
    out = real_repair.repair(db, rating=False)
    o = out["others"]
    assert o["nulled"] == {"maia_moves.p_best": 1, "maia_runs.seconds": 1, "puzzle_attempts.solve_time_s": 1,
                           "opening_trainer_progress.best_accuracy": 1}
    assert o["recomputed"] == {"opponent_games.score": 1, "timeline_ideas.value (runs marked for the refill)": 1}
    c = db._conn
    assert tuple(c.execute("SELECT p_best, p_played FROM maia_moves").fetchone()) == (None, 0.25)       # the good one kept
    assert c.execute("SELECT score FROM opponent_games").fetchone()[0] == 1.0                    # black won, he played black
    assert c.execute("SELECT timeline_version FROM timeline_runs").fetchone()[0] == -1           # the refill computes it again
    assert {t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in counts} == counts  # nothing deleted
    again = real_repair.repair(db, rating=False)["others"]
    assert again == {"nulled": {}, "recomputed": {}, "leftAppendOnly": {}}     # once: the run is marked, nothing to do again
    assert out["rating"] == {"replayed": False, "why": "not on the website"}


def test_the_rating_replay_runs_on_the_website_only(db, monkeypatch):
    db.save_puzzle_rating(0.0, 0.0, 0.06)                     # a mark
    assert real_repair.on_web() is False
    assert real_repair.repair(db)["rating"]["replayed"] is False
    monkeypatch.setattr(sys, "platform", "emscripten")
    assert real_repair.repair(db)["rating"]["replayed"] is True


def test_append_only_reals_are_counted_and_a_bad_trainer_accuracy_reads_as_nothing(db):
    c = db._conn
    c.execute("INSERT INTO opening_trainer_runs (eco, name, color, mode, at, on_day, moves, errors, hints, accuracy, result,"
              " ended, due_after, interval_after, schedule_version) VALUES ('C20', 'n', 'white', 'test', 'x', '2026-12-13', 4,"
              " 0, 0, ?, 'clean', 1, '2026-12-14', 1, 1)", (BAD,))
    c.commit()
    out = real_repair.repair(db, rating=False)["others"]
    assert out["leftAppendOnly"] == {"opening_trainer_runs.accuracy": 1}
    assert c.execute("SELECT accuracy FROM opening_trainer_runs").fetchone()[0] == BAD       # never written (append-only)
    assert db.trainer_runs()[0]["accuracy"] is None                                          # never handed on


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_a_clean_library_is_left_byte_for_byte(tmp_path):
    p = tmp_path / "clean.db"
    d = Database(p)
    _run(d)
    real_repair.repair(d, rating=True)                       # the first pass records the replay (meta)
    d._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    before = _sha(p)
    out = real_repair.repair(d, rating=True)
    d._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert _sha(p) == before
    assert out["rating"] == {"replayed": False} and out["others"] == {"nulled": {}, "recomputed": {}, "leftAppendOnly": {}}
    d.close()

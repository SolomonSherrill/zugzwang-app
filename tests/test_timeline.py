"""TIMELINE-1 B: the tactical event record on constructed positions (FEN + move; no owner data).

Each event kind, the set-up's actors and completing move, the engine-line-only rule, certainty, the migration, the
version recompute and the background refill (zugzwang/core/timeline.py, timeline_refill.py; TIMELINE.md)."""
import json
import threading
import time
import types
from tests.sidecar_patch import patch_sidecar

import chess
import pytest

import sidecar.main as sidecar
from zugzwang.core import coach as CO
from zugzwang.core import timeline as TL
from zugzwang.core.database import SCHEMA_VERSION, Database, MoveAnalysis
from zugzwang.core.themes import THEMES_VERSION


def plies_from(fen, steps):
    """steps: [(played, pv, cp_before (mover's view), second_cp, cp_after (mover's view) or None)]."""
    b = chess.Board(fen)
    out = []
    for i, (mv, pv, cp, second, after) in enumerate(steps):
        nxt = steps[i + 1][2] if i + 1 < len(steps) else 0
        a = -nxt if after is None else after
        out.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=pv[0], pv_uci=" ".join(pv),
            score_before_cp=cp, score_before_mate=None, score_after_cp=a, score_after_mate=None,
            second_best_uci=None, second_best_cp=second, second_best_mate=None, classification="best",
            is_book=False, lines=[{"cp": cp, "mate": None, "uci": pv, "san": []},
                                  {"cp": second, "mate": None, "uci": [], "san": []}]))
        b.push_uci(mv)
    return out


def kinds(tl):
    return [(e.ply, e.kind) for e in tl.events]


# The fork: 1. Nb5 (the knight arrives) Ke8?? (the king steps onto the fork's square) 2. Nc7+ Kd7 3. Nxa8.
FORK_FEN = "r2k4/8/8/8/8/2N5/8/4K3 w - - 0 1"
FORK = [("c3b5", ["c3b5", "d8d7"], 100, 0, None),
        ("d8e8", ["d8d7", "b5c7"], -100, -150, None),
        ("b5c7", ["b5c7", "e8d7", "c7a8"], 400, 0, None),
        ("e8d7", ["e8d7", "c7a8"], -400, -500, None),
        ("c7a8", ["c7a8", "d7c6"], 500, 300, None)]


def test_available_exploited_and_the_set_up_with_both_actors(monkeypatch):
    # the mechanism with both actors (EXPLAIN-2 B leaves "allowed by" out of the record by default: owner decision 3)
    monkeypatch.setattr(TL, "ENABLED_ACTORS", frozenset({TL.ACTOR_SET_UP_BY, TL.ACTOR_ALLOWED_BY}))
    tl = TL.compute_run(plies_from(FORK_FEN, FORK), [], run=7, depth=14)
    assert len(tl.ideas) == 1
    idea = tl.ideas[0]
    assert idea.side == "white" and idea.line == ["b5c7", "e8d7", "c7a8"] and idea.value == 5.0
    assert idea.executing == {"square": "b5", "piece": "N"}
    assert {t["square"] for t in idea.targets} == {"a8", "e8"}
    assert "knightFork" in idea.themes
    assert kinds(tl) == [(0, "SET_UP"), (1, "SET_UP"), (2, "AVAILABLE"), (2, "EXPLOITED")]
    s0, s1, av, ex = tl.events
    assert (s0.actor, s0.completes, s0.side) == ("set_up_by", False, "white")
    assert [p["type"] for p in s0.preconditions] == ["P1"]
    assert (s1.actor, s1.completes, s1.side) == ("allowed_by", True, "black")
    assert {p["type"] for p in s1.preconditions} == {"P3", "P4"}
    assert any("e8" in p["fact"] for p in s1.preconditions)
    # the AVAILABLE rests on both proofs: the chance at ply 2 and the threat let in at ply 1
    rules = [e.data["rule"] for e in av.evidence if e.type == "INFERENCE"]
    assert set(rules) == {"chance", "allowed_threat"}
    gate = next(e.data["reasons"] for e in av.evidence if e.type == "INFERENCE" and e.data["rule"] == "chance")
    assert gate["proof"]["proven"] and gate["proof"]["forcing_to_hold"] and gate["not_decided"]["passed"]
    assert [e.type for e in s1.evidence][:4] == ["BOARD", "BOARD", "GAME", "ENGINE"]
    assert s1.evidence[0].data["squares"] and s1.certainty == "board+game+engine"
    assert ex.certainty == "engine+game" and all(e.certainty != "forced" for e in tl.events)
    assert set(TL.CERTAINTY_LEVELS).isdisjoint({"forced", "by force"})


def test_missed_and_lapsed():
    missed = FORK[:2] + [("e1e2", ["b5c7", "e8d7", "c7a8"], 400, 0, 0)]
    tl = TL.compute_run(plies_from(FORK_FEN, missed), [{"cp": 0, "mate": None, "uci": ["e8d7"], "san": []}])
    assert (2, "MISSED") in kinds(tl) and (2, "EXPLOITED") not in kinds(tl)
    ev = next(e for e in tl.events if e.kind == "MISSED")
    assert next(e.data for e in ev.evidence if e.type == "INFERENCE")["reasons"]["fires"] is True
    lapsed = FORK[:2] + [("e1d2", ["b5c7", "e8d7", "c7a8"], 400, 0, 350)]
    tl = TL.compute_run(plies_from(FORK_FEN, lapsed), [{"cp": 0, "mate": None, "uci": ["e8d7"], "san": []}])
    assert (2, "LAPSED") in kinds(tl) and (2, "MISSED") not in kinds(tl)


def test_the_opponent_side_is_read_the_same_way(monkeypatch):
    # the mechanism with both actors (EXPLAIN-2 B leaves "allowed by" out of the record by default: owner decision 3)
    monkeypatch.setattr(TL, "ENABLED_ACTORS", frozenset({TL.ACTOR_SET_UP_BY, TL.ACTOR_ALLOWED_BY}))
    start = chess.Board(FORK_FEN).mirror().fen()          # the same fork for Black, Black to move
    assert start.split()[1] == "b"
    steps = [("c6b4", ["c6b4", "d1d2"], 100, 0, None),
             ("d1e1", ["d1d2", "b4c2"], -100, -150, None),
             ("b4c2", ["b4c2", "e1d2", "c2a1"], 400, 0, None),
             ("e1d2", ["e1d2", "c2a1"], -400, -500, None)]
    tl = TL.compute_run(plies_from(start, steps), [])
    assert tl.ideas and tl.ideas[0].side == "black"
    assert kinds(tl) == [(0, "SET_UP"), (1, "SET_UP"), (2, "AVAILABLE"), (2, "EXPLOITED")]
    s = [e for e in tl.events if e.kind == "SET_UP"]
    assert [(e.ply, e.actor, e.side) for e in s] == [(0, "set_up_by", "black"), (1, "allowed_by", "white")]


# A threat by a null-move search: the rook on d8 takes the loose bishop on d3 if White passes.
THREAT_FEN = "3r3k/8/8/8/8/3B4/8/4K3 w - - 0 1"
NULL = {"depth": 14, "plies": {"0": {"pv": ["d8d3"], "cp": 300, "mate": None}}}


def test_parried_from_a_stored_null_result_and_from_a_stored_moment():
    steps = [("e1e2", ["e1e2", "h8g8"], 0, -50, 0), ("h8g8", ["h8g8"], 0, -50, None)]
    plies = plies_from(THREAT_FEN, steps)
    tl = TL.compute_run(plies, [], null_results=NULL)
    assert kinds(tl) == [(0, "PARRIED")]
    assert tl.ideas[0].side == "black" and tl.ideas[0].source["source"] == "null"
    assert tl.events[0].side == "white" and tl.events[0].certainty == "engine+game"
    nf = CO.null_fen(plies[0].fen_before)
    mo = CO.Moment(ply=0, kind="threat", outcome="caught", via="parried", themes=["hangingPiece"], fen=nf,
                   line=["d8d3"], played="e1e2", key_move="d8d3", move_type="capture", mate=False, gain=3.0)
    assert kinds(TL.compute_run(plies, [], moments=[mo])) == [(0, "PARRIED")]
    # moving the attacked piece away is not a parry (ruling D9a, as the coach)
    away = plies_from(THREAT_FEN, [("d3e2", ["e1e2", "h8g8"], 0, -50, 0), ("h8g8", ["h8g8"], 0, -50, None)])
    assert "PARRIED" not in [k for _, k in kinds(TL.compute_run(away, [], null_results=NULL))]


def test_unaddressed_needs_a_stored_null_result():
    steps = [("e1f1", ["e1e2", "h8g8"], 0, -50, -300), ("d8d3", ["d8d3", "f1e2"], 300, 0, None)]
    plies = plies_from(THREAT_FEN, steps)
    tl = TL.compute_run(plies, [], null_results=NULL)
    assert (0, "UNADDRESSED") in kinds(tl)
    un = next(e for e in tl.events if e.kind == "UNADDRESSED")
    assert un.side == "white" and tl.ideas[0].side == "black"
    assert (1, "AVAILABLE") in kinds(tl) and (1, "EXPLOITED") in kinds(tl)
    # one idea: the threat and the capture it allowed are the same
    assert len({e.idea for e in tl.events}) == 1
    # owner decision 1: never inferred without a stored null result
    assert "UNADDRESSED" not in [k for _, k in kinds(TL.compute_run(plies, []))]


def test_no_set_up_from_the_engine_line_alone():
    fen = "r3k3/7p/8/1N6/8/8/8/4K3 w - - 0 1"
    steps = [("e1d1", ["e1d1", "h7h6", "b5c7"], 100, 50, None),
             ("h7h6", ["h7h6"], -100, -150, None),
             ("b5c7", ["b5c7", "e8d7", "c7a8"], 400, 0, None),
             ("e8d7", ["e8d7", "c7a8"], -400, -500, None)]
    tl = TL.compute_run(plies_from(fen, steps), [])
    assert "SET_UP" not in [k for _, k in kinds(tl)]
    first = next(e for e in tl.events if e.idea == tl.ideas[0].key)
    notes = [e.data for e in first.evidence if e.type == "ENGINE" and e.data.get("note")]
    assert notes and notes[0]["note"] == "the engine's line already contained it" and notes[0]["ply"] == 0


def test_taking_back_a_piece_is_not_an_idea():
    """An idea that only takes back what the other side's capture just took completes an exchange: left out (the
    record's own bar on top of the coach's proof). The coach would count 2. Qxf3 as a chance."""
    fen = "7k/8/8/8/6b1/5N2/8/3QK3 b - - 0 1"
    steps = [("g4f3", ["g4f3", "d1f3"], -100, -150, None),
             ("d1f3", ["d1f3", "h8g8"], 300, 0, None),
             ("h8g8", ["h8g8"], -300, -350, None)]
    plies = plies_from(fen, steps)
    assert CO.chance_at(plies, [], 1) is not None            # the coach's proof passes
    tl = TL.compute_run(plies, [])
    assert not [e for e in tl.events if e.ply == 1]
    ok, why = TL.idea_ok(TL.Game(plies, [], 0, 0), 1, plies[1].fen_before, ["d1f3"])
    assert not ok and why["forcing_value"] == 3.0 and why["net_from_before_previous_capture"] == 0.0


def test_the_value_is_what_the_forcing_part_wins():
    """The coach's gain counts the whole stored line; the record's value stops where the forcing moves stop."""
    fen = "r3k3/8/8/1N5p/8/8/8/4K3 w - - 0 1"
    line = ["b5c7", "e8d7", "c7a8", "h5h4", "e1f2", "h4h3", "f2g3", "h3h2", "g3h2"]
    assert TL.forcing_value(fen, line[:3]) == (5.0, False)
    assert TL.forcing_value(fen, line) == (6.0, False)              # the quiet king walk then wins the pawn too


def test_kinds_and_preconditions_can_be_left_out(monkeypatch):
    # the mechanism with both actors (EXPLAIN-2 B leaves "allowed by" out of the record by default: owner decision 3)
    monkeypatch.setattr(TL, "ENABLED_ACTORS", frozenset({TL.ACTOR_SET_UP_BY, TL.ACTOR_ALLOWED_BY}))
    plies = plies_from(FORK_FEN, FORK)
    tl = TL.compute_run(plies, [], enabled_kinds=frozenset(TL.KINDS) - {"SET_UP"})
    assert "SET_UP" not in [k for _, k in kinds(tl)]
    tl = TL.compute_run(plies, [], enabled_preconditions=frozenset({"P1"}))
    assert [(e.ply, e.actor) for e in tl.events if e.kind == "SET_UP"] == [(0, "set_up_by")]
    # EXPLAIN-2 B: "completes" only for the move just before the idea became available (ply 1, Ke8, here not credited)
    assert tl.events[0].completes is False
    tl = TL.compute_run(plies, [], window=1)
    assert [(e.ply, e.actor) for e in tl.events if e.kind == "SET_UP"] == [(1, "allowed_by")]


# ── storage, version, refill ──

FORK_PGN = f'[Event "t"]\n[SetUp "1"]\n[FEN "{FORK_FEN}"]\n[Result "*"]\n\n1. Nb5 Ke8 2. Nc7+ Kd7 3. Nxa8 *\n'


def _store(db):
    gid = db.save_game(played_at="2026-11-20T00:00:00", player_color="white", skill_level=0, result="*",
                       termination="unterminated", move_count=5, pgn=FORK_PGN, final_fen=FORK_FEN, source="imported")
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    db.complete_analysis_run(run, {}, white_accuracy=None, black_accuracy=None, plies=plies_from(FORK_FEN, FORK))
    return gid, run


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "t.db")


def test_the_migration_is_additive_and_re_runs(db, tmp_path):
    cols = {r[1] for r in db._conn.execute("PRAGMA table_info(coach_moments)")}
    assert "null_json" in cols
    for t in ("timeline_runs", "timeline_ideas", "timeline_events"):
        assert db._conn.execute("SELECT count(*) FROM sqlite_master WHERE name = ?", (t,)).fetchone()[0] == 1
    db.close()
    again = Database(tmp_path / "t.db")
    assert again._conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == str(SCHEMA_VERSION)


def test_save_read_back_and_recompute_on_version(db):
    gid, run = _store(db)
    assert db.runs_without_timeline(TL.TIMELINE_VERSION, CO.COACH_VERSION, THEMES_VERSION) == []   # no moments yet
    db.save_coach_moments([(run, CO.COACH_VERSION, THEMES_VERSION, "[]", TL.null_payload(14, {}))])
    assert db._conn.execute("SELECT null_json FROM coach_moments").fetchone()[0] == '{"depth": 14, "plies": {}}'
    assert db.runs_without_timeline(TL.TIMELINE_VERSION, CO.COACH_VERSION, THEMES_VERSION) == [run]
    row = TL.row_for_run(db, run)
    assert db.save_timeline([row]) == 1
    assert db.runs_without_timeline(TL.TIMELINE_VERSION, CO.COACH_VERSION, THEMES_VERSION) == []
    back = TL.timeline_from_json(run, *db.timeline_for_run(run))
    fresh = TL.compute_run(plies_from(FORK_FEN, FORK), [], run=run, depth=14)
    assert [e.to_dict() for e in back.events] == [e.to_dict() for e in fresh.events]
    assert [i.to_dict() for i in back.ideas] == [i.to_dict() for i in fresh.ideas]
    # a new detector version, or the coach's row recomputed, makes the run stale again
    assert db.runs_without_timeline(TL.TIMELINE_VERSION + 1, CO.COACH_VERSION, THEMES_VERSION) == [run]
    db._conn.execute("UPDATE coach_moments SET computed_at = '2099-01-01T00:00:00'")
    assert db.runs_without_timeline(TL.TIMELINE_VERSION, CO.COACH_VERSION, THEMES_VERSION) == [run]
    # saving again replaces the run's rows
    assert db.save_timeline([TL.row_for_run(db, run)]) == 1
    n = db._conn.execute("SELECT count(*) FROM timeline_events WHERE run_id = ?", (run,)).fetchone()[0]
    assert n == len(fresh.events)


def test_the_coach_keeps_its_null_search_results(db, monkeypatch):
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: None)
    gid, run = _store(db)
    runner = object.__new__(sidecar.AnalysisRunner)
    runner._engine = types.SimpleNamespace(analyse=lambda _board, _limit, **_kw: {"pv": []})
    row = runner._coach_row(db, run)
    assert len(row) == 6                              # FIX-B11 B: and the inputs' fingerprint
    kept = json.loads(row[4])
    assert kept["depth"] == 14 and set(kept["plies"]) == {"0", "2", "4"}
    assert all(v == {"pv": [], "cp": None, "mate": None} for v in kept["plies"].values())   # searched: "none"
    assert db.save_coach_moments([row]) == 1
    assert db._conn.execute("SELECT null_json FROM coach_moments WHERE run_id = ?", (run,)).fetchone()[0] == row[4]


def test_the_refill_does_not_block_and_writes_on_the_app_thread(db, tmp_path, monkeypatch):
    gid, run = _store(db)
    db.save_coach_moments([(run, CO.COACH_VERSION, THEMES_VERSION, "[]")])
    gate = threading.Event()
    real = TL.row_for_run

    def slow(conn, run_id):
        gate.wait(5)
        return real(conn, run_id)

    monkeypatch.setattr(TL, "row_for_run", slow)
    posted = []
    srv = object.__new__(sidecar.Server)
    srv._db, srv._db_path = db, tmp_path / "t.db"
    srv.post_call = posted.append
    t0 = time.monotonic()
    srv._start_timeline_refill()
    srv._start_timeline_refill()                      # asked again while it runs: once more after
    assert time.monotonic() - t0 < 0.5, "the app thread does not wait for the record"
    assert srv._timeline_busy and srv._timeline_again
    assert db._conn.execute("SELECT count(*) FROM timeline_runs").fetchone()[0] == 0
    gate.set()
    deadline = time.monotonic() + 10
    while srv._timeline_busy and time.monotonic() < deadline:
        while posted:
            posted.pop(0)()                           # the app thread runs what the worker posted
        time.sleep(0.01)
    assert db._conn.execute("SELECT count(*) FROM timeline_runs").fetchone()[0] == 1
    assert db.runs_without_timeline(TL.TIMELINE_VERSION, CO.COACH_VERSION, THEMES_VERSION) == []
    assert not srv._timeline_again
    srv._timeline.shutdown()


def test_the_record_follows_the_coach_refill(db, tmp_path, monkeypatch):
    patch_sidecar(monkeypatch, sidecar, "_send", lambda obj: None)
    srv = object.__new__(sidecar.Server)
    srv._db, srv._db_path = db, tmp_path / "t.db"
    srv._coach = None
    srv._coach_refill_running = False
    asked = []
    monkeypatch.setattr(sidecar.Server, "_start_timeline_refill", lambda self: asked.append(1))
    srv._coach_again = False
    srv.post_call = lambda fn: fn()                   # FIX-B11 B: the scan hands its list back to the app thread
    srv._start_coach_refill()                         # nothing for the coach to do: the record is asked for
    srv._coach_scan_thread.join(10)
    assert asked == [1]
    assert not srv._coach_refill_running


def test_the_actors_kept(monkeypatch):
    """EXPLAIN-3 C, owner decision 3 on the fresh sample: "allowed by" (28/30) kept; "set up by" under the real-tactics rule
    (22/30, 24/30) left out. The credit itself is still computed: with both actors on, the fork's set-up is credited."""
    assert TL.ENABLED_ACTORS == frozenset({TL.ACTOR_ALLOWED_BY})
    tl = TL.compute_run(plies_from(FORK_FEN, FORK), [], run=7, depth=14)
    assert [e.actor for e in tl.events if e.kind == "SET_UP" and e.actor == "set_up_by"] == []
    monkeypatch.setattr(TL, "ENABLED_ACTORS", frozenset({TL.ACTOR_SET_UP_BY, TL.ACTOR_ALLOWED_BY}))
    tl = TL.compute_run(plies_from(FORK_FEN, FORK), [], run=7, depth=14)
    assert (0, "set_up_by") in [(e.ply, e.actor) for e in tl.events if e.kind == "SET_UP"]


# ── EXPLAIN-3 C: only real tactics, named from the board (timeline.tactic_of) ──

def test_tactic_of_names_the_shape():
    # a knight fork of the king and the rook (Nc7+), the line taking the rook
    assert TL.tactic_of("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", ["b5c7", "e8d7", "c7a8"], False)["kind"] == "fork"
    # a skewer: Bd4+ through the king on f6 to the rook on h8, which the bishop then takes
    sk = TL.tactic_of("7r/8/5k2/8/8/4B3/8/4K3 w - - 0 1", ["e3d4", "f6e6", "d4h8"], False)
    assert sk["kind"] == "skewer" and sk["targets"] == ["f6", "h8"]
    # a mate is named by the line (it mates)
    assert TL.tactic_of("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", ["a1a8"], True)["kind"] == "mate"


def test_a_piece_left_hanging_is_no_tactic():
    """Owner, 2026-12-01: "a piece simply left hanging is the opponent's blunder, not a set-up": a key move that wins a piece by
    its own capture, a target the attacker could already take, or a forking piece taken back evenly, is no tactic."""
    # Nxd5 takes an undefended knight: a plain capture, whatever the knight then attacks
    assert TL.tactic_of("4k3/8/8/3n4/8/2N5/8/4K3 w - - 0 1", ["c3d5"], False) is None
    # the fork's rook on a8 could already be taken by the bishop on g2: no fork
    assert TL.tactic_of("r3k3/8/8/1N6/8/8/6B1/4K3 w - - 0 1", ["b5c7", "e8d7", "c7a8"], False) is None
    # the forking knight on c7 is taken back by the queen on d8: no fork
    assert TL.tactic_of("r2qk3/8/8/1N6/8/8/8/4K3 w - - 0 1", ["b5c7", "e8d7", "c7a8"], False) is None

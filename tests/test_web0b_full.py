"""WEB-0b (WEB.md X3, X5): the website's full engine and its layouts.

- A run of the full engine ("Stockfish web") is never standard, has its own slot per depth, and never replaces a standard or a
  lite run (as WEB-0 B6's lite runs).
- The shared layout (zugzwang/web/shared.py): its plan lists exactly the searches `analyze_game_plies` asks, in order; its
  ranges are contiguous and cover every search once; one range on one engine gives the very rows one engine gives; with the
  ranges on several engines the core's generator still runs unchanged, every main-loop search answered from the table.
- The web entry takes the switch (kind, layout): the engine name stored, Threads for the multi-threaded layout, and the stepped
  shared review through the bridge's start and poll.
The engine here is a fake UCI engine (deterministic, no Stockfish): these tests check the plumbing, not the engine."""
from __future__ import annotations

import json

import chess
import pytest

from zugzwang.core.database import Database, MoveAnalysis, run_slot, standard_run_sql
from zugzwang.core.db.model import WEB_FULL_ENGINE_NAME, is_web_full_engine
from zugzwang.web import shared
from zugzwang.web.engine import FULL_ENGINE_NAME, LiteEngine, engine_name, position_command

PGN = ('[Event "t"]\n[White "a"]\n[Black "b"]\n[Result "1-0"]\n\n'
       '1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 1-0\n')


class FakeUci:
    """A UCI engine for the adapter's `run`: answers every search with three lines whose scores are a function of the position
    command (so a search's answer never depends on which engine or range ran it), and records every command."""

    def __init__(self) -> None:
        self.commands: list[str] = []
        self.position = "position startpos"
        self.mpv = 1

    def run(self, cmd: str) -> list[str]:
        self.commands.append(cmd)
        if cmd == "uci":
            return ["id name Fake", "option name Threads type spin default 1 min 1 max 8",
                    "option name Hash type spin default 16 min 1 max 1024",
                    "option name MultiPV type spin default 1 min 1 max 256", "uciok"]
        if cmd == "isready":
            return ["readyok"]
        if cmd.startswith("setoption name MultiPV value "):
            self.mpv = int(cmd.rsplit(" ", 1)[1])
        if cmd.startswith("position "):
            self.position = cmd
        if cmd.startswith("go "):
            b = _board(self.position)
            moves = sorted(m.uci() for m in b.legal_moves)
            seed = sum(map(ord, self.position)) % 97
            out = []
            for k in range(min(self.mpv, len(moves))):
                out.append(f"info depth 10 seldepth 12 multipv {k + 1} score cp {seed - 40 - 7 * k} nodes 100 nps 1000 time 1 "
                           f"pv {moves[(seed + k) % len(moves)]}")
            out.append(f"bestmove {moves[seed % len(moves)]}")
            return out
        return []


def _board(position: str) -> chess.Board:
    parts = position.split()
    b = chess.Board()
    if "moves" in parts:
        for u in parts[parts.index("moves") + 1:]:
            b.push_uci(u)
    return b


def _rows(gen) -> list[dict]:
    rows = {}
    for ev in gen:
        if ev[0] == "ply":
            rows[ev[3].ply] = ev[3]
        elif ev[0] in ("error", "engine_died"):
            raise AssertionError(ev)
    return [rows[k].classification for k in sorted(rows)]


def test_a_full_engine_run_is_never_standard(tmp_path):
    assert FULL_ENGINE_NAME == WEB_FULL_ENGINE_NAME == engine_name("full") == engine_name("full-mt")
    assert engine_name("lite") == "Stockfish lite"
    for depth in (14, 18):
        assert run_slot(FULL_ENGINE_NAME, depth) == f"web-depth-{depth}"
    assert is_web_full_engine("stockfish WEB") and not is_web_full_engine("Stockfish") and not is_web_full_engine(None)
    db = Database(tmp_path / "w.db")
    try:
        fens = ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]
        gid = db.save_game(played_at="2026-11-20T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                           termination="resignation", move_count=1, pgn='[Event "t"]\n\n1. e4 1-0\n', final_fen=fens[0],
                           source="chesscom", external_id="1")
        ma = MoveAnalysis(ply=0, fen_before=fens[0], played_uci="e2e4", best_uci="e2e4", pv_uci="e2e4", score_before_cp=20,
                          score_before_mate=None, score_after_cp=-20, score_after_mate=None, second_best_uci=None,
                          second_best_cp=None, second_best_mate=None, classification="best", is_book=False)
        rid = db.save_analysis_run(game_id=gid, engine_name=FULL_ENGINE_NAME, depth=14)
        db.complete_analysis_run(rid, {}, white_accuracy=80.0, black_accuracy=70.0, plies=[ma])
        assert db.load_standard_run(gid) is None
        assert [g.id for g in db.games_pending_analysis("chesscom")] == [gid]
        n = db._conn.execute(f"SELECT COUNT(*) FROM analysis_runs r WHERE {standard_run_sql()}").fetchone()[0]
        assert n == 0
    finally:
        db.close()


def test_the_plan_is_the_searches_the_core_asks_in_order():
    eng = LiteEngine(FakeUci().run)
    asked = []
    real = eng.analyse

    def spy(board, limit, **kw):
        asked.append((position_command(board), limit.depth, kw.get("multipv") or 1))
        return real(board, limit, **kw)
    eng.analyse = spy
    from zugzwang.core.analysis import analyze_game_plies
    _rows(analyze_game_plies(eng, PGN, 14))
    # the plan holds every ply's own searches; the depth-22 ones a rule asks for in between (BR-F, BR-H; D and M since BRIL-6) stay on engine 1
    from zugzwang.config import BRILLIANT_VERIFY_DEPTH
    asked = [a for a in asked if a[1] != BRILLIANT_VERIFY_DEPTH]
    jobs = shared.plan(PGN, 14)
    assert [j.key() for j in jobs] == asked[:len(jobs)]
    assert len(jobs) == 2 * 14 + 1


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_the_ranges_are_contiguous_and_cover_every_search_once(n):
    jobs = shared.plan(PGN, 14)
    chunks = shared.split(jobs, n)
    assert len(chunks) == n
    assert [j for c in chunks for j in c] == jobs
    for c in chunks:                                   # a ply's two searches stay on one engine
        assert len({j.ply for j in c}) == len(c) // 2 + (len(c) % 2)


def test_one_range_on_one_engine_gives_what_one_engine_gives():
    from zugzwang.core.analysis import analyze_game_plies
    one = _rows(analyze_game_plies(LiteEngine(FakeUci().run), PGN, 14))
    fake = FakeUci()
    live = LiteEngine(fake.run)

    def run_chunks(lists):
        return [[fake.run(c) for c in cmds] for cmds in lists]
    assert _rows(shared.review_shared(live, PGN, 14, run_chunks, 1)) == one


@pytest.mark.parametrize("n", [2, 4])
def test_shared_ranges_answer_every_main_search_from_the_table(n):
    from zugzwang.core.analysis import analyze_game_plies
    one = _rows(analyze_game_plies(LiteEngine(FakeUci().run), PGN, 14))
    fakes = [FakeUci() for _ in range(n)]
    live = LiteEngine(fakes[0].run)
    before = len(fakes[0].commands)

    def run_chunks(lists):
        return [[fakes[k].run(c) for c in cmds] for k, cmds in enumerate(lists)]
    # the fake's answers depend on the position only, so the shared review's labels are one engine's
    assert _rows(shared.review_shared(live, PGN, 14, run_chunks, n)) == one
    for f in fakes:
        assert f.commands.count("ucinewgame") >= 1 and any(c.startswith("go ") for c in f.commands)
    # but for the depth-22 searches a rule asks for (D, BRIL-6): those go to engine 1, live, as shared.py says
    live_gos = [c for c in fakes[0].commands[before:] if c.startswith("go ") and c != "go depth 22"]
    assert len(live_gos) == len(shared.split(shared.plan(PGN, 14), n)[0])   # engine 1: its range only, nothing live


def test_the_stepped_shared_review_waits_then_runs_the_core():
    from zugzwang.core.analysis import analyze_game_plies
    one = _rows(analyze_game_plies(LiteEngine(FakeUci().run), PGN, 14))
    fakes = [FakeUci() for _ in range(2)]
    state = {"lists": None, "polls": 0}

    def start(lists):
        state["lists"] = lists

    def poll(ms):
        state["polls"] += 1
        if state["polls"] < 3:
            return ""                                   # the bridge: not yet
        return json.dumps([[fakes[k].run(c) for c in cmds] for k, cmds in enumerate(state["lists"])])
    rev = shared.SharedReview(LiteEngine(fakes[0].run), PGN, 14, 2, start=start, poll=poll)
    evs = list(rev)
    assert [e[0] for e in evs[:3]] == ["searching", "searching", "searching"]
    assert _rows(e for e in evs if e[0] != "searching") == one
    # live: only the depth-22 searches a rule asks for (D, BRIL-6)
    deep = sum(c == "go depth 22" for c in fakes[0].commands)
    assert rev.engine is not None and rev.engine.live_searches == deep and rev.engine.hits == len(shared.plan(PGN, 14))


def test_the_web_entry_takes_the_switch(tmp_path, monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "sidecar"))
    import web_entry
    from features import common
    monkeypatch.setattr(common, "_send", common._send)          # build() points it at its outbox: restored after the test
    monkeypatch.setattr("threading.Thread.start", web_entry._park)
    monkeypatch.setenv("ZUGZWANG_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZUGZWANG_DB", str(tmp_path / "zugzwang.db"))
    fake = FakeUci()
    srv = web_entry.build(fake.run, None, "full", "threads:4")
    srv._boot()
    ready = [json.loads(x) for x in srv.take_output() if '"ready"' in x]
    assert ready and ready[-1]["data"]["stockfish"] == FULL_ENGINE_NAME and ready[-1]["data"]["layout"] == "threads:4"
    eng = srv.lite()
    assert eng.config["Threads"] == 4 and eng.config["Hash"] == 16


def test_an_illegal_start_is_refused_by_the_core_before_any_engine_searches():
    pgn = '[Event "t"]\n[SetUp "1"]\n[FEN "8/8/8/8/8/8/8/K7 w - - 0 1"]\n\n1. Kb2 *\n'
    assert shared.plan(pgn, 14) == []
    fakes = [FakeUci() for _ in range(2)]
    calls = []

    def run_chunks(lists):
        calls.append(lists)
        return []
    evs = list(shared.review_shared(LiteEngine(fakes[0].run), pgn, 14, run_chunks, 2))
    assert calls == [] and evs and evs[0][0] == "error" and "starting position" in evs[0][1]
    assert not any(c.startswith("go ") for f in fakes for c in f.commands)


def test_a_shared_review_that_fails_leaves_engine_1_sending_its_options_again():
    """The checker's round 4: a failed range (an engine's error, a short answer) forgets engine 1's options too."""
    live = LiteEngine(FakeUci().run)
    live.config["MultiPV"] = 1
    live.first_game = False
    rev = shared.SharedReview(live, PGN, 14, 2, start=lambda lists: None, poll=lambda ms: '{"error": "engine worker 1: trap"}')
    assert next(rev)[0] == "searching"
    with pytest.raises(Exception):
        next(rev)
    assert "MultiPV" not in live.config and live.first_game

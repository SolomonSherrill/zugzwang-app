"""WEB-1 B (WEB.md Y2, Y5): the website's engine in its own engine worker, and its runs counted as the app's.

- **Pending searches (Y2, B1).** With the engine worker's bridge, a review job's searches are started there and the core's
  generator yields `("searching",)` until each is in (`analysis.SearchPending`). The review then sends exactly the commands, in
  exactly the order, that the synchronous engine sends, and gives the same rows; deep checks asked from inside the labelling
  (BR-F's `verify`, BR-H's `declined`) are retried with the same answer. The desktop's engine never raises it.
- **The late engine (Y3).** The site boots with no engine: a review asked for waits (not busy), then starts when the engine is
  attached.
- **The app's own runs (Y5, D2).** The full single-threaded build with the measured sha256, one engine, the app's hash and the
  book open is stored as "Stockfish" (standard at depth 14); anything else keeps the web's names, never standard.
The engine is a fake UCI engine (deterministic, no Stockfish): these tests check the plumbing, not the engine."""
from __future__ import annotations

import json
from pathlib import Path

import chess
import pytest

from zugzwang.core import analysis
from zugzwang.core.analysis import SearchPending, analyze_game_plies
from zugzwang.web.engine import FULL_SHA256, LiteEngine

from tests.test_web0b_full import PGN
from tests.test_web0b_full import FakeUci as _FakeUci


class FakeUci(_FakeUci):
    """WEB-0b's fake engine, reading `position fen … moves …` too (the deep checks search from a FEN)."""

    def run(self, cmd: str) -> list[str]:
        if cmd.startswith("position fen "):
            parts = cmd.split()
            k = parts.index("moves") if "moves" in parts else len(parts)
            b = chess.Board(" ".join(parts[2:k]))
            for u in parts[k + 1:]:
                b.push_uci(u)
            # as a startpos line with the same moves would be answered, keyed on the whole command
            self.commands.append(cmd)
            self.position = cmd
            self._board_override = b
            return []
        if cmd.startswith("position "):
            self._board_override = None
        if cmd.startswith("go ") and getattr(self, "_board_override", None) is not None:
            self.commands.append(cmd)
            b = self._board_override
            moves = sorted(m.uci() for m in b.legal_moves)
            seed = sum(map(ord, self.position)) % 97
            if not moves:
                return ["info depth 10 score mate 0", "bestmove (none)"]
            out = [f"info depth 10 seldepth 12 multipv {k + 1} score cp {seed - 40 - 7 * k} nodes 100 nps 1000 time 1 "
                   f"pv {moves[(seed + k) % len(moves)]}" for k in range(min(self.mpv, len(moves)))]
            return out + [f"bestmove {moves[seed % len(moves)]}"]
        return super().run(cmd)


class FakeBridge:
    """The engine worker's bridge (core.worker.js `startHosts`): `start` hands the search to the engine, which runs it at once
    and in order, as the engine worker would; `poll` answers "" for the first *slow* polls of each search, then its lines."""

    def __init__(self, fake: FakeUci, slow: int = 2) -> None:
        self.fake, self.slow = fake, slow
        self.pending: list | None = None
        self.left = 0
        self.starts = 0
        self.aborts = 0

    def start(self, lists_json: str) -> None:
        cmds = json.loads(lists_json)
        assert self.pending is None, "a search started while another was in flight"
        self.pending = [[self.fake.run(c) for c in cmds[0]]]
        self.left = self.slow
        self.starts += 1

    def poll(self, ms: int) -> str:
        if self.pending is None:
            return ""
        if self.left > 0:
            self.left -= 1
            return ""
        out, self.pending = self.pending, None
        return json.dumps(out)

    def abort(self) -> None:
        self.pending = None
        self.aborts += 1


def _drive(gen, eng: LiteEngine | None):
    """The web entry's step loop: each next() with the engine's pending searches allowed, as `WebServer.step` does."""
    events = []
    while True:
        if eng is not None:
            eng.pending_ok = True
        try:
            ev = next(gen)
        except StopIteration:
            return events
        finally:
            if eng is not None:
                eng.pending_ok = False
        events.append(ev)


def _plies(events):
    rows = {}
    for ev in events:
        if ev[0] == "ply":
            rows[ev[3].ply] = ev[3]
        assert ev[0] not in ("error", "engine_died"), ev
    return [rows[k] for k in sorted(rows)]


def _review(pending: bool, slow: int = 2):
    fake = FakeUci()
    bridge = FakeBridge(fake, slow) if pending else None
    eng = LiteEngine(fake.run, bridge=bridge)
    events = _drive(analyze_game_plies(eng, PGN, 14), eng)
    return fake, bridge, events


def test_pending_searches_send_the_same_commands_in_the_same_order_and_give_the_same_rows():
    sync_fake, _, sync_events = _review(False)
    fake, bridge, events = _review(True)
    assert fake.commands == sync_fake.commands
    assert _plies(events) == _plies(sync_events)
    assert bridge.starts == sum(1 for c in fake.commands if c.startswith("go "))
    assert sum(1 for ev in events if ev[0] == "searching") == 3 * bridge.starts     # each search: started, then two polls answered ""
    assert not any(ev[0] == "searching" for ev in sync_events)


def test_a_deep_check_asked_from_the_labelling_is_retried_with_the_same_answer(monkeypatch):
    real = analysis.label_ply
    asked: dict[str, list] = {"sync": [], "pending": []}
    mode = {"now": "sync"}

    def label_with_checks(plies, i, final, **kw):
        # every third ply: a BR-F check and a BR-H capture search, as `brilliant_path` asks them on a candidate
        if i % 3 == 1:
            ma = plies[i]
            asked[mode["now"]].append((i, "verify", kw["verify"](ma)))
            pos = chess.Board(ma.fen_before)
            pos.push(chess.Move.from_uci(ma.played_uci))
            caps = sorted(m.uci() for m in pos.legal_moves)[:2]
            asked[mode["now"]].append((i, "declined", kw["declined"](ma, caps)))
        return real(plies, i, final, **kw)

    monkeypatch.setattr(analysis, "label_ply", label_with_checks)
    sync_fake, _, sync_events = _review(False)
    mode["now"] = "pending"
    fake, bridge, events = _review(True, slow=1)
    assert fake.commands == sync_fake.commands
    # a retried labelling asks again; the answers each ply ends with are the synchronous ones
    assert {(i, k): v for i, k, v in asked["pending"]} == {(i, k): v for i, k, v in asked["sync"]}
    assert _plies(events) == _plies(sync_events)
    assert any(r.verify_depth for r in _plies(events))


def test_the_desktops_engine_never_yields_searching():
    _, _, events = _review(False)
    assert events[-1][0] == "done" and all(ev[0] in ("ply", "done") for ev in events)


def test_a_synchronous_command_while_a_search_runs_waits_for_it_and_keeps_it_for_the_job():
    fake = FakeUci()
    bridge = FakeBridge(fake, slow=3)
    eng = LiteEngine(fake.run, bridge=bridge)
    from zugzwang.core.analysis import configure_engine_for_analysis
    configure_engine_for_analysis(eng)
    board = chess.Board()
    limit = chess.engine.Limit(depth=14)
    eng.pending_ok = True
    with pytest.raises(SearchPending):
        eng.analyse(board, limit, multipv=3, game="g")
    eng.pending_ok = False
    eng.ping()                                   # a live command: the search is finished first
    assert bridge.pending is None
    eng.pending_ok = True
    infos = eng.analyse(board, limit, multipv=3, game="g")
    assert len(infos) == 3
    eng.settled()
    assert eng._done == {}


class FailingBridge(FakeBridge):
    """An engine worker whose search *fail_at* (1-based, counting starts) fails: `poll` raises, as core.worker.js's `read`."""

    def __init__(self, fake, fail_at: int, slow: int = 1) -> None:
        super().__init__(fake, slow)
        self.fail_at = fail_at

    def poll(self, ms: int) -> str:
        if self.pending is not None and self.starts == self.fail_at and self.left == 0:
            self.pending = None
            raise RuntimeError("engine worker 0: the search failed")
        return super().poll(ms)


def test_a_failed_search_ends_the_job_as_the_synchronous_engine_would_and_the_engine_goes_on():
    fake = FakeUci()
    bridge = FailingBridge(fake, fail_at=3)
    eng = LiteEngine(fake.run, bridge=bridge)
    events = _drive(analyze_game_plies(eng, PGN, 14), eng)
    assert events[-1][0] == "error" and "engine error" in events[-1][1]
    assert eng._inflight is None and eng._done == {}
    eng.ping()                                     # the engine answers again: nothing waits for the failed exchange
    events = _drive(analyze_game_plies(eng, PGN, 14), eng)
    assert events[-1][0] == "done"


def test_a_failed_deep_check_proves_nothing_and_the_review_goes_on(monkeypatch):
    real = analysis.label_ply
    seen = []

    def label_with_check(plies, i, final, **kw):
        if i == 4:
            seen.append(kw["verify"](plies[i]))
        return real(plies, i, final, **kw)
    monkeypatch.setattr(analysis, "label_ply", label_with_check)
    fake = FakeUci()
    # count the starts up to ply 4's check: before-search and after-search per ply, the check after ply 6's before-search
    sync = FakeUci()
    _drive(analyze_game_plies(LiteEngine(sync.run), PGN, 14), None)
    n_before_check = next(i for i, c in enumerate([c for c in sync.commands if c.startswith("go ")]) if "depth 2" in c) + 1
    bridge = FailingBridge(fake, fail_at=n_before_check)
    eng = LiteEngine(fake.run, bridge=bridge)
    events = _drive(analyze_game_plies(eng, PGN, 14), eng)
    assert events[-1][0] == "done"
    assert None in seen                            # the failed check proved nothing, as _verify's except says


def test_abort_drops_the_running_search():
    fake = FakeUci()
    bridge = FakeBridge(fake, slow=5)
    eng = LiteEngine(fake.run, bridge=bridge)
    eng.pending_ok = True
    with pytest.raises(SearchPending):
        eng.analyse(chess.Board(), chess.engine.Limit(depth=10), multipv=1, game="g")
    eng.abort_pending()
    assert bridge.aborts == 1 and eng._inflight is None and eng._done == {}


def test_a_file_served_as_chunks_reads_as_the_file():
    from zugzwang.web import remote
    data = bytes((i * 7 + 3) % 251 for i in range(5 * remote.BLOCK + 1234))
    chunks = remote.split_chunks(data)
    asked: list[int] = []

    def get(k: int) -> bytes:
        asked.append(k)
        return chunks[k]
    rf = remote.RangeFile(remote.chunked_fetch(get, len(data)), len(data))
    for a, b in [(0, 10), (remote.BLOCK - 5, remote.BLOCK + 5), (3 * remote.BLOCK, len(data)), (len(data) - 1, len(data))]:
        assert rf.pread(a, b) == data[a:b]
    man = remote.chunk_manifest("x.bin", data)
    assert man["count"] == len(chunks) == 6 and man["bytes"] == len(data) and man["chunk"] == remote.BLOCK


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "sidecar"))
    import web_entry
    from features import common
    monkeypatch.setattr(common, "_send", common._send)          # build() points it at its outbox: restored after the test
    monkeypatch.setattr(common, "_emit", common._emit)
    monkeypatch.setattr("threading.Thread.start", web_entry._park)
    # on Windows subprocess reads git's output in threads, which are parked here (SHIP-3 G); the website calls no git
    monkeypatch.setattr("zugzwang.core.provenance.code_commit", lambda: {"commit": None, "dirty": None})
    monkeypatch.setenv("ZUGZWANG_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZUGZWANG_DB", str(tmp_path / "zugzwang.db"))
    return web_entry


def _game(srv) -> int:
    return srv._db.save_game(played_at="2026-11-20T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                             termination="resignation", move_count=14, pgn=PGN, final_fen=chess.STARTING_FEN,
                             source="lichess", external_id="t1")


def test_a_review_asked_before_the_engine_waits_then_runs_in_the_engine_worker(web):
    srv = web.build()
    srv.take_output()
    gid = _game(srv)
    out = srv.rpc_analyze_game(gid)
    assert out["waitingForEngine"] is True and not srv.busy()
    assert srv.step() is False
    fake = FakeUci()
    bridge = FakeBridge(fake, slow=1)
    srv.attach_engine(fake.run, bridge, "full", "worker", FULL_SHA256)
    assert srv.busy()
    events = []
    while srv.step():
        pass
    events = [json.loads(x) for x in srv.take_output()]
    assert any(e.get("event") == "web_engine" and e["data"]["state"] == "ready" for e in events)
    assert bridge.starts > 0
    row = srv._db._conn.execute("SELECT engine_name, completed_at, provenance_json FROM analysis_runs WHERE id=?",
                                (out["runId"],)).fetchone()
    assert row[1] is not None
    prov = json.loads(row[2])
    assert prov["web"] == {"engine": "full", "layout": "worker", "sha256": FULL_SHA256, "hash_mb": 16}
    # no book in this test's data folder: the web's name, not the app's
    assert row[0] == "Stockfish web"


@pytest.mark.parametrize("kind,layout,sha,book,name", [
    ("full", "worker", FULL_SHA256, True, "Stockfish"),
    ("full", "one", FULL_SHA256, True, "Stockfish"),
    ("full", "worker", FULL_SHA256, False, "Stockfish web"),
    ("full", "worker", "0" * 64, True, "Stockfish web"),
    ("full", "shared:2", FULL_SHA256, True, "Stockfish web"),
    ("full", "threads:2", FULL_SHA256, True, "Stockfish web"),
    ("lite", "one", FULL_SHA256, True, "Stockfish lite"),
])
def test_only_the_apps_engine_and_options_store_the_apps_name(web, monkeypatch, kind, layout, sha, book, name):
    from zugzwang.core import books
    srv = web.build()
    monkeypatch.setattr(type(srv._openings), "has_book", property(lambda s: book))
    if book:
        srv._web_book = {"file": "b.bin", "sha256": next(b.sha256 for b in books.MANIFEST if b.id == books.DEFAULT_ID)}
    srv.attach_engine(FakeUci().run, None, kind, layout, sha)
    assert srv._run_engine_name() == name


def test_a_book_that_is_not_the_apps_default_is_never_the_apps(web, monkeypatch):
    srv = web.build()
    monkeypatch.setattr(type(srv._openings), "has_book", property(lambda s: True))
    srv.attach_engine(FakeUci().run, None, "full", "worker", FULL_SHA256)
    assert srv._run_engine_name() == "Stockfish web"            # a book opened with no record of which (WEB-0's data_open)
    srv._web_book = {"file": "other.bin", "sha256": "0" * 64}
    assert srv._run_engine_name() == "Stockfish web"


def test_another_engine_asked_for_cancels_the_running_review_and_the_next_waits(web):
    srv = web.build()
    gid = _game(srv)
    srv.attach_engine(FakeUci().run, FakeBridge(FakeUci()), "lite", "one", None)
    srv.rpc_analyze_game(gid)
    srv.step()
    srv.take_output()
    srv.detach_engine()
    out = [json.loads(x) for x in srv.take_output()]
    assert any(e.get("event") == "analysis_cancelled" for e in out)
    assert srv.rpc_analyze_game(gid)["waitingForEngine"] is True and not srv.busy()
    srv.attach_engine(FakeUci().run, None, "full", "one", FULL_SHA256)
    while srv.step():
        pass
    assert srv._db._conn.execute("SELECT COUNT(*) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0] == 1


def test_a_lite_review_shows_no_labels_and_its_report_reads_as_not_reviewed(web):
    srv = web.build()
    gid = _game(srv)
    srv.attach_engine(FakeUci().run, None, "lite", "one", None)
    rid = srv.rpc_analyze_game(gid)["runId"]
    while srv.step():
        pass
    g = srv.rpc_get_game(gid)
    assert g["analysis"]["runId"] == rid and g["analysis"]["labels"] is False
    assert all(m["classification"] == "" for m in g["analysis"]["moves"]) and g["analysis"]["whiteAccuracy"] is None
    assert all(m["lines"] for m in g["analysis"]["moves"])            # the engine's lines and scores stay
    rep = srv.rpc_game_report(gid)
    assert rep["analysed"] is False and rep["lite"] is True
    with pytest.raises(RuntimeError):
        srv.rpc_explain_move(gid, 3)


def test_a_full_review_keeps_its_labels(web):
    srv = web.build()
    gid = _game(srv)
    srv.attach_engine(FakeUci().run, None, "full", "one", FULL_SHA256)
    srv.rpc_analyze_game(gid)
    while srv.step():
        pass
    g = srv.rpc_get_game(gid)
    assert g["analysis"]["labels"] is True and any(m["classification"] for m in g["analysis"]["moves"])
    assert srv.rpc_game_report(gid)["analysed"] is True


def test_a_book_chunk_that_failed_its_check_makes_the_run_not_the_apps(web, monkeypatch):
    from zugzwang.core import books
    srv = web.build()
    monkeypatch.setattr(type(srv._openings), "has_book", property(lambda s: True))
    srv._web_book = {"file": "b.bin", "sha256": next(b.sha256 for b in books.MANIFEST if b.id == books.DEFAULT_ID)}
    srv.attach_engine(FakeUci().run, None, "full", "one", FULL_SHA256)
    assert srv._run_engine_name() == "Stockfish"
    gid = _game(srv)
    rid = srv.rpc_analyze_game(gid)["runId"]
    srv._web_book_failed = True                    # a chunk failed its check during the review
    while srv.step():
        pass
    assert srv._db._conn.execute("SELECT engine_name FROM analysis_runs WHERE id=?", (rid,)).fetchone()[0] == "Stockfish web"
    assert srv._run_engine_name() == "Stockfish web"


def test_a_book_opened_again_during_a_review_makes_that_run_not_the_apps(web, monkeypatch):
    from zugzwang.core import books
    srv = web.build()
    monkeypatch.setattr(type(srv._openings), "has_book", property(lambda s: True))
    srv._web_book = {"file": "b.bin", "sha256": next(b.sha256 for b in books.MANIFEST if b.id == books.DEFAULT_ID)}
    srv.attach_engine(FakeUci().run, None, "full", "one", FULL_SHA256)
    gid = _game(srv)
    rid = srv.rpc_analyze_game(gid)["runId"]
    srv.step()
    srv._book_epoch = getattr(srv, "_book_epoch", 0) + 1     # as web_book_open / web_data_open / a failed chunk do
    while srv.step():
        pass
    assert srv._db._conn.execute("SELECT engine_name FROM analysis_runs WHERE id=?", (rid,)).fetchone()[0] == "Stockfish web"
    rid2 = srv.rpc_analyze_game(gid)["runId"]                 # the next review, the book unchanged during it: the app's
    while srv.step():
        pass
    assert srv._db._conn.execute("SELECT engine_name FROM analysis_runs WHERE id=?", (rid2,)).fetchone()[0] == "Stockfish"


def test_a_measurement_hash_is_never_the_apps(web, monkeypatch):
    srv = web.build(None, None, "full", "one", 1, FULL_SHA256)
    monkeypatch.setattr(type(srv._openings), "has_book", property(lambda s: True))
    srv.attach_engine(FakeUci().run, None, "full", "one", FULL_SHA256)
    assert srv._run_engine_name() == "Stockfish web"


def test_an_engine_whose_configure_fails_is_not_kept_and_the_next_call_configures_again(web, monkeypatch):
    """WEB-1 addendum 2 (C's gap 3): lite() keeps its engine only once it is configured."""
    from zugzwang.core import analysis
    calls = []

    def configure(eng):
        calls.append(eng)
        if len(calls) == 1:
            raise RuntimeError("option refused")
        eng.configured = True
    monkeypatch.setattr(analysis, "configure_engine_for_analysis", configure)   # build() imports it from here
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, None, "full", "one", FULL_SHA256)
    srv._lite = None
    calls.clear()
    with pytest.raises(RuntimeError, match="option refused"):
        srv.lite()
    assert srv._lite is None                                    # nothing kept
    eng = srv.lite()
    assert getattr(eng, "configured", False) and srv._lite is eng and len(calls) == 2
    assert calls[0] is not calls[1]                             # a new engine, configured again


def test_web_has_games_counts_finished_reviews_for_get_the_app(web):
    """WEB-1 E: "Get the app" shows only after the first review: the core counts finished reviews, not one begun."""
    srv = web.build()
    assert srv.web_web_has_games() == {"games": 0, "reviews": 0}
    gid = _game(srv)
    rid = srv._db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    assert srv.web_web_has_games() == {"games": 1, "reviews": 0}       # begun, not finished
    srv._db._conn.execute("UPDATE analysis_runs SET completed_at='2026-12-12T00:00:00+00:00' WHERE id=?", (rid,))
    assert srv.web_web_has_games() == {"games": 1, "reviews": 1}

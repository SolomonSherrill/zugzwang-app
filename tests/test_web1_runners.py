"""WEB-1 C (WEB.md Y7): the stepped runners, and the incremental sync the site and the app share.

- **Incremental sync.** A sync fetches each account's games from its newest stored one on (Lichess `since`, Chess.com's monthly
  archives from its month), less a day; with none stored, or "full", the whole history as before. The account is told by the
  stored PGN's White or Black, so a new username's older games are fetched whole.
- **The site's runners** are tasks the web server steps (`sidecar/web_runners.py`): the sync over the page's fetch (a fake one
  here), Settings' username check replying when both sites have answered, the coach's overview in steps, "why it works now" on
  the site's engine without interleaving a review's searches, and "Review several…" as reviews one after another.
No network and no Stockfish: the fetch and the engine are fakes; these tests check the plumbing."""
from __future__ import annotations

import json
import types
from datetime import datetime, timezone
from pathlib import Path

import chess
import pytest

from zugzwang.core import platform_sync as ps
from zugzwang.core.database import Database
from zugzwang.core.sync_store import set_sync_mark, sync_since
from zugzwang.web import net
from zugzwang.web.engine import FULL_SHA256

from tests.test_web1_engine import FakeBridge, FakeUci, web  # noqa: F401 — the fixture
from tests.sidecar_patch import patch_sidecar
from tests.test_sidecar_rpc import sidecar


def _li_pgn(gid: str, white: str, black: str, day: str, time_: str = "10:00:00") -> str:
    return (f'[Event "Rated blitz game"]\n[Site "https://lichess.org/{gid}"]\n[Date "{day}"]\n[White "{white}"]\n'
            f'[Black "{black}"]\n[Result "1-0"]\n[UTCDate "{day}"]\n[UTCTime "{time_}"]\n\n'
            "1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n")


def _cc_id(num: int) -> str:
    """A made-up Chess.com game number (twelve digits, as theirs are)."""
    return "9" + f"{num:011d}"


def _cc_game(num: int, white: str, black: str, day: str) -> dict:
    pgn = (f'[Event "Live Chess"]\n[Site "Chess.com"]\n[Date "{day}"]\n[White "{white}"]\n[Black "{black}"]\n'
           f'[Result "1-0"]\n[UTCDate "{day}"]\n[UTCTime "12:00:00"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n')
    return {"url": f"https://www.chess.com/game/live/{_cc_id(num)}", "uuid": f"00000000-aaaa-11f1-8000-aaaaaaaa{num:04d}", "pgn": pgn,
            "rules": "chess", "rated": True}


class FakeNet:
    """The page's fetch: *answers* maps an address's start to (status, body); each request is done on its second look."""

    def __init__(self, answers: dict) -> None:
        self.answers = answers
        self.started: list[str] = []
        self._out: dict[int, dict] = {}
        self._looks: dict[int, int] = {}

    def start(self, url, accept, timeout_ms):
        self.started.append(url)
        h = len(self.started)
        status, body = next(((s, b) for k, (s, b) in self.answers.items() if url.startswith(k)), (0, ""))
        self._out[h] = {"status": status, "body": body, "error": None if status else "offline", "retryAfter": None}
        return h

    def sleep(self, ms):
        self.started.append(f"sleep {ms}")
        h = len(self.started)
        self._out[h] = {"status": 200, "body": ""}
        return h

    def done(self, h):
        self._looks[h] = self._looks.get(h, 0) + 1
        return self._looks[h] > 1

    def take(self, h):
        return self._out.pop(h)


def _ms(*ymdh) -> int:
    return int(datetime(*ymdh, tzinfo=timezone.utc).timestamp() * 1000)


def _events(srv) -> list[dict]:
    return [json.loads(x) for x in srv.take_output()]


def _run(srv, limit: int = 10_000) -> None:
    for _ in range(limit):
        if not srv.step():
            return
    raise AssertionError("the server never went idle")


# ── the shared core ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_lichess_address_carries_since_and_no_cap_when_incremental():
    url = ps.lichess_games_url("me_test", max_games=None, since_ms=ps.lichess_since_ms("2026-11-20T10:00:00+00:00"))
    assert f"since={_ms(2026, 11, 19, 10)}" in url and "max=" not in url    # the day's margin
    assert "since=" not in ps.lichess_games_url("me_test")


def test_chesscom_reads_the_newest_stored_games_month_and_after(monkeypatch):
    got = []

    def fake_json(url):
        got.append(url)
        if url.endswith("/archives"):
            return {"archives": [f"https://api.chess.com/pub/player/me_test/games/{m}" for m in
                                 ("2026/09", "2026/10", "2026/11", "2026/12")]}
        return {"games": []}
    monkeypatch.setattr(ps, "_http_get_json", fake_json)
    ps.fetch_chesscom_games("me_test", since="2026-11-01T05:00:00+00:00")          # less a day: October
    assert [u.rsplit("/games/", 1)[1] for u in got[1:]] == ["2026/12", "2026/11", "2026/10"]
    got.clear()
    ps.fetch_chesscom_games("me_test")
    assert len(got) == 5                                                           # the whole history, as before


def test_the_mark_is_the_accounts_last_completed_sync(tmp_path):
    db = Database(tmp_path / "z.db")
    assert sync_since(db, "lichess", "me_test") is None                            # never synced: the whole history
    g = [types.SimpleNamespace(played_at=t) for t in ("2026-11-01T10:00:00+00:00", "2026-11-05T10:00:00+00:00")]
    assert set_sync_mark(db, "lichess", "Me_Test", g, None) == "2026-11-05T10:00:00+00:00"
    assert sync_since(db, "lichess", "me_test") == "2026-11-05T10:00:00+00:00"   # the account, any case
    assert sync_since(db, "chesscom", "me_test") is None and sync_since(db, "lichess", "other") is None
    assert set_sync_mark(db, "lichess", "me_test", [], "2026-11-05T10:00:00+00:00") == "2026-11-05T10:00:00+00:00"


@pytest.mark.parametrize("status,want", [(200, "found"), (404, "not_found"), (410, "not_found"), (429, "unreachable"),
                                         (500, "unreachable"), (0, "unreachable")])
def test_a_username_answer_reads_as_the_apps(status, want):
    assert ps.username_answer(status, "offline")["status"] == want


# ── the app's sync ────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def runner(monkeypatch):
    patch_sidecar(monkeypatch, sidecar, "_emit", lambda *a, **k: None)
    r = sidecar.SyncRunner(lambda fn: fn(), sidecar.EngineBudget(cores=1, idle_ceiling=1))
    r._analyze_pending = lambda *a, **k: 0
    yield r
    r._quit_engine()


def test_the_apps_sync_asks_from_the_last_completed_sync_and_full_asks_everything(tmp_path, runner, monkeypatch):
    from zugzwang.core.import_pgn import parse_pgn_games
    db = Database(tmp_path / "z.db")
    asked = []
    fetched = list(parse_pgn_games(_li_pgn("a1", "me_test", "x", "2026.11.05"), usernames=["me_test"], keep_comments=True))

    def fetch(username, usernames=None, openings=None, **kw):
        asked.append(kw.get("since"))
        return list(fetched)
    monkeypatch.setitem(sidecar.SyncRunner._FETCHERS, "lichess", fetch)
    runner._sync_source(db, None, "lichess", "me_test", ["me_test"], 14)       # the first: the whole history
    runner._sync_source(db, None, "lichess", "me_test", ["me_test"], 14)       # then from its newest game
    runner._full = True
    runner._sync_source(db, None, "lichess", "me_test", ["me_test"], 14)
    runner._full = False
    runner._sync_source(db, None, "lichess", "someone_new", ["someone_new"], 14)
    assert asked == [None, "2026-11-05T10:00:00+00:00", None, None]


def test_a_cancelled_sync_moves_no_mark(tmp_path, runner, monkeypatch):
    from zugzwang.core.import_pgn import parse_pgn_games
    db = Database(tmp_path / "z.db")
    games = [g for day in ("2026.11.05", "2026.11.06") for g in
             parse_pgn_games(_li_pgn("c" + day[-2:], "me_test", "x", day), usernames=["me_test"], keep_comments=True)]
    monkeypatch.setitem(sidecar.SyncRunner._FETCHERS, "lichess", lambda *a, **k: list(games))
    runner._cancel = True
    runner._sync_source(db, None, "lichess", "me_test", ["me_test"], 14)
    assert sync_since(db, "lichess", "me_test") is None


# ── the site's sync ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_sites_sync_fetches_stores_and_says_so_then_asks_only_from_the_newest(web, monkeypatch):
    fake = FakeNet({"https://lichess.org/api/games/user/me_test": (200, _li_pgn("g1", "me_test", "x", "2026.11.20")
                                                                    + "\n" + _li_pgn("g2", "y", "me_test", "2026.11.21"))})
    monkeypatch.setattr(net, "backend", fake)
    srv = web.build()
    srv.take_output()
    out = srv.rpc_start_sync(lichess="me_test")
    assert out == {"started": True, "sources": ["lichess"]} and srv._sync.running()
    _run(srv)
    ev = _events(srv)
    names = [e.get("event") for e in ev if e.get("event", "").startswith("sync_")]
    assert names[0] == "sync_progress" and names[-1] == "sync_finished" and "sync_done" in names
    done = next(e for e in ev if e.get("event") == "sync_done")["data"]
    assert done["new"] == 2 and done["analyzed"] == 0 and done["run"] == 1
    assert not srv._sync.running()
    assert "since=" not in fake.started[0]
    srv.rpc_start_sync(lichess="me_test")
    _run(srv)
    assert f"since={_ms(2026, 11, 20, 10)}" in fake.started[1]                      # 2026-11-21T10:00Z less a day
    assert next(e for e in _events(srv) if e.get("event") == "sync_done")["data"]["new"] == 0


def test_the_sites_sync_reads_chesscoms_archives_from_the_month(web, monkeypatch):
    base = "https://api.chess.com/pub/player/me_test/games"
    fake = FakeNet({f"{base}/archives": (200, json.dumps({"archives": [f"{base}/2026/10", f"{base}/2026/11"]})),
                    f"{base}/2026/10": (200, json.dumps({"games": [_cc_game(1, "me_test", "x", "2026.10.03")]})),
                    f"{base}/2026/11": (200, json.dumps({"games": [_cc_game(2, "x", "me_test", "2026.11.03"),
                                                                    {"rules": "chess960", "pgn": "x"}]}))})
    monkeypatch.setattr(net, "backend", fake)
    srv = web.build()
    srv.take_output()
    srv.rpc_start_sync(chesscom="me_test")
    _run(srv)
    done = next(e for e in _events(srv) if e.get("event") == "sync_done")["data"]
    assert done["new"] == 2
    ids = {r[0] for r in srv._db._conn.execute("SELECT external_id FROM games WHERE source='chesscom'")}
    assert ids == {_cc_id(1), _cc_id(2)}
    srv.rpc_start_sync(chesscom="me_test")
    _run(srv)
    assert fake.started[-2:] == [f"{base}/archives", f"{base}/2026/11"]           # 2026-11-03 less a day: November on


def test_the_sites_copy_guard_sees_the_whole_fetch_and_stores_nothing(web, monkeypatch):
    # 120 games; 70 of them are stored copies under other ids (the old sync's): more than half, the guard's case
    pgns = [_li_pgn(f"n{i:03d}", "me_test", "x", f"2026.{1 + i // 28:02d}.{1 + i % 28:02d}") for i in range(120)]
    monkeypatch.setattr(net, "backend", FakeNet({"https://lichess.org/": (200, "\n".join(pgns))}))
    srv = web.build()
    srv.take_output()
    from zugzwang.core.import_pgn import parse_pgn_games
    for pg in list(parse_pgn_games("\n".join(pgns[:70]), usernames=["me_test"], keep_comments=True)):
        srv._db.save_game(played_at=pg.played_at, player_color=pg.player_color, skill_level=0, result=pg.result,
                          termination=pg.termination, move_count=pg.move_count, pgn=pg.pgn, final_fen=pg.final_fen,
                          source="lichess", external_id="old-" + pg.external_id)
    srv.rpc_start_sync(lichess="me_test")
    _run(srv)
    err = next(e for e in _events(srv) if e.get("event") == "sync_error")["data"]
    assert err["source"] == "lichess"
    assert srv._db._conn.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 70            # nothing stored
    assert sync_since(srv._db, "lichess", "me_test") is None                                    # and no mark


def test_a_user_the_site_does_not_know_is_a_sync_error_and_the_run_ends(web, monkeypatch):
    monkeypatch.setattr(net, "backend", FakeNet({"https://lichess.org/": (404, "")}))
    srv = web.build()
    srv.take_output()
    srv.rpc_start_sync(lichess="nobody_here")
    _run(srv)
    ev = _events(srv)
    err = next(e for e in ev if e.get("event") == "sync_error")["data"]
    assert "User not found (HTTP 404)" in err["message"] and err["source"] == "lichess"
    assert ev[-1]["event"] == "sync_finished" or any(e.get("event") == "sync_finished" for e in ev)
    assert not srv._sync.running()


def test_the_sync_steps_while_its_request_runs_and_answers_requests_between(web, monkeypatch):
    fake = FakeNet({"https://lichess.org/": (200, _li_pgn("g1", "me_test", "x", "2026.11.20"))})
    fake.done = lambda h: False                       # the request never ends: nothing to step, the page waits
    monkeypatch.setattr(net, "backend", fake)
    srv = web.build()
    srv.take_output()
    srv.rpc_start_sync(lichess="me_test")
    srv.step()
    assert not srv.busy()                             # waiting on the network is not work
    assert srv.rpc_sync_status()["syncing"] is True


# ── Settings' username check ──────────────────────────────────────────────────────────────────────────────────────────

def test_the_username_check_replies_when_both_sites_have_answered(web, monkeypatch):
    monkeypatch.setattr(net, "backend", FakeNet({"https://lichess.org/api/user/": (200, "{}"),
                                                 "https://api.chess.com/pub/player/": (404, "")}))
    srv = web.build()
    srv.take_output()
    srv.handle(json.dumps({"id": 7, "method": "check_usernames", "params": {"lichess": "me_test", "chesscom": "gone"}}))
    assert not any(e.get("id") == 7 for e in _events(srv))
    _run(srv)
    reply = next(e for e in _events(srv) if e.get("id") == 7)["result"]
    assert reply == {"chesscom": {"status": "not_found", "message": None}, "lichess": {"status": "found", "message": None}}
    srv.handle(json.dumps({"id": 8, "method": "check_usernames", "params": {"lichess": "", "chesscom": ""}}))
    _run(srv)
    assert next(e for e in _events(srv) if e.get("id") == 8)["result"] == {"chesscom": None, "lichess": None}


# ── the rules file (WEB-1 F, WEB.md Y13) ──

def test_the_site_hands_in_the_rules_file_its_page_fetched(web, tmp_path):
    """rules_status on the website answers at once, on the dispatch (no thread); a file the page fetched (raw) is checked and kept."""
    from tests.test_rules import KEYS, _doc, _shipped, _signed
    from zugzwang.core import rules as R
    R.reset(R.RulesStore(tmp_path / "rules", keys=KEYS, shipped=_shipped(tmp_path, 2)))
    try:
        srv = web.build()
        srv.take_output()
        srv.handle(json.dumps({"id": 21, "method": "rules_status", "params": {"fetch": True}}))
        first = next(e for e in _events(srv) if e.get("id") == 21)["result"]
        assert first["serial"] == 2 and first["source"] == "shipped"
        srv.handle(json.dumps({"id": 22, "method": "rules_status", "params": {"raw": _signed(_doc(9)).decode()}}))
        got = next(e for e in _events(srv) if e.get("id") == 22)["result"]
        assert got["serial"] == 9 and got["source"] == "kept" and got["fetch"] == "fetched serial 9"
        srv.handle(json.dumps({"id": 23, "method": "rules_status", "params": {"raw": "not a file"}}))
        bad = next(e for e in _events(srv) if e.get("id") == 23)["result"]
        assert bad["serial"] == 9 and bad["fetch"].startswith("refused (")
    finally:
        R.reset(None)


def test_the_site_checks_a_report_and_leaves_the_post_to_its_page(web, monkeypatch):
    """WEB-1 F (WEB.md Y13b): report_send on the website checks the text and answers where the page posts it; a text that is not
    a report Zugzwang makes is refused before anything goes."""
    from zugzwang import build_info
    from zugzwang.core import error_report as er
    monkeypatch.delenv("ZUGZWANG_REPORTS_URL", raising=False)
    monkeypatch.setattr("zugzwang.config.FRIENDS_SERVER_URL", "https://api.zugzwangapp.com")   # only read, never reached
    monkeypatch.setattr(build_info, "info", lambda: {"version": "0.1.0-beta.38", "beta": False, "target": "web", "commit": None})
    srv = web.build()
    srv.take_output()
    r = er.from_webview(where="app", kind="TypeError", message="m", stack="", app="0.1.0-beta.38", platform_="web", os_="browser",
                        scrub=srv._scrubber([]))
    srv.handle(json.dumps({"id": 31, "method": "report_send", "params": {"text": er.report_text(r)}}))
    assert next(e for e in _events(srv) if e.get("id") == 31)["result"] == {"ok": False, "post": "https://api.zugzwangapp.com/v1/reports"}
    srv.handle(json.dumps({"id": 32, "method": "report_send", "params": {"text": "{\"anything\": 1}"}}))
    assert "not a report Zugzwang makes" in next(e for e in _events(srv) if e.get("id") == 32)["error"]["message"]


# ── the coach ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_the_coach_builds_its_overview_in_steps(web):
    srv = web.build()
    srv.take_output()
    srv._coach.rebuild()
    srv._coach.rebuild()                              # asked twice while queued: built once
    assert len([t for t in srv._tasks if t["name"] == "coach"]) == 1
    steps = 0
    while srv.step():
        steps += 1
    assert steps >= 3
    assert srv._coach.latest is not None
    assert any(e.get("event") == "coach_updated" for e in _events(srv))


def test_the_coachs_scan_computes_each_runs_moments_on_the_sites_engine(web, monkeypatch):
    from tests.test_web0b_full import PGN
    from zugzwang.core import books
    srv = web.build()
    # the app's engine, options and book: the run is standard, so the coach reads it (as the site's runs are)
    monkeypatch.setattr(type(srv._openings), "has_book", property(lambda s: True))
    srv._web_book = {"file": "b.bin", "sha256": next(b.sha256 for b in books.MANIFEST if b.id == books.DEFAULT_ID)}
    fake = FakeUci()
    srv.attach_engine(fake.run, FakeBridge(fake, slow=1), "full", "worker", FULL_SHA256)
    srv.take_output()
    gid = srv._db.save_game(played_at="2026-11-20T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                            termination="", move_count=14, pgn=PGN, final_fen=chess.STARTING_FEN, source="lichess",
                            external_id="m1")
    rid = srv.rpc_analyze_game(gid)["runId"]
    _run(srv)                                         # the review, then (its "done") the coach's scan of the new run
    n = srv._db._conn.execute("SELECT COUNT(*) FROM coach_moments WHERE run_id=?", (rid,)).fetchone()[0]
    assert n == 1
    ev = _events(srv)
    assert any(e.get("event") == "coach_progress" and e["data"].get("finished") for e in ev)
    assert any(e.get("event") == "coach_updated" for e in ev)
    assert srv._coach_refill_running is False and srv._engine_held is False


# ── why it works now ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_why_now_runs_on_the_sites_engine_and_never_between_a_reviews_searches(web, monkeypatch):
    from zugzwang.core.why_now import run as RUN

    def judge(item, search):
        b = chess.Board()
        search(b)
        search(b, chess.Move.from_uci("e2e4"))
        return {"sentence": "It works now.", "marks": []}
    monkeypatch.setattr(RUN, "judge", judge)
    from tests.test_web1_engine import _game
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, FakeBridge(fake, slow=2), "full", "worker", FULL_SHA256)
    srv.take_output()
    runner = srv._why_now_runner()
    runner.submit({"key": "k1", "item": {"kind": "G", "uci": "e2e4"}, "cache": ("c1",)})
    srv.step()                                        # the task waits for the engine and no review: both so
    srv.step()                                        # the judgement starts: it holds the engine
    assert srv._engine_held is True
    gid = _game(srv)
    srv.rpc_analyze_game(gid)
    _run(srv)
    gos = [c for c in fake.commands if c.startswith("go ")]
    why = [i for i, c in enumerate(gos) if "movetime" in c]
    review = [i for i, c in enumerate(gos) if "movetime" not in c]
    assert len(why) == 2 and review and max(why) < min(review)
    ev = _events(srv)
    assert next(e for e in ev if e.get("event") == "move_why_now")["data"]["sentence"] == "It works now."
    assert srv._engine_held is False and runner.known(("c1",))["sentence"] == "It works now."


# ── puzzles on demand ─────────────────────────────────────────────────────────────────────────────────────────────────

def _puzzle_site(tmp_path, monkeypatch):
    """tools/web1/puzzle_data.py's files from a small CSV of Lichess's form, served by a fake `js.zugzwangGet`."""
    import sys
    import types
    from compression import zstd
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "web1"))
    import puzzle_data
    monkeypatch.setattr(puzzle_data, "PART", 4)
    rows = ["PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags"]
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 2 3"
    for i in range(30):
        theme = "mateIn1 short" if 10 <= i < 16 else "fork middlegame"
        rows.append(f"p{i:03d},{fen},f3f7,{1450 + i * 5},80,{90 - i},{100 + i},{theme},https://lichess.org/x{i},")
    rows.append(f"pfew,{fen},f3f7,1500,80,90,10,fork,,")             # under 50 plays: the app's filter drops it
    src = tmp_path / "p.csv.zst"
    src.write_bytes(zstd.compress(("\n".join(rows) + "\n").encode()))
    out = tmp_path / "public"
    summary = puzzle_data.build(out, tmp_path, source=(src, "2026-12-01"))
    gets = []

    def get(url):
        gets.append(url)
        data = (out / url.removeprefix("./data/")).read_bytes()
        return types.SimpleNamespace(to_bytes=lambda: data)
    monkeypatch.setitem(sys.modules, "js", types.SimpleNamespace(zugzwangGet=get))
    return summary, gets


def test_puzzles_come_from_the_sites_files_as_they_are_needed(web, tmp_path, monkeypatch):
    summary, gets = _puzzle_site(tmp_path, monkeypatch)
    assert summary["count"] == 30 and summary["rowsRead"] == 31
    srv = web.build()
    st = srv.rpc_puzzle_status()
    assert st["imported"] is True and st["count"] == 30 and st["source"] == "website"
    assert srv.rpc_count_theme_puzzles(["mateIn1"], 100)["count"] == 0            # the default rating, 800: none so low
    srv._db.save_puzzle_rating(1500, 100, 0.06)
    assert srv.rpc_count_theme_puzzles(["mateIn1"], 100)["count"] == 6
    got = srv.rpc_next_puzzles(1500, 100, ["mateIn1"], 3)["puzzles"]
    assert len(got) == 3 and all("mateIn1" in p["themes"] for p in got)
    fetched = [g for g in gets if g.endswith(".csv")]
    files = sorted((tmp_path / "public" / "puzzles").glob("*/*.csv"))
    holding = [f for f in files if any("mateIn1" in r and 1400 <= int(r.split(",")[3]) <= 1600
                                       for r in f.read_text().splitlines())]
    assert fetched and len(fetched) <= len(holding) < len(files)                   # only files holding mateIn1 puzzles
    assert all(any("mateIn1" in r for r in (tmp_path / "public" / g.removeprefix("./data/")).read_text().splitlines())
               for g in fetched)
    n = srv._db._conn.execute("SELECT COUNT(*) FROM puzzles").fetchone()[0]
    srv.rpc_next_puzzles(1500, 100, ["mateIn1"], 3)
    assert srv._db._conn.execute("SELECT COUNT(*) FROM puzzles").fetchone()[0] == n   # nothing more to fetch


def test_a_puzzle_file_that_is_not_the_manifests_stores_nothing(web, tmp_path, monkeypatch):
    _puzzle_site(tmp_path, monkeypatch)
    (tmp_path / "public" / "puzzles" / "1500" / "0.csv").write_text("evil,x,y,1500,80,1,100,fork,,\n")
    srv = web.build()
    srv._db.save_puzzle_rating(1500, 100, 0.06)
    srv._puzzle_positions = lambda lo, hi, themes: {"1500": [0]}
    assert srv.rpc_next_puzzles(1500, 100, None, 3)["puzzles"] == []
    assert srv._db._conn.execute("SELECT COUNT(*) FROM puzzles").fetchone()[0] == 0


def test_two_tasks_never_hold_the_engine_at_once(web, monkeypatch):
    from zugzwang.core.why_now import run as RUN
    holders = []

    def judge(item, search):
        holders.append(srv._engine_held)
        search(chess.Board())
        return {"sentence": "Now.", "marks": []}
    monkeypatch.setattr(RUN, "judge", judge)
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, FakeBridge(fake, slow=2), "full", "worker", FULL_SHA256)
    srv.take_output()
    srv._engine_held = True                           # another task (the coach's scan) holds it
    runner = srv._why_now_runner()
    runner.submit({"key": "k1", "item": {"kind": "G", "uci": "e2e4"}, "cache": ("c1",)})
    for _ in range(5):
        srv.step()
    assert holders == []                              # it waits for the other to let go
    srv._engine_held = False
    _run(srv)
    assert holders and all(holders)


def test_review_several_waits_behind_the_users_review_and_retries_one_it_replaced(web):
    from tests.test_web0b_full import PGN
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, None, "full", "one", FULL_SHA256)
    srv.take_output()
    ids = [srv._db.save_game(played_at=f"2026-11-2{i}T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                             termination="", move_count=14, pgn=PGN, final_fen=chess.STARTING_FEN, source="lichess",
                             external_id=f"w{i}") for i in range(2)]
    srv.rpc_analyze_pending(source="lichess", depth=14)
    for _ in range(5):                                # the batch starts its first game (the newest)
        if srv._jobs:
            break
        srv.step()
    batch_run = srv._jobs[0]["runId"]
    user = srv.rpc_analyze_game(ids[0], 14)["runId"]  # the user asks for a review: it replaces the batch's
    _run(srv)
    ev = _events(srv)
    assert any(e.get("event") == "analysis_cancelled" and e["data"].get("runId") == batch_run for e in ev) or \
        any(e.get("event") == "analysis_cancelled" for e in ev)
    done = next(e for e in ev if e.get("event") == "sync_done")["data"]
    assert done["analyzed"] == 2                      # the replaced game was reviewed again, last
    completed = {r[0] for r in srv._db._conn.execute("SELECT game_id FROM analysis_runs WHERE completed_at IS NOT NULL")}
    assert completed == set(ids)
    assert srv._db._conn.execute("SELECT completed_at FROM analysis_runs WHERE id=?", (user,)).fetchone()[0] is not None


def test_a_puzzle_request_fetches_at_most_three_files(web, tmp_path, monkeypatch):
    _, gets = _puzzle_site(tmp_path, monkeypatch)
    srv = web.build()
    srv.rpc_next_puzzles(1500, 200, None, 10)         # wants 30: more files than three hold
    assert len([g for g in gets if g.endswith(".csv")]) == 3
    srv.rpc_next_puzzles(1500, 200, None, 10)
    assert len([g for g in gets if g.endswith(".csv")]) == 6


def test_practice_probes_fetch_a_file_for_a_theme_and_at_most_three_per_request(web, tmp_path, monkeypatch):
    _, gets = _puzzle_site(tmp_path, monkeypatch)
    srv = web.build()
    rating = 1500
    srv._probe_budget = 0
    assert srv._db.pick_probe_puzzle("mateIn1", rating, 400) is None              # outside a Practice request: no fetch
    csv_before = len([g for g in gets if g.endswith(".csv")])
    assert csv_before == 0
    srv._probe_budget = 3
    pz = srv._db.pick_probe_puzzle("mateIn1", rating, 400)
    assert pz is not None
    assert len([g for g in gets if g.endswith(".csv")]) == csv_before + 1
    before = len([g for g in gets if g.endswith(".csv")])
    srv._probe_budget = 3
    # forks at ten ratings, ±5: their puzzles sit in five or more files not fetched yet; unbudgeted, each miss would fetch one
    for r in range(1450, 1600, 15):
        srv._db.pick_probe_puzzle("fork", r, 5)
    assert len([g for g in gets if g.endswith(".csv")]) == before + 3 and srv._probe_budget == 0


def test_a_practice_request_sets_its_probe_budget_and_ends_it(web, monkeypatch):
    srv = web.build()
    seen = []
    parent = next(c for c in type(srv).__mro__[1:] if "rpc_practice_session" in c.__dict__)     # what super() reaches
    monkeypatch.setattr(parent, "rpc_practice_session", lambda self, group=None: seen.append(self._probe_budget) or {})
    srv.rpc_practice_session()
    assert seen == [srv.PUZZLE_FILES_PER_ASK] and srv._probe_budget == 0


def test_an_engine_that_fails_to_start_leaves_nothing_held(web, monkeypatch):
    from zugzwang.core.why_now import run as RUN
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, FakeBridge(fake, slow=2), "full", "worker", FULL_SHA256)
    srv.take_output()
    monkeypatch.setattr(RUN, "judge", lambda item, search: {"sentence": "Now.", "marks": []})

    def broken():
        raise RuntimeError("no engine")
    monkeypatch.setattr(srv, "lite", broken)
    runner = srv._why_now_runner()
    runner.submit({"key": "k1", "item": {"kind": "G", "uci": "e2e4"}, "cache": ("c1",)})
    runner.submit({"key": "k2", "item": {"kind": "G", "uci": "d2d4"}, "cache": ("c2",)})
    for _ in range(6):
        srv.step()
    assert srv._engine_held is False
    said = [e["data"] for e in _events(srv) if e.get("event") == "move_why_now"]
    assert sorted(d["key"] for d in said) == ["k1", "k2"] and all(d["error"] == "no engine" for d in said)


# ── "Review several…" ─────────────────────────────────────────────────────────────────────────────────────────────────

def test_review_several_runs_the_sites_reviews_one_after_another(web):
    from tests.test_web0b_full import PGN
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, None, "full", "one", FULL_SHA256)
    srv.take_output()
    for i, day in enumerate(("2026-11-20", "2026-11-21")):
        srv._db.save_game(played_at=f"{day}T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                          termination="", move_count=14, pgn=PGN, final_fen=chess.STARTING_FEN, source="lichess",
                          external_id=f"r{i}")
    out = srv.rpc_analyze_pending(source="lichess", depth=14)
    assert out["started"] is True
    _run(srv)
    ev = _events(srv)
    done = next(e for e in ev if e.get("event") == "sync_done")["data"]
    assert done["analyzed"] == 2
    assert srv._db._conn.execute("SELECT COUNT(*) FROM analysis_runs WHERE completed_at IS NOT NULL").fetchone()[0] == 2
    prog = [e["data"]["done"] for e in ev if e.get("event") == "sync_progress"]
    assert prog == [0, 1, 2]

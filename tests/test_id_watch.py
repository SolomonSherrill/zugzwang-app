"""SYNC-FIX C5 (addendum 2, 2026-12-10, "why was this not a test??"): a Chess.com or Lichess game whose id cannot be read is never stored
silently as new, and tools/id_watch.py fails visibly when an id stops parsing. Made-up ids and accounts only; no network."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from zugzwang.core import platform_sync as ps
from zugzwang.core.database import Database
from zugzwang.core.import_pgn import parse_pgn_games
from zugzwang.core.sync_store import store_fetched

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("id_watch", ROOT / "tools" / "id_watch.py")
id_watch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(id_watch)

N1 = "900000000001"
ME, OPP = "me_test", "opp_test"          # made-up players (the public scan reads a literal header as a player's name)
U1 = "00000000-aaaa-11f1-8000-aaaaaaaa0001"


def cc_pgn(link: str, sec: int = 0, moves: str = "1. e4 e5 2. Nf3 Nc6 1-0") -> str:
    return (f'[Site "Chess.com"]\n[White "{ME}"]\n[Black "{OPP}"]\n[Result "1-0"]\n[UTCDate "2026.11.01"]\n'
            f'[UTCTime "10:00:{sec:02d}"]\n[Link "{link}"]\n\n{moves}\n')


def li_pgn(site: str, sec: int = 0, moves: str = "1. d4 d5 2. c4 e6 0-1") -> str:
    return (f'[Site "{site}"]\n[White "{ME}"]\n[Black "{OPP}"]\n[Result "0-1"]\n[UTCDate "2026.11.02"]\n'
            f'[UTCTime "11:00:{sec:02d}"]\n\n{moves}\n')


def one(text):
    (g,) = list(parse_pgn_games(text, usernames=["me_test"], keep_comments=True))
    return g


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "z.db")
    d.migrate_attribution()
    return d


@pytest.mark.parametrize("source, text, stored_text", [
    ("chesscom", cc_pgn("https://www.chess.com/game/live/a-form-nobody-reads"), cc_pgn(f"https://www.chess.com/game/live/{N1}")),
    ("lichess", li_pgn("https://lichess.org/"), li_pgn("https://lichess.org/AbCd1234")),
])
def test_an_unreadable_id_of_a_stored_game_is_not_stored_again(db, source, text, stored_text):
    s = one(stored_text)
    db.save_game(played_at=s.played_at, player_color=s.player_color, skill_level=0, result=s.result, termination="",
                 move_count=s.move_count, pgn=s.pgn, final_fen=s.final_fen, source=source, external_id=s.external_id)
    g = one(text)
    assert g.external_id is None and g.external_uuid is None
    res = store_fetched(db, source, [g])
    assert (res.new, res.known_by_content) == (0, 1)


@pytest.mark.parametrize("source, text", [
    ("chesscom", cc_pgn("https://www.chess.com/game/live/a-form-nobody-reads")),
    ("lichess", li_pgn("https://lichess.org/")),
])
def test_an_unreadable_id_of_a_new_game_is_stored_and_said(db, source, text, tmp_path, monkeypatch):
    res = store_fetched(db, source, [one(text)])
    assert res.new == 1 and res.stored_without_id == 1
    # and the sync says so (a sync_warning), never silently
    spec = importlib.util.spec_from_file_location("zz_sidecar_c5", ROOT / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    d2 = Database(tmp_path / "s.db")
    d2.migrate_attribution()
    runner = sidecar.SyncRunner(lambda fn: None)
    events = []
    runner._emit = lambda kind, payload: events.append((kind, payload))
    monkeypatch.setitem(sidecar.SyncRunner._FETCHERS, source, lambda *a, **k: [one(text)])
    monkeypatch.setattr(runner, "_analyze_pending", lambda *a, **k: 0)
    runner._sync_source(d2, None, source, "me_test", ["me_test"], 14)
    warnings = [p["message"] for k, p in events if k == "sync_warning"]
    assert any("without a game id Zugzwang could read" in w for w in warnings)


def test_a_readable_id_is_not_warned_about(db):
    res = store_fetched(db, "lichess", [one(li_pgn("https://lichess.org/AbCd1234"))])
    assert res.new == 1 and res.stored_without_id == 0


# ── tools/id_watch.py: fails visibly when an id stops parsing ────────────────────

def _archive(monkeypatch, games):
    def fake(url):
        return {"archives": ["https://api.chess.com/pub/player/someone/games/2026/11"]} if url.endswith("/archives") else {"games": games}
    monkeypatch.setattr(ps, "_http_get_json", fake)


def test_the_watch_passes_on_today_s_form(monkeypatch):
    _archive(monkeypatch, [{"rules": "chess", "url": f"https://www.chess.com/game/live/{N1}", "uuid": U1,
                            "pgn": cc_pgn(f"https://www.chess.com/game/live/{U1}")}])
    problems, read = id_watch.check_chesscom("someone")
    assert problems == [] and read["games"] == 1 and read["number from the JSON"] == 1


def test_the_watch_fails_when_the_json_loses_the_number(monkeypatch):
    _archive(monkeypatch, [{"rules": "chess", "url": f"https://www.chess.com/game/live/{U1}", "uuid": U1,
                            "pgn": cc_pgn(f"https://www.chess.com/game/live/{U1}")}])
    problems, _ = id_watch.check_chesscom("someone")
    assert any("no longer ends in a game number" in p for p in problems)
    assert not any(N1 in p or U1 in p for p in problems)            # the message names the form, not the game


def test_the_watch_fails_when_the_link_names_nothing(monkeypatch):
    _archive(monkeypatch, [{"rules": "chess", "url": f"https://www.chess.com/game/live/{N1}", "uuid": U1,
                            "pgn": cc_pgn("https://www.chess.com/g/zz")}])
    problems, _ = id_watch.check_chesscom("someone")
    assert any("Link names no id" in p for p in problems)


def test_the_watch_fails_when_nothing_was_read(monkeypatch):
    _archive(monkeypatch, [])
    problems, _ = id_watch.check_chesscom("someone")
    assert problems and "nothing was read" in problems[0]


def test_the_watch_fails_on_a_lichess_site_it_cannot_read(monkeypatch):
    monkeypatch.setattr(ps, "fetch_lichess_games", lambda *a, **k: [one(li_pgn("https://lichess.org/")),
                                                                     one(li_pgn("https://lichess.org/AbCd1234", sec=1))])
    problems, read = id_watch.check_lichess("someone")
    assert read == {"games": 2, "id read": 1} and len(problems) == 1
    assert "AbCd1234" not in problems[0]


def test_the_watch_names_no_lichess_game():
    assert id_watch._shape("https://lichess.org/AbCd1234/black") == "https://lichess.org/<8 chars>/black"
    assert id_watch._shape(f"https://www.chess.com/game/live/{U1}") == "https://www.chess.com/game/live/<uuid>"
    assert id_watch._shape(f"https://www.chess.com/game/live/{N1}?x=1") == "https://www.chess.com/game/live/<number>"
    assert id_watch._shape("https://lichess1.org/AbCd1234") == "https://lichess1.org/<8 chars>"     # an unknown host too
    assert id_watch._shape("AbCd1234") == "<8 chars>"


def test_a_lichess_player_view_id_is_read_as_the_game_s():
    from zugzwang.core.import_pgn import _external_id
    assert _external_id({"Site": "https://lichess.org/" + "AbCd1234" + "WxYz"}) == "AbCd1234"


@pytest.mark.parametrize("site, said", [("https://lichess.org/", True), ("https://lichess.org/AbCd1234", False)])
def test_an_import_says_when_it_stored_a_game_whose_id_it_could_not_read(tmp_path, monkeypatch, site, said):
    spec = importlib.util.spec_from_file_location("zz_sidecar_c5_import", ROOT / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    s = object.__new__(sidecar.Server)
    s._db = Database(tmp_path / "i.db")
    s._db_path = tmp_path / "i.db"
    s._openings = None
    s._coach = None
    s._facts_dirty = set()
    for name in ("_start_coach_refill", "_explorer_games_refresh", "_start_level_fill", "_refill_dirty_facts"):
        monkeypatch.setattr(s, name, lambda *a, **k: None, raising=False)
    res = s.rpc_import_pgn(pgn=li_pgn(site), usernames=["me_test"])
    assert res["count"] == 1
    noid = [i for i in res["issues"] if i.get("noId")]
    assert bool(noid) is said
    if said:
        assert noid[0]["imported"] is True and "could not read" in noid[0]["reason"]
        assert noid[0]["index"] == 1                    # the file's own 1-based position, as the parser's issues


def test_the_workflow_runs_daily_with_no_secret_and_no_handle_of_his():
    wf = (ROOT / ".github" / "workflows" / "id-watch.yml").read_text()
    assert "schedule:" in wf and "cron:" in wf and "tools/id_watch.py" in wf
    assert "secrets." not in wf
    src = (ROOT / "tools" / "id_watch.py").read_text()
    assert 'default="erik"' in src and 'default="thibault"' in src

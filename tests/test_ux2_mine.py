"""UX-2 C, "This is my game" (DESIGN.md "UX-2" C; ux2/mine): `games.mine` (schema v36), the name match on import, Review's
switch (`set_game_mine`), the unknown-side voice of a game that is not his, and every aggregate about him leaving it out:
Insights, the patterns card, Coach (its moments and Focus), Practice, Home's figures, Games' records. Constructed games only
(the test is published); no engine."""
from __future__ import annotations

import importlib.util
import re
import sqlite3
from pathlib import Path

import chess
import pytest

from zugzwang.core import games_list as GL
from zugzwang.core.database import SCHEMA_VERSION, Database
from zugzwang.core.db.model import MoveAnalysis

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("zugzwang_sidecar_main_ux2_mine", _REPO / "sidecar" / "main.py")
sidecar = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sidecar)

MOVES = ["e2e4", "e7e5", "a2a3", "b8c6"]
#: the voice test's game: 2...Qh4?? leaves the queen to the knight on f3 (ply 3 a blunder of Black's, Nc6 best), 3. Nxh4
QUEEN = ["e2e4", "e7e5", "g1f3", "d8h4", "f3h4"]


def _pgn(white: str, black: str, result: str = "1-0") -> str:
    return (f'[Event "Live Chess"]\n[Site "Chess.com"]\n[White "{white}"]\n[Black "{black}"]\n[Result "{result}"]\n'
            f'[TimeControl "300"]\n\n1. e4 e5 2. a3 Nc6 {result}\n')


def _game(db, *, white="me", black="them", colour="white", source="chesscom", ext="111", result="1-0", mine=True,
          queen=False):
    """A stored game of four plies with a complete standard run: ply 2 (a3, White's) a mistake, Nf3 best; with *queen*,
    `QUEEN`: ply 3 (Qh4, Black's) a blunder, Nc6 best, the knight takes the queen after it."""
    moves = QUEEN if queen else MOVES
    board = chess.Board()
    for mv in moves:
        board.push_uci(mv)
    pgn = _pgn(white, black, result).replace("1. e4 e5 2. a3 Nc6", chess.Board().variation_san(
        [chess.Move.from_uci(m) for m in moves]))
    gid = db.save_game(played_at=f"2026-12-0{ext[-1]}T10:00:00", player_color=colour, skill_level=0, result=result,
                       termination="resignation", move_count=len(moves), pgn=pgn,
                       final_fen=board.fen(), source=source, external_id=ext, mine=mine)
    run = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
    b = chess.Board()
    plies = []
    for i, mv in enumerate(moves):
        if queen:                       # the scores from the mover's side
            best = "b8c6" if i == 3 else mv
            pv = ["b8c6"] if i == 3 else [mv]
            before, after = {3: (-30, -950), 4: (950, 950)}.get(i, (30, 30))
            cls = "blunder" if i == 3 else "best"
        else:
            best = "g1f3" if i == 2 else mv
            pv = [best]
            before, after = (80, -60) if i == 2 else (30, 30)
            cls = "mistake" if i == 2 else "best"
        plies.append(MoveAnalysis(
            ply=i, fen_before=b.fen(), played_uci=mv, best_uci=best, pv_uci=" ".join(pv),
            score_before_cp=before, score_before_mate=None, score_after_cp=after,
            score_after_mate=None, second_best_uci=None, second_best_cp=None, second_best_mate=None,
            classification=cls, is_book=False,
            lines=[{"cp": before, "mate": None, "uci": pv, "san": []}]))
        b.push_uci(mv)
    db.complete_analysis_run(run, {}, white_accuracy=71.0, black_accuracy=88.0, plies=plies)
    return gid, run


@pytest.fixture
def server(tmp_path, monkeypatch):
    db = Database(tmp_path / "m.db")
    s = object.__new__(sidecar.Server)
    s._db = db
    s._db_path = tmp_path / "m.db"
    s._openings = None
    s._coach = None
    s.refreshed = []
    # the background refills the switch starts (threads, an engine) are recorded, not run
    for name in ("_start_coach_refill", "_explorer_games_refresh", "_start_level_fill", "_refill_dirty_facts"):
        monkeypatch.setattr(s, name, (lambda n: lambda *a, **k: s.refreshed.append(n))(name), raising=False)
    s._facts_dirty = set()
    yield s, db
    db.close()


# ── the migration (v36) ──────────────────────────────────────────────────────

def test_an_old_database_keeps_every_game_his(tmp_path):
    path = tmp_path / "old.db"
    db = Database(path)
    for ext in ("1", "2", "3"):
        db.save_game(played_at="2026-12-01T10:00:00", player_color="white", skill_level=0, result="1-0",
                     termination="resignation", move_count=4, pgn=_pgn("me", "them"), final_fen=chess.STARTING_FEN,
                     source="chesscom", external_id=ext)
    db.close()
    # the database as v35 left it: no `mine` column, the version stamped 35
    con = sqlite3.connect(path)
    con.execute("ALTER TABLE games DROP COLUMN mine")
    con.execute("UPDATE meta SET value = '35' WHERE key = 'schema_version'")
    con.commit()
    assert "mine" not in [r[1] for r in con.execute("PRAGMA table_info(games)")]
    con.close()
    db = Database(path)
    assert SCHEMA_VERSION >= 36                   # SYNC-FIX took v37
    assert db._conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == str(SCHEMA_VERSION)
    assert [r[0] for r in db._conn.execute("SELECT mine FROM games ORDER BY id")] == [1, 1, 1]
    assert all(g.mine == 1 for g in db.list_games())
    db.close()
    Database(path).close()                       # run again: additive, safe to re-run
    con = sqlite3.connect(path)
    assert [r[0] for r in con.execute("SELECT mine FROM games")] == [1, 1, 1]
    con.close()


def test_the_attribution_rebuild_keeps_mine(tmp_path):
    db = Database(tmp_path / "a.db")
    gid, _run = _game(db, mine=False)
    assert db.migrate_attribution() is True
    assert db.get_game(gid).mine == 0


def test_games_played_here_synced_and_with_friends_are_his(tmp_path):
    db = Database(tmp_path / "s.db")
    for src in ("local", "coach", "friends", "chesscom", "lichess"):
        db.save_game(played_at="2026-12-01T10:00:00", player_color="black", skill_level=0, result="0-1",
                     termination="resignation", move_count=4, pgn=_pgn("x", "y"), final_fen=chess.STARTING_FEN,
                     source=src)
    assert {g.source: g.mine for g in db.list_games()} == {s: 1 for s in ("local", "coach", "friends", "chesscom", "lichess")}


# ── the name match on import ─────────────────────────────────────────────────

def _import(s, pgn, **params):
    return s.rpc_import_pgn(pgn=pgn, **params)


def _stored(db, gid):
    g = db.get_game(gid)
    return g.mine, g.player_color


def test_the_name_match_is_without_case_and_either_header(server):
    s, db = server
    white = _import(s, _pgn("Solo", "Other"), usernames=["sOLO"])
    black = _import(s, _pgn("Other", "SOLO"), usernames=["solo"])
    assert _stored(db, white["gameId"]) == (1, "white") and white["mineCount"] == 1
    assert _stored(db, black["gameId"]) == (1, "black")


def test_no_match_or_no_linked_username_is_not_his(server):
    s, db = server
    other = _import(s, _pgn("Carlsen", "Nakamura"), usernames=["solo"])
    nobody = _import(s, _pgn("Carlsen", "Caruana"), usernames=[])
    assert _stored(db, other["gameId"])[0] == 0 and other["mineCount"] == 0
    assert _stored(db, nobody["gameId"])[0] == 0


def test_the_dialogs_switch_overrides_the_match(server):
    s, db = server
    # his game by name, the switch turned off: stored as someone else's
    off = _import(s, _pgn("Solo", "Other"), usernames=["solo"], mine=False)
    assert _stored(db, off["gameId"]) == (0, "white")
    # no name matched, the switch turned on: the side he chose
    on = _import(s, _pgn("Carlsen", "Nakamura"), usernames=["solo"], mine=True, side="black")
    assert _stored(db, on["gameId"]) == (1, "black")
    # on, no match and no side: refused with the question, nothing stored
    n = db._conn.execute("SELECT count(*) FROM games").fetchone()[0]
    with pytest.raises(RuntimeError, match="Choose which side was yours"):
        _import(s, _pgn("Carlsen", "Ding"), usernames=["solo"], mine=True)
    assert db._conn.execute("SELECT count(*) FROM games").fetchone()[0] == n


def test_a_file_of_several_games_is_set_per_game_by_its_match(server):
    s, db = server
    pgn = _pgn("Solo", "A") + "\n" + _pgn("B", "C") + "\n" + _pgn("D", "solo")
    out = _import(s, pgn, usernames=["Solo"])
    assert out["count"] == 3 and out["mineCount"] == 2
    assert [_stored(db, g)[0] for g in out["gameIds"]] == [1, 0, 1]


# ── Review's switch: the RPC round trip ─────────────────────────────────────

def test_the_switch_round_trip(server):
    s, db = server
    gid = _import(s, _pgn("Carlsen", "Nakamura"), usernames=["solo"])["gameId"]
    assert s.rpc_get_game(gid)["mine"] is False and s.rpc_get_game(gid)["playerColor"] is None
    # on: no name matches and the game was not played here: it asks which side was his
    assert s.rpc_set_game_mine(gid, True, usernames=["solo"]) == {"mine": False, "playerColor": None, "needsSide": True}
    assert db.get_game(gid).mine == 0
    # the side chosen
    assert s.rpc_set_game_mine(gid, True, side="black", usernames=["solo"]) == {"mine": True, "playerColor": "black"}
    got = s.rpc_get_game(gid)
    assert got["mine"] is True and got["playerColor"] == "black"
    assert {"_start_coach_refill", "_explorer_games_refresh", "_start_level_fill"} <= set(s.refreshed)
    # off: the side is kept (stored), the app reads none
    assert s.rpc_set_game_mine(gid, False) == {"mine": False, "playerColor": None}
    assert db.get_game(gid).player_color == "black" and s.rpc_get_game(gid)["playerColor"] is None
    # on by a name match
    gid2 = _import(s, _pgn("Solo", "X"), usernames=["solo"], mine=False)["gameId"]
    assert s.rpc_set_game_mine(gid2, True, usernames=["SOLO"]) == {"mine": True, "playerColor": "white"}
    # a game played here keeps its stored side when turned back on (its PGN says "You")
    gid3 = db.save_game(played_at="2026-12-01T10:00:00", player_color="black", skill_level=3, result="0-1",
                        termination="checkmate", move_count=4, pgn=_pgn("Stockfish", "You"), final_fen=chess.STARTING_FEN)
    s.rpc_set_game_mine(gid3, False)
    assert s.rpc_set_game_mine(gid3, True, usernames=["solo"]) == {"mine": True, "playerColor": "black"}


def test_the_switch_by_its_wire_name(server, monkeypatch):
    s, db = server
    gid, _run = _game(db)
    sent = []
    monkeypatch.setattr(sidecar, "_send", lambda obj: sent.append(obj), raising=False)
    from features import common
    monkeypatch.setattr(common, "_send", lambda obj: sent.append(obj), raising=False)
    s._handle_request({"id": 4, "method": "set_game_mine", "params": {"game_id": gid, "mine": False}})
    assert {"id": 4, "result": {"mine": False, "playerColor": None}} in sent


# ── off: the sides' names, never "you" ───────────────────────────────────────

_YOU = re.compile(r"\byou(r|rs|rself)?\b", re.IGNORECASE)


def _texts(s, gid, plies: int = len(QUEEN)) -> str:
    """Everything Review says about the game: each ply's card, its effects line, the rule sentences, claims and
    descriptions, and the report."""
    out = []
    for ply in range(plies):
        e = s.rpc_explain_move(gid, ply)
        card = e.get("card") or {}
        out += [card.get("sentence") or "", card.get("grey") or "", e.get("effects_line") or ""]
        out += list(e.get("sentences") or []) + [c["text"] for c in e.get("claims") or []]
        out += [d["text"] for d in e.get("descriptions") or []]
    out += list(_strings(s.rpc_game_report(gid)))
    return "\n".join(out)


def _strings(v):
    """Every string value in a JSON-shaped answer (its keys are not words said)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from _strings(x)


def test_off_the_cards_and_the_report_speak_in_the_sides_names(server):
    s, db = server
    gid, _run = _game(db, queen=True)
    mine_text = _texts(s, gid)
    card = s.rpc_explain_move(gid, 3)["card"]["sentence"]
    assert card == "Black allows you to win a queen: 3.Nxh4."   # his game: the card speaks to him
    assert s.rpc_explain_move(gid, 2)["effects_line"] == "develops your knight"
    s.rpc_set_game_mine(gid, False)
    off_text = _texts(s, gid)
    assert not _YOU.search(off_text), _YOU.findall(off_text)
    assert s.rpc_explain_move(gid, 3)["card"]["sentence"] == "Black allows White to win a queen: 3.Nxh4."
    assert s.rpc_explain_move(gid, 2)["effects_line"] == "develops White's knight"
    report = s.rpc_game_report(gid)
    assert report.get("patterns") is None
    s.rpc_set_game_mine(gid, True, usernames=["me"])
    assert _texts(s, gid) == mine_text                           # on again: as before


# ── off: out of every aggregate about him ────────────────────────────────────

def _two(db):
    """One game of his and one turned off, both chesscom, both analysed, both won by White (his side)."""
    a, ra = _game(db, ext="1")
    b, rb = _game(db, ext="2")
    return (a, ra), (b, rb)


def test_off_is_out_of_insights_and_the_patterns(server):
    s, db = server
    (_a, ra), (b, rb) = _two(db)
    cv = {r: db._conn.execute("SELECT classifier_version FROM analysis_runs WHERE id = ?", (r,)).fetchone()[0] for r in (ra, rb)}
    db.save_pattern_facts([(ra, 1, cv[ra], 1, "{}"), (rb, 1, cv[rb], 1, "{}")])
    before = (db.insights_overview(), len(db.insights_pattern_facts(None, 1, rule_version=1)),
              db.insights_result_breakdown() if hasattr(db, "insights_result_breakdown") else None)
    s.rpc_set_game_mine(b, False)
    after = (db.insights_overview(), len(db.insights_pattern_facts(None, 1, rule_version=1)))
    assert before[0]["total"] - after[0]["total"] == 1 and before[0]["analyzed"] - after[0]["analyzed"] == 1
    assert before[1] - after[1] == 1


def test_off_is_out_of_the_coach_focus_and_practice(server):
    s, db = server
    (a, ra), (b, rb) = _two(db)
    assert sorted(db.runs_without_coach_moments(1, 1, inputs=False)) == sorted([ra, rb])
    db.save_coach_moments([(ra, 1, 1, "[]"), (rb, 1, 1, "[]")])
    for gid, run in ((a, ra), (b, rb)):
        db._conn.execute("INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply,"
                         " created_at) VALUES ('game', 'threat', 'fork', 'threat:fork', ?, 'g1f3', ?, ?, 2, '2026-12-01')",
                         (chess.STARTING_FEN, gid, str(gid)))
    db._conn.commit()
    before = (len(db.coach_rows(1, 1)), len(db.practice_items()))
    s.rpc_set_game_mine(b, False)
    assert db.runs_without_coach_moments(1, 1, inputs=False) == []      # its moments are not computed while off
    after = (len(db.coach_rows(1, 1)), len(db.practice_items()))
    assert (before[0] - after[0], before[1] - after[1]) == (1, 1)
    assert [r[0] for r in db.coach_rows(1, 1)] == [a]
    # hidden, not deleted: its item and its moments are there, and back when it is his again
    assert len(db.practice_items(retired=True)) == 2
    assert db.coach_moments_for_run(rb, 1, 1) == "[]"
    s.rpc_set_game_mine(b, True, usernames=["me"])
    assert (len(db.coach_rows(1, 1)), len(db.practice_items())) == before


def test_off_is_out_of_homes_figures(server, monkeypatch):
    # these counts are below WEB-1 E's minimum (FIGURE_MIN_GAMES); the definitions are what this test reads
    monkeypatch.setattr("zugzwang.core.home_summary.FIGURE_MIN_GAMES", 1)
    s, db = server
    (_a, _ra), (b, _rb) = _two(db)
    before = s.rpc_home_summary(now="2026-12-09T12:00:00+00:00")
    s.rpc_set_game_mine(b, False)
    after = s.rpc_home_summary(now="2026-12-09T12:00:00+00:00")
    assert before["games"] - after["games"] == 1 and before["analysed"] - after["analysed"] == 1
    assert b in [g["id"] for g in before["recent"]] and b not in [g["id"] for g in after["recent"]]
    assert before["winRate"] == after["winRate"] == 100      # both won as White: one fewer, the same rate


def test_off_stays_in_games_marked_not_his(server):
    s, db = server
    (a, _ra), (b, _rb) = _two(db)
    s.rpc_set_game_mine(b, False)
    page = s.rpc_games_page()
    rows = {g["id"]: g for g in page["games"]}
    assert page["total"] == 2                                  # it stays in Games
    assert rows[b]["mine"] is False and rows[b]["playerColor"] is None and rows[b]["outcome"] is None
    assert rows[a]["mine"] is True and rows[a]["outcome"] == "win"
    month = page["months"][0]
    assert (month["games"], month["won"]) == (2, 1)            # its result is not one of his
    assert [g["id"] for g in s.rpc_games_page(color="white")["games"]] == [a]


def test_the_insights_cache_key_moves_with_the_switch(server):
    from zugzwang.core import insights_cache as IC
    s, db = server
    (_a, _ra), (b, _rb) = _two(db)
    fp = IC.fingerprint(db)
    s.rpc_set_game_mine(b, False)
    assert IC.fingerprint(db) != fp


# ── checker round 1 (UX-2 C): the counts the first build missed ──────────────

def test_the_repertoires_cache_key_moves_with_the_switch(server):
    """Openings' repertoire reads Your games once per database state (`_rp_games_sig`): turning a game off or on is a
    new state, so its per-opening counts leave out (or take back) the game."""
    from datetime import date
    s, db = server
    (_a, _ra), (b, _rb) = _two(db)
    day = date(2026, 12, 9)
    sig = s._rp_games_sig(day)
    s.rpc_set_game_mine(b, False)
    off = s._rp_games_sig(day)
    assert off != sig
    s.rpc_set_game_mine(b, True, usernames=["me"])
    assert s._rp_games_sig(day) == sig


def test_off_is_out_of_spars_strength(server):
    """Spar's and Humanlike's strength by results (`opponent_scores`, ST.plan) leave out a game turned off."""
    s, db = server
    (a, _ra), (b, _rb) = _two(db)
    for gid, score in ((a, 1.0), (b, 0.0)):
        db.save_opponent_game(game_id=gid, opponent="coach", engine="stockfish", model=None, label=None, target=None,
                              shown=None, option=None, aim=None, speed=None, score=score, moments=[], reason=None)
    assert db.opponent_scores("coach") == [1.0, 0.0]
    s.rpc_set_game_mine(b, False)
    assert db.opponent_scores("coach") == [1.0]
    s.rpc_set_game_mine(b, True, usernames=["me"])
    assert db.opponent_scores("coach") == [1.0, 0.0]


def test_off_is_out_of_practices_figures(server):
    """Practice's panel ("weekAttempts", "rightWeek", the minutes from the median time) leaves out the attempts on the
    items of a game turned off, as it leaves out the items; they come back with it."""
    from datetime import datetime, timezone
    s, db = server
    (a, _ra), (b, _rb) = _two(db)
    ids = {}
    for gid in (a, b):
        cur = db._conn.execute("INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key,"
                               " ply, created_at) VALUES ('game', 'threat', 'fork', 'threat:fork', ?, 'g1f3', ?, ?, 2,"
                               " '2026-12-01')", (chess.STARTING_FEN, gid, str(gid)))
        ids[gid] = cur.lastrowid
    db._conn.commit()
    now = datetime.now(timezone.utc).isoformat()
    # his game's attempt right in 4 s; the other game's wrong in 60 s
    for gid, correct, ms in ((a, True, 4000), (b, False, 60000)):
        db.add_practice_attempt(item_id=ids[gid], kind="threat", source="game", at=now, answer_uci="g1f3",
                                correct=correct, time_ms=ms, hint=False, revealed=False, loss=None, session=None)
    before = s.rpc_practice_status()
    assert (before["weekAttempts"], before["rightWeek"], before["items"]) == (2, 0.5, 2)
    s.rpc_set_game_mine(b, False)
    after = s.rpc_practice_status()
    assert (after["weekAttempts"], after["rightWeek"], after["items"]) == (1, 1.0, 1)
    assert [r["item_id"] for r in db.practice_attempt_rows()] == [ids[a]]
    assert len(db._conn.execute("SELECT * FROM practice_attempts").fetchall()) == 2     # hidden, not deleted
    s.rpc_set_game_mine(b, True, usernames=["me"])
    assert s.rpc_practice_status()["weekAttempts"] == 2

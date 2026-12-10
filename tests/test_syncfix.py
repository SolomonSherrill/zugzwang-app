"""SYNC-FIX (APPROVED 2026-12-10; BETA.md "SYNC-FIX"): Chess.com's game links changed from `…/game/live/<number>` to
`…/game/live/<UUID>` and the old sync stored every game again. These tests use made-up ids only (the public scan's reviewed numbers,
and UUIDs no game has).

Covered: both Link forms and the archive JSON's fields; sync storing nothing twice (by id, by UUID, by content), the copy guard; file
import of a new-format PGN; the repair (copies removed with what hangs off them, hand-made things moved, real new games kept and given
their UUID, idempotent, a clean database not written, no backup when there is nothing to do); Practice items re-keyed when a game gets its
numeric id.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

import zugzwang.config as C
from zugzwang.core import game_identity as gi
from zugzwang.core import platform_sync as ps
from zugzwang.core import sync_repair
from zugzwang.core.database import Database
from zugzwang.core.import_pgn import _external_id, _external_uuid, parse_pgn_games
from zugzwang.core.sync_store import store_fetched

N1, N2, N3 = "900000000001", "900000000032", "900000000041"
U1 = "00000000-aaaa-11f1-8000-aaaaaaaa0001"
U2 = "00000000-aaaa-11f1-8000-aaaaaaaa0032"
U3 = "00000000-aaaa-11f1-8000-aaaaaaaa0041"
U9 = "00000000-aaaa-11f1-8000-aaaaaaaa0099"

MOVES = ["1. e4 e5 2. Nf3 Nc6 1-0", "1. d4 d5 2. c4 e6 0-1", "1. c4 e5 2. Nc3 Nf6 1/2-1/2", "1. Nf3 d5 2. g3 c5 1-0"]


def pgn(link: str, *, day: int = 1, sec: int = 0, moves: str = MOVES[0], white="me_test", black="opp_test") -> str:
    res = moves.rsplit(" ", 1)[1]
    return (f'[Event "Live Chess"]\n[Site "Chess.com"]\n[Date "2026.11.{day:02d}"]\n[White "{white}"]\n[Black "{black}"]\n'
            f'[Result "{res}"]\n[UTCDate "2026.11.{day:02d}"]\n[UTCTime "10:00:{sec:02d}"]\n[Link "{link}"]\n\n{moves}\n')


def live(x: str) -> str:
    return f"https://www.chess.com/game/live/{x}"


def parsed(text: str):
    (g,) = list(parse_pgn_games(text, usernames=["me_test"], keep_comments=True))
    return g


def as_synced(text: str, number: str | None, uuid: str | None):
    """A game as fetch_chesscom_games returns it: the JSON's ids over the PGN's."""
    g = parsed(text)
    g.external_id = number or g.external_id
    g.external_uuid = uuid or g.external_uuid
    return g


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "z.db")
    d.migrate_attribution()
    return d


def store_old(db, text, ext, source="chesscom"):
    """A game as the old sync stored it (numeric id from a numeric Link, or None from a UUID Link)."""
    g = parsed(text)
    return db.save_game(played_at=g.played_at, player_color=g.player_color, skill_level=0, result=g.result,
                        termination=g.termination, move_count=g.move_count, pgn=g.pgn, final_fen=g.final_fen,
                        source=source, external_id=ext)


def count(db, sql="SELECT COUNT(*) FROM games"):
    return db._conn.execute(sql).fetchone()[0]


# ── reading the id: both Link forms, the JSON ────────────────────────────────────

def test_a_numeric_link_gives_the_number_and_no_uuid():
    h = {"Site": "Chess.com", "Link": live(N1)}
    assert _external_id(h) == N1 and _external_uuid(h) is None


def test_a_uuid_link_gives_the_uuid_and_no_number():
    h = {"Site": "Chess.com", "Link": live(U1)}
    assert _external_id(h) is None
    assert _external_uuid(h) == U1


def test_the_uuid_is_read_in_lower_case_and_only_from_chess_com():
    assert _external_uuid({"Link": live(U1.upper())}) == U1
    assert _external_uuid({"Site": f"https://example.org/{U1}"}) is None


def test_the_archive_json_gives_both_ids():
    assert gi.chesscom_ids_from_json({"url": live(N1), "uuid": U1}) == (N1, U1)
    assert gi.chesscom_ids_from_json({"url": f"https://www.chess.com/game/daily/{N2}", "uuid": U2}) == (N2, U2)
    assert gi.chesscom_ids_from_json({"url": live(U1)}) == (None, U1) or gi.chesscom_ids_from_json({"url": live(U1)})[0] is None


def test_fetch_takes_the_ids_from_the_json_when_the_link_has_only_the_uuid(monkeypatch):
    archive = {"games": [{"rules": "chess", "url": live(N1), "uuid": U1, "rated": True, "pgn": pgn(live(U1))}]}

    def fake_json(url):
        return {"archives": ["https://api.chess.com/pub/player/me_test/games/2026/11"]} if url.endswith("/archives") else archive
    monkeypatch.setattr(ps, "_http_get_json", fake_json)
    (g,) = ps.fetch_chesscom_games("me_test")
    assert (g.external_id, g.external_uuid) == (N1, U1)


def test_fetch_falls_back_to_the_pgn_when_the_json_names_nothing(monkeypatch):
    archive = {"games": [{"rules": "chess", "rated": False, "pgn": pgn(live(N2))}]}
    monkeypatch.setattr(ps, "_http_get_json", lambda url: {"archives": ["a"]} if url.endswith("/archives") else archive)
    (g,) = ps.fetch_chesscom_games("me_test")
    assert (g.external_id, g.external_uuid) == (N2, None)


# ── sync: nothing stored twice ──────────────────────────────────────────────────

def test_a_game_stored_by_number_is_not_stored_again_when_it_comes_back_with_a_uuid_link(db):
    gid = store_old(db, pgn(live(N1)), N1)
    res = store_fetched(db, "chesscom", [as_synced(pgn(live(U1)), N1, U1)])
    assert (res.new, res.known_by_id, res.ids_filled) == (0, 1, 1)
    assert count(db) == 1
    assert db.get_game(gid).external_uuid == U1


def test_a_game_known_only_by_uuid_is_given_its_number(db):
    gid = db.save_game(played_at="2026-11-01T10:00:00+00:00", player_color="white", skill_level=0, result="1-0",
                       termination="", move_count=4, pgn=pgn(live(U1)), final_fen="x", source="chesscom", external_uuid=U1)
    res = store_fetched(db, "chesscom", [as_synced(pgn(live(U1)), N1, U1)])
    assert res.new == 0 and db.get_game(gid).external_id == N1


def test_a_game_whose_id_cannot_be_read_but_whose_content_is_stored_is_never_stored(db):
    store_old(db, pgn(live(N1)), N1)
    unread = as_synced(pgn("https://www.chess.com/game/live/a-form-nobody-reads"), None, None)
    res = store_fetched(db, "chesscom", [unread])
    assert (res.new, res.known_by_content, res.stopped) == (0, 1, None)
    assert count(db) == 1


def test_same_time_and_position_but_other_moves_is_a_different_game(db):
    # the content key is only where to look; the moves decide
    store_old(db, pgn(live(N1), moves="1. e4 e5 2. Nf3 Nc6 1-0"), N1)
    other = as_synced(pgn(live(U2), moves="1. Nf3 Nc6 2. e4 e5 1-0"), N2, U2)
    assert parsed(other.pgn).final_fen == other.final_fen
    res = store_fetched(db, "chesscom", [other])
    assert res.new == 1


def test_real_new_games_are_stored_once_with_both_ids(db):
    store_old(db, pgn(live(N1)), N1)
    fresh = as_synced(pgn(live(U2), day=2, moves=MOVES[1]), N2, U2)
    res = store_fetched(db, "chesscom", [as_synced(pgn(live(U1)), N1, U1), fresh, fresh])
    assert res.new == 1 and count(db) == 2
    g = db.get_game(res.stored_ids[0])
    assert (g.external_id, g.external_uuid) == (N2, U2)


def _library(db, n):
    """n stored games with numeric ids (made-up, built at run time)."""
    out = []
    for i in range(n):
        number = str(9 * 10 ** 11 + 500 + i)
        text = pgn(live(number), day=1 + i // 50, sec=i % 50, moves=MOVES[i % len(MOVES)])
        store_old(db, text, number)
        out.append(text)
    return out


def test_the_guard_stops_a_sync_whose_new_games_are_mostly_stored_ones(db):
    texts = _library(db, 12)
    sent = [as_synced(t.replace("game/live/9", "game/live/x9"), None, None) for t in texts]   # ids nobody reads
    sent.append(as_synced(pgn(live(U9), day=20, moves=MOVES[1]), None, U9))                   # one real new game
    res = store_fetched(db, "chesscom", sent)
    assert res.stopped is not None and "Sync stopped" in res.stopped and "Chess.com" in res.stopped
    assert res.new == 0 and count(db) == 12                                                   # nothing added, not even the new one


def test_the_guard_does_not_stop_a_few_content_matches(db):
    texts = _library(db, 3)
    sent = [as_synced(t.replace("game/live/9", "game/live/x9"), None, None) for t in texts]
    sent.append(as_synced(pgn(live(U9), day=20, moves=MOVES[1]), None, U9))
    res = store_fetched(db, "chesscom", sent)
    assert res.stopped is None and res.new == 1 and res.known_by_content == 3 and count(db) == 4


def test_the_guard_threshold():
    assert gi.copy_guard(C.SYNC_COPY_GUARD_MIN, C.SYNC_COPY_GUARD_MIN)
    assert not gi.copy_guard(C.SYNC_COPY_GUARD_MIN - 1, C.SYNC_COPY_GUARD_MIN - 1)
    assert not gi.copy_guard(C.SYNC_COPY_GUARD_MIN, 2 * C.SYNC_COPY_GUARD_MIN)          # half is not "mostly"
    assert not gi.copy_guard(0, 0)


def test_a_uuid_is_unique_per_source(db):
    db.save_game(played_at="2026-11-01", player_color="white", skill_level=0, result="1-0", termination="", move_count=4,
                 pgn="x", final_fen="x", source="chesscom", external_uuid=U3)
    with pytest.raises(sqlite3.IntegrityError):
        db.save_game(played_at="2026-11-02", player_color="white", skill_level=0, result="1-0", termination="", move_count=4,
                     pgn="y", final_fen="y", source="chesscom", external_uuid=U3)


def test_the_sidecar_sync_says_the_guard_s_words(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("zz_sidecar_syncfix", Path(__file__).resolve().parents[1] / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    db = Database(tmp_path / "s.db")
    db.migrate_attribution()
    texts = _library(db, 12)
    sent = [as_synced(t.replace("game/live/9", "game/live/x9"), None, None) for t in texts]
    events = []
    runner = sidecar.SyncRunner(lambda fn: None)
    runner._emit = lambda kind, payload: events.append((kind, payload))
    monkeypatch.setitem(sidecar.SyncRunner._FETCHERS, "chesscom", lambda *a, **k: sent)
    with pytest.raises(ps.SyncError, match="Sync stopped"):
        runner._sync_source(db, None, "chesscom", "me_test", ["me_test"], 14)
    assert count(db) == 12


# ── file import ──────────────────────────────────────────────────────────────────

def test_known_games_match_a_new_format_file_of_a_synced_game(db):
    store_old(db, pgn(live(N1)), N1)
    db.fill_game_ids(1, external_uuid=U1)
    g = parsed(pgn(live(U1)))
    known = db.known_games()
    assert known.match_ids(g.external_id, g.external_uuid) == 1


def test_a_platform_pgn_is_compared_by_content_and_a_bare_one_is_not():
    assert gi.names_a_platform(pgn(live(U1)))
    assert gi.names_a_platform('[Site "https://lichess.org/AbCd1234"]\n\n1. e4 *')
    assert not gi.names_a_platform('[White "a"]\n[Black "b"]\n\n1. e4 *')


# ── the repair ───────────────────────────────────────────────────────────────────

def _incident(db):
    """Two originals (numeric ids), a copy of each from the old sync (UUID Link, no id), a real new game stored twice, and things
    hanging off the copies: a run, a Practice item with an attempt, a line check, "This is my game" off."""
    o1 = store_old(db, pgn(live(N1), day=1), N1)
    o2 = store_old(db, pgn(live(N2), day=2, moves=MOVES[1]), N2)
    c1 = store_old(db, pgn(live(U1), day=1, white="renamed_opp"), None)       # an opponent renamed since: still a copy
    c2 = store_old(db, pgn(live(U2), day=2, moves=MOVES[1]), None)
    n1 = store_old(db, pgn(live(U3), day=3, moves=MOVES[2]), None)
    n2 = store_old(db, pgn(live(U3), day=3, moves=MOVES[2]), None)
    con = db._conn
    run = con.execute("INSERT INTO analysis_runs (game_id, engine_name, depth, created_at, payload_json, completed_at)"
                      " VALUES (?, 'Stockfish', 14, 'now', '{}', 'now')", (c2,)).lastrowid
    con.execute("INSERT INTO move_analyses (run_id, ply, fen_before, played_uci, best_uci, pv_uci, classification, is_book)"
                " VALUES (?, 0, 'f', 'e2e4', 'e2e4', '', 'best', 0)", (run,))
    item = con.execute("INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply, created_at)"
                       " VALUES ('game', 'find', 'fork', 'chance:fork', 'f', 'e2e4', ?, ?, 5, 'now')", (c1, f"local-{c1}")).lastrowid
    con.execute("INSERT INTO practice_attempts (item_id, kind, source, at, answer_uci, correct) VALUES (?, 'find', 'game', 'now', 'e2e4', 1)",
                (item,))
    con.execute("INSERT INTO line_checks (at, screen, game_id, ply, start_fen, moves, expect) VALUES ('now', 'review', ?, 3, 'f', '[]', 'unsure')",
                (c1,))
    con.execute("UPDATE games SET mine = 0 WHERE id = ?", (c2,))
    con.commit()
    return dict(o1=o1, o2=o2, c1=c1, c2=c2, n1=n1, n2=n2, run=run, item=item)


def test_the_plan_sorts_copies_new_games_and_nothing_ambiguous(db):
    ids = _incident(db)
    p = sync_repair.plan(db._conn)
    pairs = {(c["copy"], c["target"]) for c in p["copies"]}
    assert pairs == {(ids["c1"], ids["o1"]), (ids["c2"], ids["o2"]), (ids["n2"], ids["n1"])}
    assert [n["id"] for n in p["new"]] == [ids["n1"]] and p["new"][0]["uuid"] == U3
    assert p["ambiguous"] == []


def test_the_repair_removes_copies_and_moves_what_was_made_by_hand(db, tmp_path):
    ids = _incident(db)
    rec = sync_repair.run_at_start(db, tmp_path / "z.db")
    con = db._conn
    left = {r[0] for r in con.execute("SELECT id FROM games")}
    assert left == {ids["o1"], ids["o2"], ids["n1"]}
    # the copy's run moved to its original, which had none
    assert con.execute("SELECT game_id FROM analysis_runs WHERE id = ?", (ids["run"],)).fetchone()[0] == ids["o2"]
    # the practised item, its attempt and the line check now belong to the original
    assert tuple(con.execute("SELECT game_id, game_key FROM practice_items WHERE id = ?", (ids["item"],)).fetchone()) == (ids["o1"], N1)
    assert count(db, "SELECT COUNT(*) FROM practice_attempts") == 1
    assert con.execute("SELECT game_id FROM line_checks").fetchone()[0] == ids["o1"]
    assert db.get_game(ids["o2"]).mine == 0
    # ids recorded
    assert db.get_game(ids["o1"]).external_uuid == U1 and db.get_game(ids["n1"]).external_uuid == U3
    assert rec["copies"] == 3 and rec["real new games"] == 1
    assert (tmp_path / "backups").is_dir() and any("app-repair" in p.name for p in (tmp_path / "backups").iterdir())
    assert json.loads(con.execute("SELECT value FROM meta WHERE key = ?", (sync_repair.META_KEY,)).fetchone()[0])["copies"] == 3
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []


def test_the_repair_is_idempotent(db, tmp_path):
    _incident(db)
    sync_repair.run_at_start(db, tmp_path / "z.db")
    before = sync_repair.table_counts(db._conn)
    assert sync_repair.run_at_start(db, tmp_path / "z.db") is None
    assert sync_repair.table_counts(db._conn) == before
    assert len(list((tmp_path / "backups").iterdir())) == 1


def test_a_database_never_affected_is_not_written_and_not_backed_up(db, tmp_path):
    store_old(db, pgn(live(N1)), N1)
    store_old(db, pgn(live(N2), day=2, moves=MOVES[1]), N2)
    before = sync_repair.table_counts(db._conn)
    assert sync_repair.run_at_start(db, tmp_path / "z.db") is None
    assert sync_repair.table_counts(db._conn) == before
    assert not (tmp_path / "backups").exists()


def test_the_plan_reads_a_database_before_v37_read_only(tmp_path):
    path = tmp_path / "old.db"
    d = Database(path)
    d.migrate_attribution()
    store_old(d, pgn(live(N1)), N1)
    store_old(d, pgn(live(U1)), None)
    d._conn.execute("DROP INDEX idx_games_external_uuid")
    d._conn.execute("ALTER TABLE games DROP COLUMN external_uuid")
    d._conn.commit()
    d.close()
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    p = sync_repair.plan(con)
    assert p["has_uuid_column"] is False and len(p["copies"]) == 1


def test_after_the_repair_a_sync_adds_no_copy(db, tmp_path):
    ids = _incident(db)
    sync_repair.run_at_start(db, tmp_path / "z.db")
    sent = [as_synced(pgn(live(U1), day=1), N1, U1), as_synced(pgn(live(U2), day=2, moves=MOVES[1]), N2, U2),
            as_synced(pgn(live(U3), day=3, moves=MOVES[2]), N3, U3)]
    for _ in range(2):
        res = store_fetched(db, "chesscom", sent)
        assert res.new == 0
    assert count(db) == 3
    assert db.get_game(ids["n1"]).external_id == N3


def test_a_number_given_later_moves_the_game_s_practice_items_to_it(db):
    gid = db.save_game(played_at="2026-11-01", player_color="white", skill_level=0, result="1-0", termination="", move_count=4,
                       pgn=pgn(live(U1)), final_fen="x", source="chesscom", external_uuid=U1)
    db._conn.execute("INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply, created_at)"
                     " VALUES ('game', 'find', 'fork', 'chance:fork', 'f', 'e2e4', ?, ?, 5, 'now')", (gid, f"local-{gid}"))
    db._conn.commit()
    db.fill_game_ids(gid, external_id=N1)
    assert db._conn.execute("SELECT game_key FROM practice_items").fetchone()[0] == N1


def test_a_new_game_with_no_uuid_to_give_is_not_work_and_nothing_is_written(db, tmp_path):
    store_old(db, pgn(live(N1)), N1)
    store_old(db, pgn("https://www.chess.com/game/live/not-an-id", day=5, moves=MOVES[3]), None)   # no number, no UUID
    p = sync_repair.plan(db._conn)
    assert p["new"] == [] and len(p["unidentified"]) == 1
    assert sync_repair.run_at_start(db, tmp_path / "z.db") is None
    assert not (tmp_path / "backups").exists()


def test_a_failed_repair_rolls_back_removes_its_backup_and_is_not_retried_at_start(db, tmp_path, monkeypatch):
    _incident(db)
    before = sync_repair.table_counts(db._conn)

    def boom(con, p):
        con.execute("BEGIN")
        con.execute("DELETE FROM games WHERE id = 1")
        con.execute("ROLLBACK")
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(sync_repair, "apply", boom)
    with pytest.raises(RuntimeError):
        sync_repair.run_at_start(db, tmp_path / "z.db")
    assert sync_repair.table_counts(db._conn) == before
    assert list((tmp_path / "backups").iterdir()) == []
    assert sync_repair.run_at_start(db, tmp_path / "z.db") is None          # not tried again at start
    monkeypatch.undo()
    assert sync_repair.run_at_start(db, tmp_path / "z.db", force=True)["copies"] == 3
    assert db._conn.execute("SELECT 1 FROM meta WHERE key = ?", (sync_repair.FAILED_KEY,)).fetchone() is None


def _item(db, gid, key, attempts):
    iid = db._conn.execute("INSERT INTO practice_items (source, kind, theme, grp, fen, answer_uci, game_id, game_key, ply, created_at)"
                           " VALUES ('game', 'find', 'fork', 'chance:fork', 'f', 'e2e4', ?, ?, 5, 'now')", (gid, key)).lastrowid
    for _ in range(attempts):
        db._conn.execute("INSERT INTO practice_attempts (item_id, kind, source, at, answer_uci, correct)"
                         " VALUES (?, 'find', 'game', 'now', 'e2e4', 1)", (iid,))
    db._conn.commit()
    return iid


@pytest.mark.parametrize("old_tries, new_tries, kept_live", [(0, 0, "new"), (1, 0, "old"), (1, 1, "both")])
def test_rekeying_keeps_every_practised_item(db, old_tries, new_tries, kept_live):
    gid = db.save_game(played_at="2026-11-01", player_color="white", skill_level=0, result="1-0", termination="", move_count=4,
                       pgn=pgn(live(U1)), final_fen="x", source="chesscom", external_uuid=U1)
    old = _item(db, gid, f"local-{gid}", old_tries)
    new = _item(db, gid, N1, new_tries)
    db.fill_game_ids(gid, external_id=N1)
    live_ids = {r[0] for r in db._conn.execute("SELECT id FROM practice_items WHERE retired_at IS NULL")}
    every = {r[0] for r in db._conn.execute("SELECT id FROM practice_items")}
    assert count(db, "SELECT COUNT(*) FROM practice_attempts") == old_tries + new_tries
    if kept_live == "new":
        assert live_ids == every == {new}
    elif kept_live == "old":
        assert live_ids == every == {old}
    else:
        assert live_ids == {new} and every == {old, new}

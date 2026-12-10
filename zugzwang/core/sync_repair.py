"""SYNC-FIX C2 (APPROVED 2026-12-10; BETA.md "SYNC-FIX" S6): remove the copies the old sync made of Chess.com games, once, the same
code for every database (the owner's dev database, a beta.35 or beta.36 tester's).

What happened: Chess.com's PGN `Link` became `…/game/live/<UUID>`; the old sync read no id from it and stored each game again with
`external_id` NULL (review/scratch/syncfix/b2_incident.out: 4,101 such rows on the owner's copy, 4,080 copies, 21 real new games).

A **candidate** is a Chess.com game with no numeric id and no UUID recorded (`external_id` NULL, `external_uuid` NULL or absent: a game the
old sync stored from a UUID link). Each is sorted:

* **a copy**: exactly one *anchor* (a Chess.com or imported game with an id) has its content: the same start time, final position, plies
  and moves (`game_identity`); the anchor is its original;
* **a real new game**: no anchor has its content. Candidates with the same content and UUID are one game stored more than once: the
  one with a complete run (else the oldest) is kept, the others are its copies;
* **ambiguous**: several anchors share its content, or its group's UUIDs differ. Left exactly as it is, and reported;
* **unidentified**: a real new game with no UUID in its PGN, or whose UUID another game holds: nothing to give it; left as it is, reported,
  and never counted as work (so a start with only these writes nothing).

`apply` then, in one transaction, for each copy and its original (the *target*): moves what was made by hand to the target (line checks,
Practice items and their attempts, "This is my game" turned off, engine failures, an opponent record) and the copy's runs when the target
has no complete run of its own (the same moves, so the same analysis); deletes the copy (its runs, move rows, Maia rows, coach moments,
pattern facts and timeline rows cascade); records the copy's UUID on the target; and records each real new game's UUID. Practice items
with no attempts that the target already has (same ply and kind) go with the copy: the coach made them, and makes the target's.

Idempotent: after it, no candidate is a copy (copies are gone, kept games carry their UUID). A database with no candidate is not written
at all. At start (`run_at_start`) it backs the database up first (`relabel.backup_database`, tag `app-repair`, never pruned by the app),
writes its map (copy's db id → kept db id) beside the database so a flag made on a copy can be traced, and records itself in `meta`.
"""
from __future__ import annotations

import io
import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import chess.pgn

from zugzwang.core.game_identity import chesscom_uuid, content_key, mainline_uci

logger = logging.getLogger(__name__)

META_KEY = "sync_repair_chesscom"
TAG = "app-repair"

#: the tables counted before and after (every table a game or a run reaches)
COUNTED = ("games", "analysis_runs", "move_analyses", "pattern_facts", "coach_moments", "maia_runs", "maia_moves", "timeline_runs",
           "timeline_ideas", "timeline_events", "practice_items", "practice_attempts", "line_checks", "engine_failures",
           "opponent_games")


def _has_col(con, table: str, col: str) -> bool:
    return any(r[1] == col for r in con.execute(f"PRAGMA table_info({table})").fetchall())


def _has_table(con, table: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _uuid_of(pgn: str) -> str | None:
    headers = chess.pgn.read_headers(io.StringIO(pgn or ""))
    if headers is None:
        return None
    for key in ("Link", "Site"):
        u = chesscom_uuid(headers.get(key, ""))
        if u:
            return u
    return None


def table_counts(con) -> dict[str, int]:
    return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COUNTED if _has_table(con, t)}


def plan(con) -> dict:
    """Read only. The copies, the real new games and the ambiguous ones, with what hangs off the copies. Works on a database before v37
    (no `external_uuid`: his live one, opened read only for the dry run)."""
    has_uuid = _has_col(con, "games", "external_uuid")
    extra = " AND external_uuid IS NULL" if has_uuid else ""
    cands = con.execute(
        "SELECT id, played_at, final_fen, move_count, pgn FROM games WHERE source = 'chesscom' AND external_id IS NULL" + extra
        + " ORDER BY id").fetchall()
    out = {"candidates": len(cands), "copies": [], "new": [], "ambiguous": [], "unidentified": [], "has_uuid_column": has_uuid}
    if not cands:
        return out
    anchor_sql = ("SELECT id, played_at, final_fen, move_count FROM games WHERE source IN ('chesscom', 'imported')"
                  " AND (external_id IS NOT NULL" + (" OR external_uuid IS NOT NULL)" if has_uuid else ")"))
    anchors: dict[tuple, list[int]] = defaultdict(list)
    for gid, pa, fen, mc in con.execute(anchor_sql):
        anchors[content_key(pa, fen, mc)].append(gid)
    pgn_of = lambda gid: con.execute("SELECT pgn FROM games WHERE id = ?", (gid,)).fetchone()[0]  # noqa: E731
    moves_cache: dict[int, str] = {}

    def moves(gid, pgn=None):
        if gid not in moves_cache:
            moves_cache[gid] = mainline_uci(pgn if pgn is not None else pgn_of(gid))
        return moves_cache[gid]

    groups: dict[tuple, list[tuple[int, str | None]]] = defaultdict(list)
    for gid, pa, fen, mc, pgn in cands:
        key = content_key(pa, fen, mc)
        m = moves(gid, pgn)
        uuid = _uuid_of(pgn)
        same = [a for a in anchors.get(key, []) if moves(a) == m]
        if len(same) == 1:
            out["copies"].append({"copy": gid, "target": same[0], "uuid": uuid, "played_at": pa})
        elif len(same) > 1:
            out["ambiguous"].append({"id": gid, "why": "several stored games have its content", "anchors": same,
                                     "played_at": pa})
        else:
            groups[key + (m,)].append((gid, uuid))
    for members in groups.values():
        uuids = {u for _, u in members}
        if len(uuids) > 1:
            for gid, _ in members:
                out["ambiguous"].append({"id": gid, "why": "stored copies of the same content carry different UUIDs"})
            continue
        ids = [g for g, _ in members]
        with_run = [g for g in ids if con.execute(
            "SELECT 1 FROM analysis_runs WHERE game_id = ? AND completed_at IS NOT NULL", (g,)).fetchone()]
        keep = min(with_run) if with_run else min(ids)
        uuid = next(iter(uuids))
        held = uuid is not None and has_uuid and con.execute(
            "SELECT 1 FROM games WHERE source = 'chesscom' AND external_uuid = ? AND id != ?", (uuid, keep)).fetchone()
        if uuid is None or held:
            # nothing to give it: left as it is (and never counted as work, so a start does not back up for it every time)
            out["unidentified"].append({"id": keep, "why": "no UUID in its PGN" if uuid is None else "its UUID is another game's"})
        else:
            out["new"].append({"id": keep, "uuid": uuid})
        for g in ids:
            if g != keep:
                out["copies"].append({"copy": g, "target": keep, "uuid": uuid, "played_at": None})
    return out


def hanging(con, copy_ids: list[int]) -> dict[str, int]:
    """What hangs off *copy_ids*, per table (removed with them, or moved to their targets by `apply`)."""
    if not copy_ids:
        return {}
    con.execute("CREATE TEMP TABLE IF NOT EXISTS _repair_c (id INTEGER PRIMARY KEY)")
    con.execute("DELETE FROM _repair_c")
    con.executemany("INSERT INTO _repair_c VALUES (?)", [(i,) for i in copy_ids])
    runs = "SELECT id FROM analysis_runs WHERE game_id IN (SELECT id FROM _repair_c)"
    out = {"games": len(copy_ids),
           "analysis_runs": con.execute(f"SELECT COUNT(*) FROM ({runs})").fetchone()[0],
           "complete runs": con.execute("SELECT COUNT(*) FROM analysis_runs WHERE completed_at IS NOT NULL AND game_id IN"
                                        " (SELECT id FROM _repair_c)").fetchone()[0]}
    for t in ("move_analyses", "pattern_facts", "coach_moments", "maia_runs", "maia_moves", "timeline_runs", "timeline_ideas",
              "timeline_events"):
        if _has_table(con, t):
            out[t] = con.execute(f"SELECT COUNT(*) FROM {t} WHERE run_id IN ({runs})").fetchone()[0]
    for t in ("practice_items", "line_checks", "engine_failures", "opponent_games"):
        if _has_table(con, t):
            out[t] = con.execute(f"SELECT COUNT(*) FROM {t} WHERE game_id IN (SELECT id FROM _repair_c)").fetchone()[0]
    if _has_table(con, "practice_attempts"):
        out["practice_attempts"] = con.execute(
            "SELECT COUNT(*) FROM practice_attempts WHERE item_id IN (SELECT id FROM practice_items WHERE game_id IN"
            " (SELECT id FROM _repair_c))").fetchone()[0]
    out["mine = 0"] = con.execute("SELECT COUNT(*) FROM games WHERE mine = 0 AND id IN (SELECT id FROM _repair_c)").fetchone()[0] \
        if _has_col(con, "games", "mine") else 0
    return out


def summary(p: dict, hang: dict) -> dict:
    """The figures a dry run prints and a write must reproduce (`tools/sync_repair.py --expect`)."""
    return {"candidates": p["candidates"], "copies": len(p["copies"]), "real new games": len(p["new"]),
            "ambiguous": len(p["ambiguous"]), "unidentified (left as they are)": len(p.get("unidentified", [])),
            "hanging off the copies": hang}


def _key(con, gid: int) -> str:
    ext = con.execute("SELECT external_id FROM games WHERE id = ?", (gid,)).fetchone()[0]
    return str(ext) if ext else f"local-{gid}"


def _attempts(con, item_id: int) -> int:
    return con.execute("SELECT COUNT(*) FROM practice_attempts WHERE item_id = ?", (item_id,)).fetchone()[0]


def _move_practice(con, copy: int, target: int, moved: dict) -> None:
    tkey = _key(con, target)
    for item_id, source, ply, kind, has in con.execute(
            "SELECT id, source, ply, kind, (SELECT COUNT(*) FROM practice_attempts a WHERE a.item_id = p.id)"
            " FROM practice_items p WHERE game_id = ?", (copy,)).fetchall():
        clash = con.execute("SELECT id FROM practice_items WHERE source = ? AND game_key = ? AND ply IS ? AND kind = ?",
                            (source, tkey, ply, kind)).fetchone()
        if clash is None:
            con.execute("UPDATE practice_items SET game_id = ?, game_key = ? WHERE id = ?", (target, tkey, item_id))
            moved["practice_items moved"] += 1
        elif not has:
            con.execute("DELETE FROM practice_items WHERE id = ?", (item_id,))
            moved["practice_items removed (the original has the same item)"] += 1
        elif not _attempts(con, clash[0]):
            # the copy's item was practised and the original's was not: the practised one stays, under the original
            con.execute("DELETE FROM practice_items WHERE id = ?", (clash[0],))
            con.execute("UPDATE practice_items SET game_id = ?, game_key = ? WHERE id = ?", (target, tkey, item_id))
            moved["practice_items moved"] += 1
        else:
            # both practised: both kept (attempts are append-only), the copy's retired under a key of its own
            con.execute("UPDATE practice_items SET game_id = ?, game_key = ?, retired_at = ?, retired_why = ? WHERE id = ?",
                        (target, f"{tkey}#copy-{copy}", datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "sync repair: an item of a copy of this game; its attempts are kept", item_id))
            moved["practice_items moved"] += 1


def apply(con, p: dict) -> dict:
    """Write *p* (from `plan` on this connection, v37 applied). One transaction; returns what was moved and removed."""
    moved: dict[str, int] = defaultdict(int)
    con.execute("PRAGMA foreign_keys = ON")
    try:
        con.execute("BEGIN")
        for c in p["copies"]:
            copy, target = int(c["copy"]), int(c["target"])
            has_run = con.execute("SELECT 1 FROM analysis_runs WHERE game_id = ? AND completed_at IS NOT NULL",
                                  (target,)).fetchone()
            if not has_run:
                n = con.execute("UPDATE analysis_runs SET game_id = ? WHERE game_id = ?", (target, copy)).rowcount
                moved["analysis_runs moved (the original had none)"] += n
            _move_practice(con, copy, target, moved)
            moved["line_checks moved"] += con.execute("UPDATE line_checks SET game_id = ? WHERE game_id = ?",
                                                      (target, copy)).rowcount
            moved["engine_failures moved"] += con.execute(
                "UPDATE engine_failures SET game_id = ?, external_id = (SELECT external_id FROM games WHERE id = ?)"
                " WHERE game_id = ?", (target, target, copy)).rowcount
            if not con.execute("SELECT 1 FROM opponent_games WHERE game_id = ?", (target,)).fetchone():
                moved["opponent_games moved"] += con.execute("UPDATE opponent_games SET game_id = ? WHERE game_id = ?",
                                                             (target, copy)).rowcount
            if con.execute("SELECT mine FROM games WHERE id = ?", (copy,)).fetchone()[0] == 0:
                moved["'This is my game' off, moved"] += con.execute(
                    "UPDATE games SET mine = 0 WHERE id = ? AND mine = 1", (target,)).rowcount
            moved["games removed"] += con.execute("DELETE FROM games WHERE id = ?", (copy,)).rowcount
            if c.get("uuid"):
                moved["UUIDs given to originals"] += con.execute(
                    "UPDATE games SET external_uuid = ? WHERE id = ? AND external_uuid IS NULL AND NOT EXISTS"
                    " (SELECT 1 FROM games o WHERE o.source = games.source AND o.external_uuid = ?)",
                    (c["uuid"], target, c["uuid"])).rowcount
        for n in p["new"]:
            if n.get("uuid"):
                moved["UUIDs given to real new games"] += con.execute(
                    "UPDATE games SET external_uuid = ? WHERE id = ? AND external_uuid IS NULL AND NOT EXISTS"
                    " (SELECT 1 FROM games o WHERE o.source = games.source AND o.external_uuid = ?)",
                    (n["uuid"], int(n["id"]), n["uuid"])).rowcount
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return dict(moved)


FAILED_KEY = "sync_repair_chesscom_failed"


def run_at_start(db, db_path: Path, *, force: bool = False) -> dict | None:
    """The one-time step at start (SYNC-FIX S6): plan on the app's connection; with copies or ids to give, a verified backup
    (`-app-repair`), then `apply`, the map file and the `meta` record. None when there is nothing to do (nothing written).

    A failed write rolls back (the database is as it was), removes the backup made for it and records the failure in `meta`; the same
    plan (the same candidates) is then not tried again at start, so a database it cannot repair is not backed up on every launch.
    *force* (tools/sync_repair.py --write) tries it anyway."""
    from zugzwang.core.backups import backup_dir
    from zugzwang.core.relabel import backup_database

    con = db._conn
    p = plan(con)
    if p["ambiguous"] or p.get("unidentified"):
        logger.warning("sync repair: %d ambiguous and %d unidentified game(s) left as they are",
                       len(p["ambiguous"]), len(p.get("unidentified", [])))
    if not p["copies"] and not p["new"]:
        return None
    failed = con.execute("SELECT value FROM meta WHERE key = ?", (FAILED_KEY,)).fetchone()
    if failed and not force and json.loads(failed[0]).get("candidates") == p["candidates"]:
        logger.warning("sync repair: not tried again at start (it failed before on these %d candidates)", p["candidates"])
        return None
    hang = hanging(con, [c["copy"] for c in p["copies"]])
    before = table_counts(con)
    con.commit()
    backup = backup_database(Path(db_path), backup_dir(db_path), TAG)
    old_iso = con.isolation_level
    con.isolation_level = None
    try:
        moved = apply(con, p)
    except Exception as exc:
        con.isolation_level = old_iso
        backup.unlink(missing_ok=True)          # the rollback left the database as the backup has it
        con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (FAILED_KEY, json.dumps(
            {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "candidates": p["candidates"], "error": str(exc)})))
        con.commit()
        raise
    finally:
        con.isolation_level = old_iso
    after = table_counts(con)
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = {"at": at, "backup": backup.name, **summary(p, hang), "moved": moved, "before": before, "after": after}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    map_path = Path(db_path).parent / f"sync-repair-{stamp}.json"
    map_path.write_text(json.dumps({"at": at, "backup": backup.name,
                                    "copies": [{"copy": c["copy"], "kept": c["target"]} for c in p["copies"]],
                                    "ambiguous": p["ambiguous"]}, indent=1))
    record["map"] = map_path.name
    con.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (META_KEY, json.dumps(record)))
    con.execute("DELETE FROM meta WHERE key = ?", (FAILED_KEY,))
    con.commit()
    logger.info("sync repair: %s", json.dumps({k: record[k] for k in ("backup", "copies", "real new games", "ambiguous", "moved")}))
    return record

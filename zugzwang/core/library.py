"""WEB-1 D (WEB.md Y8): Import a library: another Zugzwang database's games, its standard reviews and its Practice, merged into
this one. The same code runs in the app (`rpc_library_import` on a copy of the chosen file) and on the website (the file the page
handed the core worker, in the browser's storage).

- **Games**: each matched as a sync matches a fetched game (`KnownGames`: the platform's ids, else the content), so a game
  already here is not stored twice; the others are stored with every column both databases have.
- **Reviews**: only runs that `standard_run_sql` counts (the app's own engine at depth 14, its full web runs from WEB-1 B4,
  Lichess's evals), complete, and only for a game that has no standard run here; with their per-ply rows. Lite and other runs
  stay behind. What is computed from a run (the coach's moments, the pattern facts, the timeline) is computed here again by the
  refills, from this app's rules.
- **Practice**: its items (a game's moments and probes) and their attempts; an item already here (the same position of the
  same game, or the same puzzle) keeps its own and gains the attempts it lacks.

Nothing else is read: no settings, no puzzle attempts, no trainer progress. The source is attached read-only in spirit (nothing
writes it); one transaction, rolled back whole on an error."""
from __future__ import annotations

import logging

from zugzwang.core import real_guard
from zugzwang.core.db.model import standard_run_sql

logger = logging.getLogger(__name__)

NOT_A_LIBRARY = "This file is not a Zugzwang library."
NEEDED = ("games", "analysis_runs", "move_analyses")


class LibraryError(Exception):
    """A file that cannot be imported, said in the user's words."""


def _columns(conn, schema: str, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA {schema}.table_info({table})").fetchall()]


def _shared(conn, table: str, *, drop: tuple[str, ...] = ("id",)) -> list[str]:
    """The columns both databases' *table* have (an older library lacks some; a newer one has some this app does not), in
    this database's order, without *drop*."""
    theirs = set(_columns(conn, "lib", table))
    return [c for c in _columns(conn, "main", table) if c in theirs and c not in drop]


def _q(cols) -> str:
    return ", ".join(f'"{c}"' for c in cols)


def import_library(db, path: str) -> dict:
    """Merge the library at *path* into *db* (see the module's docstring). Returns the counts the screen says."""
    conn = db._conn
    if conn.in_transaction:
        conn.commit()
    try:
        conn.execute("ATTACH DATABASE ? AS lib", (str(path),))
    except Exception as exc:                          # not an SQLite file ("file is not a database")
        raise LibraryError(NOT_A_LIBRARY) from exc
    try:
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM lib.sqlite_master WHERE type='table'").fetchall()}
        except Exception as exc:                      # not an SQLite file ("file is not a database")
            raise LibraryError(NOT_A_LIBRARY) from exc
        if not set(NEEDED) <= tables:
            raise LibraryError(NOT_A_LIBRARY)
        try:
            out = _merge(db, conn, tables)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        # ACC-FIX C2/C3: the runs come in row for row; one holding an accuracy that is not a value in 0-100 is worked out again from
        # its stored moves at once (core/accuracy_repair.py), on the desktop as on the website
        # REAL-FIX C3 (core/real_repair.py): with them, every other REAL the library holds
        try:
            from zugzwang.core import real_repair
            fixed = real_repair.repair(db)
            acc = fixed.get("accuracies") or {}
            if acc.get("repaired") or acc.get("failed"):
                logger.warning("library import: accuracies repaired %s", acc)
        except Exception:
            logger.exception("library import: the REAL repair failed")
        return out
    finally:
        try:
            conn.execute("DETACH DATABASE lib")
        except Exception:
            logger.exception("library import: the file was not let go")


def _merge(db, conn, tables: set[str]) -> dict:
    out = {"games": 0, "gamesHere": 0, "reviews": 0, "reviewsHere": 0, "practice": 0, "attempts": 0}
    # ── games ──
    gcols = _shared(conn, "games")
    for need in ("played_at", "final_fen", "move_count", "pgn"):
        if need not in gcols:
            raise LibraryError(NOT_A_LIBRARY)
    known = db.known_games()
    gmap: dict[int, int] = {}
    for row in conn.execute(f"SELECT id, {_q(gcols)} FROM lib.games ORDER BY id").fetchall():
        old, vals = row[0], list(row[1:])
        g = dict(zip(gcols, vals))
        gid = known.match_ids(g.get("external_id"), g.get("external_uuid"))
        if gid is None:
            gid = known.match_content(g["played_at"], g["final_fen"], g["move_count"], g["pgn"], db.game_pgn)
        if gid is not None:
            out["gamesHere"] += 1
        else:
            cur = conn.execute(f"INSERT INTO main.games ({_q(gcols)}) VALUES ({', '.join('?' * len(gcols))})", vals)
            gid = cur.lastrowid
            known.add(gid, g.get("external_id"), g.get("external_uuid"), g["played_at"], g["final_fen"], g["move_count"])
            out["games"] += 1
        gmap[old] = gid
    # ── standard reviews, for games with none here ──
    std = standard_run_sql("r")
    rcols = _shared(conn, "analysis_runs", drop=("id", "game_id"))
    mcols = _shared(conn, "move_analyses", drop=("id", "run_id"))
    have = {r[0] for r in conn.execute(
        f"SELECT DISTINCT r.game_id FROM main.analysis_runs r WHERE r.completed_at IS NOT NULL AND {std}").fetchall()}
    runs = conn.execute(f"SELECT r.id, r.game_id FROM lib.analysis_runs r WHERE r.completed_at IS NOT NULL AND {std} "
                        "ORDER BY r.id").fetchall()
    added_for: set[int] = set()
    for rid, lgid in runs:
        gid = gmap.get(lgid)
        if gid is None:
            continue
        if gid in have and gid not in added_for:
            out["reviewsHere"] += 1
            continue
        cur = conn.execute(f"INSERT INTO main.analysis_runs (game_id, {_q(rcols)}) SELECT ?, {_q(rcols)} "
                           "FROM lib.analysis_runs WHERE id = ?", (gid, rid))
        new = cur.lastrowid
        conn.execute(f"INSERT INTO main.move_analyses (run_id, {_q(mcols)}) SELECT ?, {_q(mcols)} "
                     "FROM lib.move_analyses WHERE run_id = ? ORDER BY ply", (new, rid))
        added_for.add(gid)
        out["reviews"] += 1
    # ── Practice ──
    if "practice_items" in tables:
        icols = _shared(conn, "practice_items")
        imap: dict[int, int] = {}
        for row in conn.execute(f"SELECT id, {_q(icols)} FROM lib.practice_items ORDER BY id").fetchall():
            old, vals = row[0], list(row[1:])
            it = dict(zip(icols, vals))
            if "game_id" in it and it["game_id"] is not None:
                vals[icols.index("game_id")] = gmap.get(it["game_id"])
            # a game with no platform id keys its items "local-<its id>" (coach.py): the id it has here now
            key = it.get("game_key")
            if isinstance(key, str) and key.startswith("local-") and key[6:].isdigit() and int(key[6:]) in gmap:
                vals[icols.index("game_key")] = it["game_key"] = f"local-{gmap[int(key[6:])]}"
            cur = conn.execute(f"INSERT OR IGNORE INTO main.practice_items ({_q(icols)}) "
                               f"VALUES ({', '.join('?' * len(icols))})", vals)
            if cur.rowcount:
                imap[old] = cur.lastrowid
                out["practice"] += 1
                continue
            if it.get("puzzle_id") is not None:
                hit = conn.execute("SELECT id FROM main.practice_items WHERE puzzle_id = ?", (it["puzzle_id"],)).fetchone()
            else:
                hit = conn.execute("SELECT id FROM main.practice_items WHERE source = ? AND game_key IS ? AND ply IS ? "
                                   "AND kind = ?", (it.get("source"), it.get("game_key"), it.get("ply"), it.get("kind"))).fetchone()
            if hit:
                imap[old] = hit[0]
        if "practice_attempts" in tables:
            acols = _shared(conn, "practice_attempts", drop=("id", "item_id"))
            for row in conn.execute(f"SELECT item_id, {_q(acols)} FROM lib.practice_attempts ORDER BY id").fetchall():
                item = imap.get(row[0])
                if item is None:
                    continue
                a = dict(zip(acols, row[1:]))
                if conn.execute("SELECT 1 FROM main.practice_attempts WHERE item_id = ? AND at IS ? AND kind IS ?",
                                (item, a.get("at"), a.get("kind"))).fetchone():
                    continue
                vals = list(row[1:])
                # ACC-FIX C2 (checker round 2): a loss outside 0-1 is not brought in as a value; the attempt comes in with none
                if "loss" in acols and vals[acols.index("loss")] is not None \
                        and not real_guard.ok("practice_loss", vals[acols.index("loss")]):
                    logger.warning("library import: a Practice answer's loss out of range, brought in as none: %s",
                                   real_guard.describe(vals[acols.index("loss")], "practice_loss"))
                    vals[acols.index("loss")] = None
                conn.execute(f"INSERT INTO main.practice_attempts (item_id, {_q(acols)}) "
                             f"VALUES (?, {', '.join('?' * len(acols))})", [item, *vals])
                out["attempts"] += 1
    logger.info("library import: %s", out)
    return out


def summary(out: dict) -> str:
    """The sentence the screen says after an import."""
    def n(k: int, one: str, many: str) -> str:
        return f"{k:,} {one if k == 1 else many}"
    parts = [n(out["games"], "game", "games")]
    if out.get("reviews"):
        parts.append(n(out["reviews"], "review", "reviews"))
    if out.get("practice"):
        parts.append(n(out["practice"], "Practice item", "Practice items"))
    head = "Added " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])
    here = out.get("gamesHere") or 0
    if not (out["games"] or out.get("reviews") or out.get("practice")):
        return f"Nothing new: {'the' if here != 1 else 'its'} {n(here, 'game was', 'games were')} already here." if here else \
            "Nothing new: that library has no games."
    return head + (f" ({n(here, 'game was', 'games were')} already here)." if here else ".")

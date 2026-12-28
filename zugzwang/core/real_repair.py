"""REAL-FIX C3 (WEB.md "REAL-FIX", RF5; owner's go 2026-12-13): every REAL the website stores, repaired once, idempotent, nothing
deleted, at the website's start and after a library comes in.

His iPhone read a stored 67.3 back as 858,993,459 (0x33333333, its low 32 bits): the stored bits were right, the read was not. The reader is fixed
(desktop/web/sql/sqlApi.js reads a REAL as SQLite's text), so a value stored right now reads right. What a bad read can have left
behind is a value *computed from* a bad read and stored (review/scratch/realfix/B.md, B2): above all the puzzle rating, whose update
reads the last rating, deviation and volatility (a whole-number start, 800.0 or 350.0, has low bits 0 and read as 0: in range), and
the attempts' rating_before and rating_after the page saved from those updates. So:

- **accuracies**: ACC-FIX's repair (core/accuracy_repair.py), from the runs' stored moves;
- **the puzzle rating, deviation and volatility**: replayed by Glicko-2 from the start (800, 350, 0.06), as the app rates
  (rpc_rate_puzzle): each attempt in a rated mode ("rated", "theme") in the log's order, outcome 1 when solved without a miss, else
  0, against the puzzle's own rating and deviation (the puzzles table). An attempt whose puzzle is not in this library's set (a
  library from the desktop, a puzzle Lichess removed) keeps its own rating_after, when in range, as the rating from there on. The
  attempts' rating_before and rating_after are set to the replay's where they differ; an attempt in another mode keeps the
  rating it was saved at, now the replay's at that point. **Replayed only where a bad read left its mark** (`rating_needs_replay`),
  never on a clean library: the attempt log is not a full record of the updates (a miss is rated at once and its attempt saved later,
  so a tab closed in between keeps the update without its row), so a replay of a clean library could move a right rating. The marks:
  a stored value out of range or not a number; a rating or deviation of exactly 0 (a whole-number double, 800.0 or 350.0, has low bits
  0 and read as 0); the start's deviation and volatility (350, 0.06) exactly, with rated attempts in the log (ACC-FIX's read repair
  reset them so; a rated update never leaves them exactly); an attempt's rating out of range or exactly 0; the read repair's own
  record (meta `real_fix_read_repair`, written by `Database.get_puzzle_rating` from REAL-FIX on) newer than the last replay; and the
  stored deviation more than RD_MARGIN above the replay's (a reset to 350 that an update has since moved on). Measured on 3,000 seeded
  simulated histories each (review/scratch/realfix/c_rd_margin_sim.py, .out; C.md): attempts whose row was never saved leave the
  stored deviation at most 5.1 above the replay's (never a trigger); a reset within the last 20 updates is seen at this margin in
  92.1% of histories (73.4% within 50). An attempt saved whose update failed also lifts it (in 55% of libraries of 3-10 rated
  attempts, 3.3% of 11-30, none beyond): on the website the update fails only when the core refused it (a write refused after a bad
  read, RealOutOfRange) or the worker failed, so the replay, which counts the attempt, is the right answer there too.
  A stored deviation under RD_FLOOR (45) is a mark too (checker round 4): a whole number (350.0) read as 0 and rated in the same call
  is stored at the update's clamp, 30.0, and no real history goes under 61.85.
  A replay that changes nothing writes nothing. Recorded in meta `real_fix_rating`. A library import brings no puzzle attempts (core/library.py);
- **the others**, out of range or not a number (found in SQLite, never read through the REAL path to decide): recomputed where the
  library holds what they came from (opponent_games.score from the game's result; timeline_ideas.value by marking its run's
  timeline stale, once, so the desktop's background refill computes it again from the stored moves; the website keeps no timeline),
  else NULL ("unknown"), never a wrong number:
  maia_moves.p_best and p_played, maia_runs.seconds, puzzle_attempts.solve_time_s, opening_trainer_progress.best_accuracy.
  practice_attempts.loss and opening_trainer_runs.accuracy are append-only by triggers (the owner's rule: never UPDATE or DELETE
  them) and are left as they are, counted (decided for the owner, REAL-FIX report): the first is never read, the second is shown as
  nothing when out of range (db/trainer.py).

Returns what it did, in counts (a report keeps them).
"""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timezone

import zugzwang.config as C
from zugzwang.core import real_guard
from zugzwang.core.puzzle_core import glicko2_update

logger = logging.getLogger("zugzwang.core.real_repair")

META_KEY = "real_fix_rating"
READ_REPAIR_KEY = "real_fix_read_repair"
#: how far the stored deviation may lie above the replay's before it is read as a reset (simulation: gaps reach 5.1)
RD_MARGIN = 10.0
#: a stored deviation below this is a mark: a real history never goes under 61.85 (200 seeded histories of 3,000 rated attempts each,
#: puzzle deviations 30-100: review/scratch/realfix/c_rd_floor_sim.py, .out); a deviation read as 0 and rated ends at the clamp, 30.0
RD_FLOOR = 45.0
RATED_MODES = ("rated", "theme")
START = (C.PUZZLE_RATING_DEFAULT, C.PUZZLE_RD_DEFAULT, C.PUZZLE_VOLATILITY_DEFAULT)


def _bad_sql(col: str, kind: str) -> str:
    """SQL, evaluated inside SQLite: *col* holds something other than NULL or a number in *kind*'s range."""
    lo, hi = real_guard.RANGES[kind]
    return (f"({col} IS NOT NULL AND (typeof({col}) NOT IN ('real', 'integer') OR {col} < {lo!r} OR {col} > {hi!r}"
            f" OR {col} <> {col}))")


def _tables(conn) -> set[str]:
    names = set()
    for schema in ("main", "pz"):
        try:
            names |= {r[0] for r in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table'").fetchall()}
        except Exception:
            pass
    return names


def _close(a: object, b: object) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return real_guard.is_number(a) and real_guard.is_number(b) and math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


# ── the puzzle rating ──────────────────────────────────────────────────────────────────────────────────────────────────

def rating_needs_replay(db) -> str | None:
    """Why the rating should be replayed now (a mark a bad read left), or None."""
    conn = db._conn
    bad = conn.execute(
        "SELECT count(*) FROM puzzle_rating WHERE " + " OR ".join(
            [_bad_sql("rating", "puzzle_rating"), _bad_sql("rd", "puzzle_rd"), _bad_sql("volatility", "puzzle_volatility")])
    ).fetchone()[0]
    if bad:
        return "the stored rating out of range"
    if conn.execute("SELECT count(*) FROM puzzle_rating WHERE rating = 0 OR rd = 0").fetchone()[0]:
        return "the stored rating or deviation exactly 0 (a whole number's low 32 bits)"
    rated = conn.execute("SELECT count(*) FROM puzzle_attempts WHERE mode IN ('rated', 'theme')").fetchone()[0]
    if rated and conn.execute("SELECT count(*) FROM puzzle_rating WHERE rd = ? AND volatility = ?",
                              (C.PUZZLE_RD_DEFAULT, C.PUZZLE_VOLATILITY_DEFAULT)).fetchone()[0]:
        return "the start's deviation and volatility after rated puzzles (reset by a read repair)"
    bad = conn.execute(
        "SELECT count(*) FROM puzzle_attempts WHERE " + _bad_sql("rating_before", "puzzle_rating") + " OR "
        + _bad_sql("rating_after", "puzzle_rating") + " OR rating_before = 0 OR rating_after = 0").fetchone()[0]
    if bad:
        return "an attempt's rating out of range or exactly 0"
    meta = dict(conn.execute("SELECT key, value FROM meta WHERE key IN (?, ?)", (META_KEY, READ_REPAIR_KEY)).fetchall())
    if READ_REPAIR_KEY in meta:
        try:
            rep_at = json.loads(meta[READ_REPAIR_KEY]).get("at") or ""
            last = json.loads(meta[META_KEY]).get("at") or "" if META_KEY in meta else ""
        except ValueError:
            rep_at, last = "x", ""
        if rep_at > last:
            return "a read repair reset the rating since the last replay"
    if rated:
        stored = conn.execute("SELECT rd FROM puzzle_rating WHERE id = 1").fetchone()
        if stored is not None and real_guard.is_number(stored[0]) and float(stored[0]) < RD_FLOOR:
            return "the stored deviation under any real history's (a value read as 0, then rated)"
        if stored is not None and real_guard.is_number(stored[0]):
            rep = replay_rating(db)
            if rep["replayed"] and float(stored[0]) > rep["state"][1] + RD_MARGIN:
                return "the stored deviation above the replay's (a reset an update moved on)"
    return None


def replay_rating(db, attempts: list | None = None) -> dict:
    """The Glicko-2 replay over the attempt log. *attempts* (for tests): rows (id, mode, solved, failed, rating_before,
    rating_after, puzzle rating, puzzle rd), else read from the library. Returns {"state": (r, rd, v), "attempts": {id: (before,
    after)} to write, "rated", "replayed", "anchored", "unrated"}."""
    if attempts is None:
        has_puzzles = "puzzles" in _tables(db._conn)
        join = "LEFT JOIN puzzles p ON p.id = a.puzzle_id" if has_puzzles else ""
        cols = "p.rating, p.rating_deviation" if has_puzzles else "NULL, NULL"
        attempts = db._conn.execute(
            f"SELECT a.id, a.mode, a.solved, a.failed, a.rating_before, a.rating_after, {cols} "
            f"FROM puzzle_attempts a {join} ORDER BY a.id").fetchall()
    r, rd, vol = START
    out: dict = {"attempts": {}, "rated": 0, "replayed": 0, "anchored": 0, "unrated": 0, "skipped": 0}
    for aid, mode, solved, failed, before, after, p_rating, p_rd in attempts:
        if mode in RATED_MODES:
            out["rated"] += 1
            if p_rating is not None and p_rd is not None:
                outcome = 1.0 if (solved and not failed) else 0.0
                nr, nrd, nvol = glicko2_update(r, rd, vol, int(p_rating), int(p_rd), outcome)
                want = (r, nr)
                r, rd, vol = nr, nrd, nvol
                out["replayed"] += 1
            elif real_guard.ok("puzzle_rating", after):
                want = (before if real_guard.ok("puzzle_rating", before) else r, float(after))
                r = float(after)
                out["anchored"] += 1
            else:
                out["skipped"] += 1
                want = (None if before is None else r, None if after is None else r)
        else:
            out["unrated"] += 1
            want = (None if before is None else r, None if after is None else r)
        if not (_close(before, want[0]) and _close(after, want[1])):
            out["attempts"][aid] = want
    out["state"] = (r, rd, vol)
    return out


def repair_rating(db, *, force: bool = False) -> dict:
    """Replay the rating when it needs it (or *force*) and write what differs. Idempotent: a second pass writes
    nothing."""
    why = "asked" if force else rating_needs_replay(db)
    if not why:
        return {"replayed": False}
    conn = db._conn
    rep = replay_rating(db)
    stored = conn.execute("SELECT rating, rd, volatility FROM puzzle_rating WHERE id = 1").fetchone()
    state = rep["state"]
    changed_state = stored is None and rep["rated"] > 0 or stored is not None and not all(
        _close(a, b) for a, b in zip(stored, state))
    if not changed_state and not rep["attempts"]:
        return {"replayed": False, "why": why, "nothingToChange": True}     # the same as stored: nothing written
    if changed_state:
        db.save_puzzle_rating(*state)
    for aid, (before, after) in rep["attempts"].items():
        conn.execute("UPDATE puzzle_attempts SET rating_before = ?, rating_after = ? WHERE id = ?", (before, after, aid))
    record = {"at": datetime.now(timezone.utc).isoformat(), "why": why, "rated": rep["rated"], "replayedAttempts": rep["replayed"],
              "anchored": rep["anchored"], "skipped": rep["skipped"], "unrated": rep["unrated"],
              "attemptsChanged": len(rep["attempts"]), "ratingChanged": bool(changed_state)}
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (META_KEY, json.dumps(record)))
    conn.commit()
    return {"replayed": True, **record}


# ── the other REALs ────────────────────────────────────────────────────────────────────────────────────────────────────

#: (table, column, kind) set to NULL when out of range: nothing in the library recomputes them
_TO_NULL = (
    ("maia_moves", "p_best", "probability"),
    ("maia_moves", "p_played", "probability"),
    ("maia_runs", "seconds", "seconds"),
    ("puzzle_attempts", "solve_time_s", "solve_time_s"),
    ("opening_trainer_progress", "best_accuracy", "trainer_accuracy"),
)
#: append-only by triggers: counted, never written
_APPEND_ONLY = (("practice_attempts", "loss", "practice_loss"), ("opening_trainer_runs", "accuracy", "trainer_accuracy"))


def repair_others(db) -> dict:
    conn = db._conn
    tables = _tables(conn)
    out: dict = {"nulled": {}, "recomputed": {}, "leftAppendOnly": {}}
    for table, col, kind in _TO_NULL:
        if table not in tables:
            continue
        n = conn.execute(f"UPDATE {table} SET {col} = NULL WHERE {_bad_sql(col, kind)}").rowcount
        if n:
            out["nulled"][f"{table}.{col}"] = n
    if "opponent_games" in tables:
        rows = conn.execute(
            "SELECT o.game_id, g.result, g.player_color FROM opponent_games o LEFT JOIN games g ON g.id = o.game_id WHERE "
            + _bad_sql("o.score", "score")).fetchall()
        from zugzwang.core.spar_game import score_of
        for gid, result, colour in rows:
            s = score_of(result or "", (colour or "").lower() == "white") if result else None
            conn.execute("UPDATE opponent_games SET score = ? WHERE game_id = ?", (s, gid))
        if rows:
            out["recomputed"]["opponent_games.score"] = len(rows)
    if "timeline_ideas" in tables and "timeline_runs" in tables:
        runs = [r[0] for r in conn.execute(
            "SELECT DISTINCT i.run_id FROM timeline_ideas i JOIN timeline_runs t ON t.run_id = i.run_id"
            " WHERE t.timeline_version <> -1 AND (" + _bad_sql("i.value", "material") + " OR i.value IS NULL)").fetchall()]
        for run_id in runs:
            # the refill computes a run again when its stored timeline_version is not the code's (db/timeline.py)
            conn.execute("UPDATE timeline_runs SET timeline_version = -1 WHERE run_id = ?", (run_id,))
        if runs:
            out["recomputed"]["timeline_ideas.value (runs marked for the refill)"] = len(runs)
    for table, col, kind in _APPEND_ONLY:
        if table in tables:
            n = conn.execute(f"SELECT count(*) FROM {table} WHERE {_bad_sql(col, kind)}").fetchone()[0]
            if n:
                out["leftAppendOnly"][f"{table}.{col}"] = n
    conn.commit()
    return out


def on_web() -> bool:
    """Running in the website's Pyodide (the only place a REAL was ever read wrong: the desktop reads through Python's sqlite3)."""
    import sys
    return sys.platform == "emscripten"


def repair(db, *, rating: bool | None = None) -> dict:
    """Everything above, each part on its own (one failing never stops the next). Returns {"accuracies", "rating", "others"}.
    The rating's replay runs on the website only (*rating* None: `on_web()`); the desktop never read a REAL through the faulty
    path, so its rating is left as the app computed it."""
    if rating is None:
        rating = on_web()
    from zugzwang.core import accuracy_repair
    out: dict = {}
    for name, fn in (("accuracies", lambda: accuracy_repair.repair(db)),
                     ("rating", lambda: repair_rating(db) if rating else {"replayed": False, "why": "not on the website"}),
                     ("others", lambda: repair_others(db))):
        try:
            out[name] = fn()
        except Exception as exc:  # noqa: BLE001 -- a repair never stops the site
            logger.exception("REAL repair: %s failed", name)
            try:
                db._conn.rollback()
            except Exception:
                pass
            out[name] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
    did = (out.get("accuracies", {}).get("repaired") or out.get("accuracies", {}).get("failed")
           or out.get("rating", {}).get("attemptsChanged") or out.get("rating", {}).get("ratingChanged")
           or any(out.get("others", {}).get(k) for k in ("nulled", "recomputed", "leftAppendOnly"))
           or any("error" in (v or {}) for v in out.values()))
    if did:
        logger.warning("REAL repair: %s", out)
    return out

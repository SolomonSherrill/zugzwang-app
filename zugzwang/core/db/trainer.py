"""The opening trainer: book coverage, progress, the line schedule, runs, engine checks, choices.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import json
from datetime import date, datetime, timezone
from zugzwang.core import real_guard
from zugzwang.core.db.model import _schedule_of, trainer_mastered


class TrainerMixin:
    def map_trainer_progress_to_schedule(self, today: date) -> int:
        """Migration v29's mapping (`open_schedule.mapped`), also called by tests with a fixed day: a schedule row for
        each progress row that has none. Returns how many were written."""
        from zugzwang.core import open_schedule as OS
        rows = [dict(r) for r in self._conn.execute(
            "SELECT eco, name, color, attempts, completions, distinct_lines, best_accuracy"
            " FROM opening_trainer_progress").fetchall()]
        have = {(r[0], r[1], r[2]) for r in self._conn.execute(
            "SELECT eco, name, color FROM opening_line_schedule").fetchall()}
        now = datetime.now(timezone.utc).isoformat()
        n = 0
        for key, s in OS.mapped([r for r in rows if (r["eco"], r["name"], r["color"]) not in have], today,
                                mastered=trainer_mastered):
            self._write_schedule(key, s, now=now, source="mapped", last_run_at=None)
            n += 1
        return n

    # ── Opening Trainer ───────────────────────────────────────────────────────

    def coverage_indexed(self) -> bool:
        """True if the opening_book_coverage table has been populated."""
        row = self._conn.execute(
            "SELECT 1 FROM opening_book_coverage LIMIT 1"
        ).fetchone()
        return row is not None

    def save_coverage_batch(self, rows: list[tuple[str, str, str, int]]) -> None:
        """Persist coverage rows: [(eco, name, color, has_moves), ...]."""
        self._conn.executemany(
            "INSERT OR REPLACE INTO opening_book_coverage"
            " (eco, name, color, has_moves) VALUES (?,?,?,?)",
            rows,
        )
        self._conn.commit()

    def get_coverage(self, eco: str, name: str, color: str) -> bool:
        """Return True if the book has moves for this opening/color."""
        row = self._conn.execute(
            "SELECT has_moves FROM opening_book_coverage"
            " WHERE eco=? AND name=? AND color=?",
            (eco, name, color),
        ).fetchone()
        return bool(row["has_moves"]) if row is not None else True

    def record_trainer_attempt(self, eco: str, name: str, color: str) -> None:
        """Increment the attempt counter for this opening/color.
        Called on the first accepted move of a session (not on controller start).
        """
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT INTO opening_trainer_progress (eco, name, color, attempts, last_trained_at)
            VALUES (?,?,?,1,?)
            ON CONFLICT(eco, name, color) DO UPDATE SET
                attempts        = attempts + 1,
                last_trained_at = excluded.last_trained_at
            """,
            (eco, name, color, now),
        )
        self._conn.commit()

    def save_trainer_completion(
        self,
        *,
        eco: str,
        name: str,
        color: str,
        mode: str,
        terminal_zobrist_hex: str,
        moves_played: int,
        errors_made: int,
        accuracy: float | None,
    ) -> None:
        """Record an end-of-book completion and refresh distinct_lines cache."""
        real_guard.check("trainer_accuracy", accuracy, "a trainer completion's accuracy")      # ACC-FIX C2
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT INTO opening_trainer_completions
                (eco, name, color, mode, terminal_zobrist_hex,
                 completed_at, moves_played, errors_made)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (eco, name, color, mode, terminal_zobrist_hex, now, moves_played, errors_made),
        )
        distinct = self._conn.execute(
            "SELECT COUNT(DISTINCT terminal_zobrist_hex)"
            " FROM opening_trainer_completions WHERE eco=? AND name=? AND color=?",
            (eco, name, color),
        ).fetchone()[0]
        self._conn.execute(
            """
            INSERT INTO opening_trainer_progress
                (eco, name, color, attempts, completions, distinct_lines,
                 last_trained_at, best_accuracy)
            VALUES (?,?,?,1,1,?,?,?)
            ON CONFLICT(eco, name, color) DO UPDATE SET
                completions    = completions + 1,
                distinct_lines = excluded.distinct_lines,
                last_trained_at = excluded.last_trained_at,
                best_accuracy  = CASE
                    WHEN excluded.best_accuracy IS NOT NULL
                         AND (best_accuracy IS NULL
                              OR excluded.best_accuracy > best_accuracy)
                    THEN excluded.best_accuracy
                    ELSE best_accuracy
                END
            """,
            (eco, name, color, distinct, now, accuracy),
        )
        self._conn.commit()

    def get_trainer_progress(
        self, eco: str, name: str, color: str
    ) -> dict | None:
        row = self._conn.execute(
            """
            SELECT attempts, completions, distinct_lines, last_trained_at, best_accuracy
            FROM opening_trainer_progress WHERE eco=? AND name=? AND color=?
            """,
            (eco, name, color),
        ).fetchone()
        return dict(row) if row is not None else None

    def get_all_trainer_progress(self) -> dict[tuple[str, str, str], dict]:
        """Return all trainer progress rows keyed by (eco, name, color)."""
        rows = self._conn.execute(
            "SELECT eco, name, color, attempts, completions, distinct_lines,"
            " last_trained_at, best_accuracy FROM opening_trainer_progress"
        ).fetchall()
        return {(r["eco"], r["name"], r["color"]): dict(r) for r in rows}

    def get_family_drilled_count(self, eco_lo: str, eco_hi: str) -> int:
        """Number of distinct (eco, name) pairs in the ECO range with ≥1 completion."""
        row = self._conn.execute(
            "SELECT COUNT(DISTINCT eco || '|' || name) FROM opening_trainer_progress"
            " WHERE eco >= ? AND eco <= ? AND completions >= 1",
            (eco_lo, eco_hi),
        ).fetchone()
        return row[0] if row else 0

    # ── OPEN-2: the review schedule and the run log (v29) ──────────────────────

    def _write_schedule(self, key: tuple[str, str, str], s, *, now: str, source: str,
                        last_run_at: str | None) -> None:
        self._conn.execute(
            """
            INSERT INTO opening_line_schedule
                (eco, name, color, step, interval_days, due_on, state, lapses, clean_runs, last_run_at, created_at, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(eco, name, color) DO UPDATE SET
                step = excluded.step, interval_days = excluded.interval_days, due_on = excluded.due_on,
                state = excluded.state, lapses = excluded.lapses, clean_runs = excluded.clean_runs,
                last_run_at = excluded.last_run_at
            """,
            (*key, s.step, s.interval_days, s.due_on.isoformat(), s.state, s.lapses, s.clean_runs, last_run_at, now,
             source),
        )

    def get_line_schedule(self, eco: str, name: str, color: str):
        """The line and colour's `open_schedule.Schedule`, or None (New)."""
        row = self._conn.execute(
            "SELECT * FROM opening_line_schedule WHERE eco=? AND name=? AND color=?", (eco, name, color)).fetchone()
        return _schedule_of(row) if row is not None else None

    def all_line_schedules(self) -> dict[tuple[str, str, str], dict]:
        """Every schedule row keyed by (eco, name, color): {'schedule': Schedule, 'last_run_at': str | None}."""
        return {(r["eco"], r["name"], r["color"]): {"schedule": _schedule_of(r), "last_run_at": r["last_run_at"]}
                for r in self._conn.execute("SELECT * FROM opening_line_schedule").fetchall()}

    def record_trainer_run(self, *, eco: str, name: str, color: str, mode: str, today: date, moves: int, errors: int,
                           hints: int, ended: str, accept: str | None = None, replies: str | None = None):
        """A finished run: the schedule moved by `open_schedule.after_run` and the run appended to the log, in one
        transaction. Returns (the schedule after, the logged row as a dict)."""
        from zugzwang.core import open_schedule as OS
        if ended not in ("line_end", "book_end"):
            raise ValueError(f"unknown run end: {ended!r}")
        before = self.get_line_schedule(eco, name, color)
        after = OS.after_run(before, today, mode, errors=errors, hints=hints)
        now = datetime.now(timezone.utc).isoformat()
        result = OS.result_of(mode, errors, hints)
        accuracy = None if mode == "learn" else OS.run_accuracy(moves, errors, hints)
        real_guard.check("trainer_accuracy", accuracy, "a trainer run's accuracy")      # ACC-FIX C2
        with self._conn:
            self._write_schedule((eco, name, color), after, now=now, source=mode, last_run_at=now)
            cur = self._conn.execute(
                """
                INSERT INTO opening_trainer_runs
                    (eco, name, color, mode, accept, replies, at, on_day, moves, errors, hints, accuracy, result, ended,
                     due_before, interval_before, due_after, interval_after, schedule_version)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (eco, name, color, mode, accept, replies, now, today.isoformat(), moves, errors, hints, accuracy, result,
                 ended, before.due_on.isoformat() if before else None, before.interval_days if before else None,
                 after.due_on.isoformat(), after.interval_days, OS.SCHEDULE_VERSION),
            )
        row = self._conn.execute("SELECT * FROM opening_trainer_runs WHERE id=?", (cur.lastrowid,)).fetchone()
        return after, _guarded_run(row)

    def trainer_runs(self, eco: str | None = None, name: str | None = None, color: str | None = None) -> list[dict]:
        """The run log, oldest first; filtered to one line and colour when given."""
        if eco is None:
            rows = self._conn.execute("SELECT * FROM opening_trainer_runs ORDER BY id").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM opening_trainer_runs WHERE eco=? AND name=? AND color=? ORDER BY id",
                (eco, name, color)).fetchall()
        return [_guarded_run(r) for r in rows]

    # ── TRAINER-2: the extended lines' records (v30) ──────────────────────────

    def trainer_checks(self) -> dict[str, dict]:
        """Every stored engine verdict: {epd: {"best", "loss"}} (`trainer_lines.Checks`'s data)."""
        return {r["epd"]: {"best": r["best"], "loss": json.loads(r["loss"])}
                for r in self._conn.execute("SELECT epd, best, loss FROM trainer_engine_checks").fetchall()}

    def put_trainer_checks(self, data: dict[str, dict], depth: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn:
            self._conn.executemany(
                "INSERT INTO trainer_engine_checks (epd, depth, best, loss, at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(epd) DO UPDATE SET depth=excluded.depth, best=excluded.best, loss=excluded.loss, at=excluded.at",
                [(e, depth, v.get("best"), json.dumps(v.get("loss", {}), sort_keys=True), now) for e, v in data.items()])

    def trainer_choices(self, family: str, color: str) -> dict[str, str]:
        return {r[0]: r[1] for r in self._conn.execute(
            "SELECT epd, uci FROM trainer_choices WHERE family=? AND color=?", (family, color)).fetchall()}

    def set_trainer_choice(self, family: str, color: str, epd: str, uci: str | None) -> None:
        with self._conn:
            if uci is None:
                self._conn.execute("DELETE FROM trainer_choices WHERE family=? AND color=? AND epd=?", (family, color, epd))
            else:
                self._conn.execute(
                    "INSERT INTO trainer_choices (family, color, epd, uci, at) VALUES (?,?,?,?,?) "
                    "ON CONFLICT(family, color, epd) DO UPDATE SET uci=excluded.uci, at=excluded.at",
                    (family, color, epd, uci, datetime.now(timezone.utc).isoformat()))

    def trainer_replies(self, family: str) -> str:
        row = self._conn.execute("SELECT replies FROM trainer_opening_prefs WHERE family=?", (family,)).fetchone()
        return row[0] if row else "level"

    def set_trainer_replies(self, family: str, replies: str) -> None:
        if replies not in ("level", "elite"):
            raise ValueError(f"unknown replies: {replies!r}")
        with self._conn:
            self._conn.execute(
                "INSERT INTO trainer_opening_prefs (family, replies, at) VALUES (?,?,?) "
                "ON CONFLICT(family) DO UPDATE SET replies=excluded.replies, at=excluded.at",
                (family, replies, datetime.now(timezone.utc).isoformat()))

    def _schedule_row(self, eco: str, name: str, color: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM opening_line_schedule WHERE eco=? AND name=? AND color=?",
                               (eco, name, color)).fetchone()
        return dict(r) if r else None

    def merge_line_schedules(self, family: str, color: str, into: tuple[str, str],
                             names: list[tuple[str, str]]) -> int:
        """B2: schedule rows on names merged into a line move to its kept name (*into*): the most advanced state kept
        (the higher step, then more clean runs, then fewer lapses) and the earliest due date; each merged row recorded in
        `trainer_line_events` and removed. Returns the rows merged."""
        from zugzwang.core import open_schedule as OS
        rows = [r for r in (self._schedule_row(e, n, color) for e, n in names) if r is not None]
        if not rows:
            return 0
        now = datetime.now(timezone.utc).isoformat()
        keep = self._schedule_row(*into, color)
        allrows = rows + ([keep] if keep else [])
        best = max(allrows, key=lambda r: (int(r["step"]), int(r["clean_runs"]), -int(r["lapses"])))
        due = min(r["due_on"] for r in allrows)
        last = max((r["last_run_at"] for r in allrows if r["last_run_at"]), default=None)
        s = OS.Schedule(step=int(best["step"]), interval_days=int(best["interval_days"]),
                        due_on=date.fromisoformat(due), state=best["state"], lapses=int(best["lapses"]),
                        clean_runs=int(best["clean_runs"]))
        with self._conn:
            for r in rows:
                self._conn.execute(
                    "INSERT INTO trainer_line_events (at, family, color, kind, eco, name, into_eco, into_name, detail) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (now, family, color, "merge", r["eco"], r["name"], into[0], into[1], json.dumps(r, sort_keys=True)))
                self._conn.execute("DELETE FROM opening_line_schedule WHERE eco=? AND name=? AND color=?",
                                   (r["eco"], r["name"], color))
            self._write_schedule((into[0], into[1], color), s, now=now, source=(keep or best)["source"],
                                 last_run_at=last)
        return len(rows)

    def reset_line_schedule(self, family: str, color: str, eco: str, name: str, why: str) -> bool:
        """B4: a line the user's choice changed starts again as New: its schedule row recorded and removed."""
        r = self._schedule_row(eco, name, color)
        if r is None:
            return False
        with self._conn:
            self._conn.execute(
                "INSERT INTO trainer_line_events (at, family, color, kind, eco, name, into_eco, into_name, detail) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(), family, color, "reset", eco, name, None, None,
                 json.dumps({**r, "why": why}, sort_keys=True)))
            self._conn.execute("DELETE FROM opening_line_schedule WHERE eco=? AND name=? AND color=?", (eco, name, color))
        return True

    def trainer_line_events(self) -> list[dict]:
        return [dict(r) for r in self._conn.execute("SELECT * FROM trainer_line_events ORDER BY id").fetchall()]


def _guarded_run(row) -> dict:
    """REAL-FIX C2: a run's row as a dict, its accuracy None when it is not a value in range (the table is append-only, so a bad
    stored one stays; it is never handed on: core/real_repair.py counts it)."""
    d = dict(row)
    if d.get("accuracy") is not None and not real_guard.ok("trainer_accuracy", d["accuracy"]):
        d["accuracy"] = None
    return d

"""Puzzles: the set's import state, selection, rating, attempts, sessions, leaderboard.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import json
import logging
from datetime import datetime, timezone

import zugzwang.config as C
from zugzwang.core import real_guard
from zugzwang.core.db.model import PuzzleRecord


class PuzzlesMixin:
    # ── Puzzle helpers ────────────────────────────────────────────────────────

    def puzzles_imported(self) -> bool:
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key = 'puzzles_imported'"
        ).fetchone()
        return row is not None and row["value"] == "1"

    def mark_puzzles_imported(self, count: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        for key, val in [
            ("puzzles_imported", "1"),
            ("puzzles_imported_at", now),
            ("puzzles_count", str(count)),
        ]:
            self._conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, val)
            )
        self._conn.commit()

    def get_puzzle_rating(self) -> tuple[float, float, float]:
        """Returns (rating, rd, volatility). Inserts default row on first call."""
        row = self._conn.execute(
            "SELECT rating, rd, volatility FROM puzzle_rating WHERE id = 1"
        ).fetchone()
        if row is None:
            now = datetime.now(timezone.utc).isoformat()
            self._conn.execute(
                "INSERT OR IGNORE INTO puzzle_rating"
                " (id, rating, rd, volatility, updated_at) VALUES (1,?,?,?,?)",
                (C.PUZZLE_RATING_DEFAULT, C.PUZZLE_RD_DEFAULT,
                 C.PUZZLE_VOLATILITY_DEFAULT, now),
            )
            self._conn.commit()
            return (C.PUZZLE_RATING_DEFAULT, C.PUZZLE_RD_DEFAULT,
                    C.PUZZLE_VOLATILITY_DEFAULT)
        vals = [row["rating"], row["rd"], row["volatility"]]
        kinds = ("puzzle_rating", "puzzle_rd", "puzzle_volatility")
        if all(real_guard.ok(k, v) for k, v in zip(kinds, vals)):
            return float(vals[0]), float(vals[1]), float(vals[2])
        # ACC-FIX C2: a stored value outside its range is never used or shown. Repaired, as the accuracies are: the rating from the
        # attempt log (the newest rating_after in range), else the start; the deviation and volatility from the start
        bad = [k for k, v in zip(kinds, vals) if not real_guard.ok(k, v)]
        if not real_guard.ok("puzzle_rating", vals[0]):
            last = self._conn.execute(
                "SELECT rating_after FROM puzzle_attempts WHERE rating_after BETWEEN ? AND ? ORDER BY id DESC LIMIT 1",
                real_guard.RANGES["puzzle_rating"]).fetchone()
            vals[0] = float(last[0]) if last else C.PUZZLE_RATING_DEFAULT
        if not real_guard.ok("puzzle_rd", vals[1]):
            vals[1] = C.PUZZLE_RD_DEFAULT
        if not real_guard.ok("puzzle_volatility", vals[2]):
            vals[2] = C.PUZZLE_VOLATILITY_DEFAULT
        logging.getLogger(__name__).warning("puzzle rating repaired: %s out of range", ", ".join(bad))
        self.save_puzzle_rating(*vals)
        # REAL-FIX C3: a lasting mark of this repair (the update that follows moves the row on, so the reset leaves no other trace):
        # core/real_repair.py replays the rating from the attempts at the next start
        self._conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('real_fix_read_repair', ?)",
                           (json.dumps({"at": datetime.now(timezone.utc).isoformat(), "bad": bad}),))
        self._conn.commit()
        return float(vals[0]), float(vals[1]), float(vals[2])

    def save_puzzle_rating(self, rating: float, rd: float, volatility: float) -> None:
        # ACC-FIX C2 (core/real_guard.py): a value outside its range is refused, never stored (the RPC reports it)
        real_guard.check("puzzle_rating", rating, "the puzzle rating", allow_none=False)
        real_guard.check("puzzle_rd", rd, "the puzzle rating's deviation", allow_none=False)
        real_guard.check("puzzle_volatility", volatility, "the puzzle rating's volatility", allow_none=False)
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            "INSERT OR REPLACE INTO puzzle_rating"
            " (id, rating, rd, volatility, updated_at) VALUES (1,?,?,?,?)",
            (rating, rd, volatility, now),
        )
        self._conn.commit()

    def count_puzzles_for_themes(
        self,
        themes: list[str],
        user_rating: float,
        rating_range: int,
    ) -> int:
        lo = int(user_rating - rating_range)
        hi = int(user_rating + rating_range)
        match_str = " ".join(f'"{t}"' for t in themes)
        row = self._conn.execute(
            """
            SELECT COUNT(*) FROM puzzles p
            INNER JOIN puzzle_themes_fts ON p.rowid = puzzle_themes_fts.rowid
            WHERE puzzle_themes_fts MATCH ?
              AND p.rating BETWEEN ? AND ?
            """,
            (match_str, lo, hi),
        ).fetchone()
        return row[0] if row else 0

    def select_puzzles(
        self,
        *,
        user_rating: float,
        rating_range: int,
        themes: list[str] | None = None,
        exclude_recent: int = 200,
        limit: int = 10,
    ) -> list[PuzzleRecord]:
        lo = int(user_rating - rating_range)
        hi = int(user_rating + rating_range)
        if themes:
            match_str = " ".join(f'"{t}"' for t in themes)
            rows = self._conn.execute(
                """
                SELECT p.id, p.fen, p.moves_uci, p.rating, p.rating_deviation, p.themes
                FROM puzzles p
                INNER JOIN puzzle_themes_fts ON p.rowid = puzzle_themes_fts.rowid
                WHERE puzzle_themes_fts MATCH ?
                  AND p.rating BETWEEN ? AND ?
                  AND p.id NOT IN (
                      SELECT puzzle_id FROM puzzle_attempts
                      ORDER BY attempted_at DESC LIMIT ?
                  )
                ORDER BY RANDOM()
                LIMIT ?
                """,
                (match_str, lo, hi, exclude_recent, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT id, fen, moves_uci, rating, rating_deviation, themes
                FROM puzzles
                WHERE rating BETWEEN ? AND ?
                  AND id NOT IN (
                      SELECT puzzle_id FROM puzzle_attempts
                      ORDER BY attempted_at DESC LIMIT ?
                  )
                ORDER BY RANDOM()
                LIMIT ?
                """,
                (lo, hi, exclude_recent, limit),
            ).fetchall()
        return [
            PuzzleRecord(
                id=r["id"],
                fen=r["fen"],
                moves_uci=r["moves_uci"].split(),
                rating=r["rating"],
                rating_deviation=r["rating_deviation"],
                themes=r["themes"],
            )
            for r in rows
        ]

    def save_puzzle_attempt(
        self,
        *,
        puzzle_id: str,
        session_id: int | None,
        mode: str,
        solved: bool,
        failed: bool,
        used_hint: bool,
        gave_up: bool,
        solve_time_s: float | None,
        rating_before: float | None,
        rating_after: float | None,
    ) -> int:
        real_guard.check("solve_time_s", solve_time_s, "a puzzle attempt's time")      # ACC-FIX C2
        real_guard.check("puzzle_rating", rating_before, "a puzzle attempt's rating before")
        real_guard.check("puzzle_rating", rating_after, "a puzzle attempt's rating after")
        cur = self._conn.execute(
            """
            INSERT INTO puzzle_attempts
                (puzzle_id, session_id, mode, attempted_at, solved, failed,
                 used_hint, gave_up, solve_time_s, rating_before, rating_after)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                puzzle_id, session_id, mode,
                datetime.now(timezone.utc).isoformat(),
                int(solved), int(failed), int(used_hint), int(gave_up),
                solve_time_s, rating_before, rating_after,
            ),
        )
        self._conn.commit()
        return cur.lastrowid

    def save_puzzle_session(self, *, mode: str, time_limit_s: int | None) -> int:
        cur = self._conn.execute(
            "INSERT INTO puzzle_sessions (mode, started_at, time_limit_s) VALUES (?,?,?)",
            (mode, datetime.now(timezone.utc).isoformat(), time_limit_s),
        )
        self._conn.commit()
        return cur.lastrowid

    def update_puzzle_session(
        self, session_id: int, *, score: int, peak_rating: int | None = None
    ) -> None:
        self._conn.execute(
            "UPDATE puzzle_sessions SET ended_at=?, score=?, peak_rating=? WHERE id=?",
            (datetime.now(timezone.utc).isoformat(), score, peak_rating, session_id),
        )
        self._conn.commit()

    def get_leaderboard(
        self, mode: str, time_limit_s: int | None, limit: int = 10
    ) -> tuple[list[tuple[int, str]], int]:
        """Return (entries, new_rank) for the given board.

        entries: [(score, formatted_date), …] sorted by score DESC.
        new_rank: 0-indexed position of the most-recently-ended session in that
                  list, or -1 if it didn't make the top-N.
        """
        if time_limit_s is None:
            where  = "mode=? AND time_limit_s IS NULL"
            params = (mode,)
        else:
            where  = "mode=? AND time_limit_s=?"
            params = (mode, time_limit_s)

        recent = self._conn.execute(
            f"SELECT id FROM puzzle_sessions WHERE {where} AND ended_at IS NOT NULL"
            " ORDER BY ended_at DESC LIMIT 1",
            params,
        ).fetchone()
        recent_id = recent["id"] if recent else None

        rows = self._conn.execute(
            f"""SELECT id, score, started_at FROM puzzle_sessions
                WHERE {where} AND ended_at IS NOT NULL
                ORDER BY score DESC, started_at ASC LIMIT ?""",
            params + (limit,),
        ).fetchall()

        entries: list[tuple[int, str]] = []
        new_rank = -1
        for i, r in enumerate(rows):
            try:
                dt = datetime.fromisoformat(r["started_at"])
                date_str = dt.strftime("%b %d, %Y")
            except (ValueError, TypeError):
                date_str = str(r["started_at"])[:10]
            entries.append((r["score"], date_str))
            if r["id"] == recent_id:
                new_rank = i

        return entries, new_rank

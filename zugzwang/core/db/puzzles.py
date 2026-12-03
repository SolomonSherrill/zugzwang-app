"""Puzzles: the set's import state, selection, rating, attempts, sessions, leaderboard.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

from datetime import datetime, timezone

import zugzwang.config as C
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
        return float(row["rating"]), float(row["rd"]), float(row["volatility"])

    def save_puzzle_rating(self, rating: float, rd: float, volatility: float) -> None:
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

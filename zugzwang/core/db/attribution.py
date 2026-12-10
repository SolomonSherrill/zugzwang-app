"""Which games are the user's own (attribution) and the SQL that filters on it.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import logging

logger = logging.getLogger("zugzwang.core.database")  # the name these log lines have always carried


class AttributionMixin:
    # ── Attribution (FIXPLAN O5) ────────────────────────────────────────────────

    @property
    def attribution_migrated(self) -> bool:
        """Whether `migrate_attribution` has run: `player_color` nullable and
        `games.not_owner` present. Probed, not cached, so it is right immediately
        after the migration on this connection."""
        cols = {r[1]: r for r in self._conn.execute("PRAGMA table_info(games)")}
        return "not_owner" in cols and not cols["player_color"][3]

    def _not_foreign_sql(self, alias: str = "g") -> str:
        """A WHERE term excluding games marked not the user's; `1` before the migration."""
        return f"{alias}.not_owner = 0" if self.attribution_migrated else "1"

    def mine_sql(self, alias: str = "g") -> str:
        """UX-2 C: a WHERE term keeping only the games he marked his ("This is my game", `games.mine`, v36). Every
        read-write open adds the column (`_migrate_v36`); a read-only handle on a database no v36 connection has opened
        reads `1`. Probed, as `attribution_migrated` is."""
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(games)")}
        return f"{alias}.mine = 1" if "mine" in cols else "1"

    def _owned_sql(self, alias: str = "g") -> str:
        """A WHERE term keeping only the user's games with a known side — what every
        aggregate about the user reads. Before the attribution migration only `mine`
        (UX-2 C) is tested."""
        mine = self.mine_sql(alias)
        if not self.attribution_migrated:
            return mine
        return f"({alias}.not_owner = 0 AND {alias}.player_color IS NOT NULL AND {mine})"

    def migrate_attribution(self) -> bool:
        """Let `player_color` be NULL (unknown) and add `games.not_owner`.

        **Deliberately not in `_apply_schema`.** Every other migration runs on every
        open; this one rebuilds the `games` table, and the owner ruled that it does
        not run unattended (2026-10-22). It runs when called — by the owner, with a
        backup taken first. Idempotent: returns False if already applied.

        SQLite cannot drop NOT NULL in place, so the table is rebuilt (as v11 was for
        `best_uci`): create, copy every row and column, drop, rename. Foreign keys
        from `analysis_runs` name `games` and follow the rename; `foreign_key_check`
        must come back empty, or the transaction is rolled back.
        """
        if self.attribution_migrated:
            return False
        before = self._conn.execute("SELECT COUNT(*) FROM games").fetchone()[0]
        self._conn.commit()
        self._conn.execute("PRAGMA foreign_keys=off")
        try:
            self._conn.executescript("""
                BEGIN;
                CREATE TABLE games_new (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    played_at      TEXT    NOT NULL,
                    player_color   TEXT,
                    skill_level    INTEGER NOT NULL,
                    result         TEXT    NOT NULL,
                    termination    TEXT    NOT NULL,
                    move_count     INTEGER NOT NULL,
                    opening_eco    TEXT,
                    opening_name   TEXT,
                    pgn            TEXT    NOT NULL,
                    final_fen      TEXT    NOT NULL,
                    source         TEXT    NOT NULL DEFAULT 'local',
                    external_id    TEXT,
                    speed          TEXT,
                    rated          INTEGER,
                    ladder_version INTEGER,
                    not_owner      INTEGER NOT NULL DEFAULT 0,
                    start_white_rating INTEGER,
                    start_black_rating INTEGER,
                    start_white_est    INTEGER,
                    start_black_est    INTEGER,
                    mine           INTEGER NOT NULL DEFAULT 1,
                    external_uuid  TEXT
                );
                INSERT INTO games_new
                    (id, played_at, player_color, skill_level, result, termination,
                     move_count, opening_eco, opening_name, pgn, final_fen, source,
                     external_id, speed, rated, ladder_version, start_white_rating,
                     start_black_rating, start_white_est, start_black_est, mine, external_uuid)
                SELECT id, played_at, player_color, skill_level, result, termination,
                       move_count, opening_eco, opening_name, pgn, final_fen, source,
                       external_id, speed, rated, ladder_version, start_white_rating,
                       start_black_rating, start_white_est, start_black_est, mine, external_uuid
                FROM games;
                DROP TABLE games;
                ALTER TABLE games_new RENAME TO games;
                CREATE INDEX IF NOT EXISTS idx_games_played_at ON games(played_at DESC);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_games_external
                    ON games(source, external_id) WHERE external_id IS NOT NULL;
                CREATE UNIQUE INDEX IF NOT EXISTS idx_games_external_uuid
                    ON games(source, external_uuid) WHERE external_uuid IS NOT NULL;
            """)
            bad = self._conn.execute("PRAGMA foreign_key_check").fetchall()
            after = self._conn.execute("SELECT COUNT(*) FROM games").fetchone()[0]
            if bad or after != before:
                self._conn.execute("ROLLBACK")
                raise RuntimeError(f"attribution migration rolled back: {len(bad)} "
                                   f"foreign-key violations, {before} -> {after} games")
            self._conn.execute("COMMIT")
        finally:
            self._conn.execute("PRAGMA foreign_keys=on")
        logger.info("attribution migration applied: %d games", before)
        return True

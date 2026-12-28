"""The schema's migrations, v3 to v37, in version order; _apply_schema runs them on every open.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import json
import logging
from datetime import date, datetime, timezone
from zugzwang.core.db.model import rated_from_pgn, speed_from_pgn
from zugzwang.core.db.schema import PUZZLE_COLUMNS, SCHEMA_VERSION, _SCHEMA

logger = logging.getLogger("zugzwang.core.database")  # the name these log lines have always carried


class MigrationsMixin:
    def _apply_schema(self) -> None:
        self._conn.executescript(_SCHEMA)
        self._migrate_v3()
        self._migrate_v4()
        self._migrate_v5()
        self._migrate_v6()
        self._migrate_v7()
        self._migrate_v8()
        self._migrate_v9()
        self._migrate_v10()
        self._migrate_v11()
        self._migrate_v12()
        self._migrate_v13()
        self._migrate_v14()
        self._migrate_v15()
        self._migrate_v16()
        self._migrate_v17()
        self._migrate_v18()
        self._migrate_v19()
        self._migrate_v20()
        self._migrate_v21()
        self._migrate_v22()
        self._migrate_v23()
        self._migrate_v24()
        self._migrate_v25()
        self._migrate_v26()
        self._migrate_v27()
        self._migrate_v28()
        self._migrate_v29()
        self._migrate_v30()
        self._migrate_v31()
        # v31 is OPEN-6's (the repertoire); COACH-3 takes v32
        self._migrate_v32()
        # FIX-1 B takes v33 (Practice items retired when the fixed rules no longer make them)
        self._migrate_v33()
        # CHECK-1 B5 takes v34 (Check my line's kept checks)
        self._migrate_v34()
        # LEVEL-1 C takes v35 (Maia's probabilities per move of his)
        self._migrate_v35()
        # UX-2 C takes v36 ("This is my game": games.mine)
        self._migrate_v36()
        # SYNC-FIX takes v37 (Chess.com's game UUID: games.external_uuid)
        self._migrate_v37()
        # BRIL-6 takes v38 (the depth-22 answers of the rules D and M: move_analyses.deep_json)
        self._migrate_v38()
        # Stamped last, and overwritten rather than inserted-if-absent: the old
        # `INSERT OR IGNORE` meant the first value a database ever received was
        # the only one it ever had. On the live database that value was '1',
        # eleven migrations behind the schema actually present.
        self._conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        self._conn.commit()

    def _migrate_v3(self) -> None:
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(analysis_runs)").fetchall()
        }
        if "white_accuracy" not in cols:
            self._conn.execute(
                "ALTER TABLE analysis_runs ADD COLUMN white_accuracy REAL"
            )
        if "black_accuracy" not in cols:
            self._conn.execute(
                "ALTER TABLE analysis_runs ADD COLUMN black_accuracy REAL"
            )

    def _migrate_v4(self) -> None:
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(games)").fetchall()
        }
        if "source" not in cols:
            self._conn.execute(
                "ALTER TABLE games ADD COLUMN source TEXT NOT NULL DEFAULT 'local'"
            )

    def _migrate_v5(self) -> None:
        # A pre-v5 `puzzles` stub in the main database (no `rating_deviation`) held nothing worth
        # keeping (the set is re-imported): it is dropped. Since COACH-1 F (v22) the full table and its
        # FTS5 theme index live in the puzzle file (`_attach_puzzles`), never in main.
        if not self._main_has_puzzles():
            return
        cols = {row[1] for row in self._conn.execute("PRAGMA main.table_info(puzzles)").fetchall()}
        if "rating_deviation" not in cols:
            self._conn.execute("DROP TABLE IF EXISTS main.puzzle_themes_fts")
            self._conn.execute("DROP TABLE main.puzzles")

    def _migrate_v6(self) -> None:
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()
        }
        if "lines_json" not in cols:
            self._conn.execute("ALTER TABLE move_analyses ADD COLUMN lines_json TEXT")

    def _migrate_v7(self) -> None:
        # Platform-sync dedup: external_id holds the source platform's game id
        # (e.g. Lichess game id). NULL for locally-played games.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(games)").fetchall()
        }
        if "external_id" not in cols:
            self._conn.execute("ALTER TABLE games ADD COLUMN external_id TEXT")
        self._conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_games_external"
            " ON games(source, external_id) WHERE external_id IS NOT NULL"
        )

    def _migrate_v8(self) -> None:
        # Time-control speed bucket (bullet/blitz/rapid/classical) for insights
        # filtering, derived from each game's PGN TimeControl header.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(games)").fetchall()
        }
        if "speed" in cols:
            return
        self._conn.execute("ALTER TABLE games ADD COLUMN speed TEXT")
        for row in self._conn.execute("SELECT id, pgn FROM games").fetchall():
            speed = speed_from_pgn(row["pgn"])
            if speed:
                self._conn.execute(
                    "UPDATE games SET speed=? WHERE id=?", (speed, row["id"])
                )

    def _migrate_v9(self) -> None:
        # Rated vs. casual flag (1/0/NULL) for insights filtering, derived from
        # each game's PGN headers. Mirrors the v8 speed backfill.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(games)").fetchall()
        }
        if "rated" in cols:
            return
        self._conn.execute("ALTER TABLE games ADD COLUMN rated INTEGER")
        for row in self._conn.execute("SELECT id, pgn FROM games").fetchall():
            rated = rated_from_pgn(row["pgn"])
            if rated is not None:
                self._conn.execute(
                    "UPDATE games SET rated=? WHERE id=?", (int(rated), row["id"])
                )

    def _migrate_v10(self) -> None:
        # Which classifier produced a run's labels. Nullable on purpose: NULL
        # means "written before versioning existed", which is a different claim
        # from any version number and is what every existing row honestly is.
        # No backfill here — stamping a version is the reclassification's job,
        # not the migration's, and a migration that guessed would erase the one
        # signal telling us which rows have not been through it yet.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(analysis_runs)").fetchall()
        }
        if "classifier_version" not in cols:
            self._conn.execute(
                "ALTER TABLE analysis_runs ADD COLUMN classifier_version INTEGER"
            )

    def _migrate_v11(self) -> None:
        # Let `best_uci` hold NULL, so "no best move was established" stops being
        # spelled `''` — a value that slices into `[NaN, NaN]` in the UI (W6) and
        # is indistinguishable from a real answer to the type system.
        #
        # SQLite cannot drop a NOT NULL constraint in place, so this rebuilds the
        # table. Cheap: `move_analyses` is ~48 MB of a 1.5 GB database, the rest
        # being puzzles. Existing `''` rows are deliberately *not* rewritten —
        # `load_move_analyses` normalises them on read, which keeps every stored
        # row exactly as whatever wrote it left it.
        info = self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()
        best = next((r for r in info if r[1] == "best_uci"), None)
        if best is None or not best[3]:  # r[3] is "notnull"
            return
        self._conn.executescript("""
            PRAGMA foreign_keys=off;
            BEGIN;
            CREATE TABLE move_analyses_new (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id            INTEGER NOT NULL
                                  REFERENCES analysis_runs(id) ON DELETE CASCADE,
                ply               INTEGER NOT NULL,
                fen_before        TEXT    NOT NULL,
                played_uci        TEXT    NOT NULL,
                best_uci          TEXT,
                pv_uci            TEXT    NOT NULL,
                score_before_cp   INTEGER,
                score_before_mate INTEGER,
                score_after_cp    INTEGER,
                score_after_mate  INTEGER,
                second_best_uci   TEXT,
                second_best_cp    INTEGER,
                second_best_mate  INTEGER,
                classification    TEXT    NOT NULL,
                is_book           INTEGER NOT NULL DEFAULT 0,
                lines_json        TEXT,
                UNIQUE(run_id, ply)
            );
            INSERT INTO move_analyses_new SELECT
                id, run_id, ply, fen_before, played_uci, best_uci, pv_uci,
                score_before_cp, score_before_mate, score_after_cp,
                score_after_mate, second_best_uci, second_best_cp,
                second_best_mate, classification, is_book, lines_json
            FROM move_analyses;
            DROP TABLE move_analyses;
            ALTER TABLE move_analyses_new RENAME TO move_analyses;
            CREATE INDEX IF NOT EXISTS idx_move_analyses_run ON move_analyses(run_id);
            COMMIT;
            PRAGMA foreign_keys=on;
        """)

    def _migrate_v12(self) -> None:
        # Which level→Elo ladder a locally-played game's `skill_level` was chosen
        # on (F5 replaced it). Nullable with no backfill, for the same reason as
        # v10's classifier_version: NULL means "played before this was recorded",
        # which is a different and weaker claim than any version number. Stamping
        # existing rows with 1 would assert they used today's ladder, and stamping
        # them 0 would assert they all used the piecewise one — neither is
        # knowable, since the database predates the repository.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(games)").fetchall()
        }
        if "ladder_version" not in cols:
            self._conn.execute(
                "ALTER TABLE games ADD COLUMN ladder_version INTEGER"
            )

    def _migrate_v13(self) -> None:
        # Where a ply's scores came from when it was not this run's own engine
        # (F4b-index). NULL means the run's engine, which every row written by
        # analysis is: `save_move_analysis` never sets it, so "Re-analyse"
        # (which replaces the whole run) drops any other source by construction.
        # The F4b-index backfill writes a versioned value such as
        # 'lichess-index-v1'; provenance for that value lives in `meta`.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()
        }
        if "score_source" not in cols:
            self._conn.execute(
                "ALTER TABLE move_analyses ADD COLUMN score_source TEXT"
            )

    def _migrate_v14(self) -> None:
        # VAL-DEATH: a run counts only once complete. `completed_at` is set in the
        # transaction that writes the summary (`complete_analysis_run`), and every
        # reader ignores a run without it.
        #
        # Existing runs are stamped by measurement, not assumed: complete (with its
        # `created_at`, the best time on record) exactly when its stored plies are its
        # PGN's plies, 0..n-1 each once. The ones a dead engine cut short stay NULL
        # and are not rewritten — readers stop showing them and sync re-analyses their
        # games. What the backfill found is recorded in `meta`.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(analysis_runs)").fetchall()
        }
        if "completed_at" in cols:
            return
        self._conn.execute("ALTER TABLE analysis_runs ADD COLUMN completed_at TEXT")
        short = {a.run_id for a in self.audit_run_completeness()}
        total = 0
        for (run_id,) in self._conn.execute("SELECT id FROM analysis_runs").fetchall():
            total += 1
            if run_id not in short:
                self._conn.execute(
                    "UPDATE analysis_runs SET completed_at = created_at WHERE id = ?",
                    (run_id,))
        self._conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('completed_at_backfill', ?)",
            (json.dumps({
                "at": datetime.now(timezone.utc).isoformat(),
                "rule": "complete iff stored plies are exactly 0..n-1, n = pgn_ply_count",
                "runs": total, "complete": total - len(short), "incomplete": len(short),
            }),),
        )

    def _migrate_v15(self) -> None:
        # The top lines of a game's final position (STORE-FINALPLY), so the last move
        # has a stored refutation like every other. Nullable, no backfill: NULL means
        # "analysed before this was stored", which a fresh analysis replaces.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(analysis_runs)").fetchall()
        }
        if "final_lines_json" not in cols:
            self._conn.execute("ALTER TABLE analysis_runs ADD COLUMN final_lines_json TEXT")

    def _migrate_v16(self) -> None:
        # What produced a run (RUN-PROVENANCE, `core/provenance.py`): binary hash,
        # threads, depth, commit, and whether an opening book was loaded. Nullable, no
        # backfill: NULL means "written before provenance existed", and nothing about
        # an old row's engine or book can be recovered after the fact.
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(analysis_runs)").fetchall()
        }
        if "provenance_json" not in cols:
            self._conn.execute("ALTER TABLE analysis_runs ADD COLUMN provenance_json TEXT")

    def _migrate_v17(self) -> None:
        # Classifier version 3 (CLS-V3-1): `score_after_*` becomes the depth-14 score of
        # the position the move created, and the after-move search it replaces is kept
        # here. Nullable, no backfill: NULL means "labelled before version 3", where
        # `score_after_*` still holds that search (`labelling.search_after`).
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()
        }
        for col in ("after_search_cp", "after_search_mate"):
            if col not in cols:
                self._conn.execute(f"ALTER TABLE move_analyses ADD COLUMN {col} INTEGER")

    def _migrate_v18(self) -> None:
        # Owner ruling T8 (2026-11-12, CLS-V3-T8): `hard_only_move`, 0/1, the internal
        # property behind the critical-move miss, kept for the game report. Nullable, no
        # backfill: NULL means "labelled before it existed".
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()
        }
        if "hard_only_move" not in cols:
            self._conn.execute("ALTER TABLE move_analyses ADD COLUMN hard_only_move INTEGER")

    def _migrate_v19(self) -> None:
        # R6 (PATTERNS.md §6a; the orchestrator's storage decision, 2026-11-13): each
        # complete run's report facts for the Insights patterns card, keyed by run and a
        # facts version. Additive; filled at run completion and by
        # tools/backfill_pattern_facts.py. A row counts only while its classifier_version
        # is the run's (a relabel makes it stale).
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS pattern_facts (
                run_id             INTEGER NOT NULL
                                   REFERENCES analysis_runs(id) ON DELETE CASCADE,
                facts_version      INTEGER NOT NULL,
                classifier_version INTEGER,
                rule_version       INTEGER,
                computed_at        TEXT NOT NULL,
                facts_json         TEXT NOT NULL,
                PRIMARY KEY (run_id, facts_version)
            )""")

    def _migrate_v20(self) -> None:
        # FRIENDS-1 (FRIENDS.md rulings G1, G5): friends' public games, stored apart from the
        # user's own (`games`), never read by Games or Insights. Additive: two new tables.
        # `friend_players`: one row per (site, username) fetched, with how far back and when.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS friend_players (
                site        TEXT NOT NULL,
                username    TEXT NOT NULL COLLATE NOCASE,
                fetched_at  TEXT,
                oldest      TEXT,
                complete    INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (site, username)
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS friend_games (
                id          INTEGER PRIMARY KEY,
                site        TEXT NOT NULL,
                platform_id TEXT NOT NULL,
                player      TEXT NOT NULL COLLATE NOCASE,
                white       TEXT,
                black       TEXT,
                white_elo   INTEGER,
                black_elo   INTEGER,
                result      TEXT,
                time_control TEXT,
                base_s      INTEGER,
                inc_s       INTEGER,
                speed       TEXT,
                rated       INTEGER,
                termination TEXT,
                ended_at    TEXT,
                eco         TEXT,
                opening     TEXT,
                first_move  TEXT,
                pgn         TEXT NOT NULL,
                UNIQUE (site, platform_id, player)
            )""")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS friend_games_player ON friend_games(site, player, ended_at)")

    def _migrate_v21(self) -> None:
        # FRIENDS-2 (rulings G2, R1-R3): games against friends are stored in `games` with the
        # "friends" source; their ratings at the game's start go in four new columns, apart from the
        # real rating fields, NULL when unknown. Additive.
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(games)")}
        for name in ("start_white_rating", "start_black_rating", "start_white_est", "start_black_est"):
            if name not in cols:
                self._conn.execute(f"ALTER TABLE games ADD COLUMN {name} INTEGER")

    def _migrate_v22(self) -> None:
        # COACH-1 F: the puzzle set moves out of the main database into its own file (pz), copied row
        # for row; no download. The user's rating, attempts and sessions are other tables and stay.
        # Skipped, and tried again at the next open, when the disk lacks room for the copy; until
        # then reads find main's table first (SQLite's name lookup) and nothing changes for the user.
        if not self._main_has_puzzles():
            return
        import shutil
        import time as _time
        need = int(self.path.stat().st_size * 1.1) if self.path.exists() else 0
        if shutil.disk_usage(self.path.parent).free < need:
            logger.warning("puzzles stay in the main database for now: %d bytes free, %d needed",
                           shutil.disk_usage(self.path.parent).free, need)
            return
        t0 = _time.monotonic()
        before = self.path.stat().st_size
        cols = {r[1] for r in self._conn.execute("PRAGMA main.table_info(puzzles)")}
        moved = 0
        if "rating_deviation" in cols and not self._conn.execute(
                "SELECT 1 FROM pz.puzzles LIMIT 1").fetchone():
            self._conn.execute(f"INSERT OR IGNORE INTO pz.puzzles ({PUZZLE_COLUMNS}) "
                               f"SELECT {PUZZLE_COLUMNS} FROM main.puzzles")
            moved = self._conn.execute("SELECT count(*) FROM pz.puzzles").fetchone()[0]
            self._conn.execute("INSERT INTO pz.puzzle_themes_fts(puzzle_themes_fts) VALUES('rebuild')")
        self._conn.execute("DROP TABLE IF EXISTS main.puzzle_themes_fts")
        self._conn.execute("DROP TABLE IF EXISTS main.puzzles_new")
        self._conn.execute("DROP TABLE main.puzzles")
        self._conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('puzzles_moved', ?)",
            (json.dumps({"at": datetime.now(timezone.utc).isoformat(), "rows": moved,
                         "copy_s": round(_time.monotonic() - t0, 1), "main_bytes_before": before}),))
        self._vacuum_pending = True

    def _migrate_v23(self) -> None:
        # COACH-1 C: the coach's moments per complete run (core/coach.py), stored as JSON and
        # recomputed when the coach's or the themes' version changes; written by the sidecar's
        # refill (on the analysis thread: the null-move searches) and read by the Coach page and the
        # game report. Additive: one new table.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS coach_moments (
                run_id         INTEGER PRIMARY KEY REFERENCES analysis_runs(id) ON DELETE CASCADE,
                coach_version  INTEGER NOT NULL,
                themes_version INTEGER NOT NULL,
                moments_json   TEXT    NOT NULL,
                computed_at    TEXT    NOT NULL
            )""")

    def _migrate_v24(self) -> None:
        # COACH-2 C (rulings CP1, 1, 5, 6; core/practice.py): Practice. `practice_items`: a missed moment of the user's
        # (once, by game and ply) or a transfer probe (once, by puzzle). `practice_attempts`: the attempt log,
        # APPEND-ONLY (the triggers refuse UPDATE and DELETE); the scheduler's state is derived from it, never stored.
        # Additive: two new tables, two triggers.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS practice_items (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                source        TEXT    NOT NULL,          -- 'game' | 'probe'
                kind          TEXT    NOT NULL,          -- 'find' | 'threat'
                theme         TEXT    NOT NULL,
                grp           TEXT    NOT NULL,          -- 'chance:<theme>' | 'threat:<theme>' | 'probe:<theme>'
                fen           TEXT    NOT NULL,
                answer_uci    TEXT    NOT NULL,
                line_json     TEXT,
                played_uci    TEXT,
                opp_uci       TEXT,
                opp_label     TEXT,
                threat_fen    TEXT,
                game_id       INTEGER,
                game_key      TEXT,
                ply           INTEGER,
                played_at     TEXT,
                opponent      TEXT,
                puzzle_id     TEXT,
                puzzle_rating INTEGER,
                created_at    TEXT    NOT NULL,
                UNIQUE (source, game_key, ply, kind),
                UNIQUE (puzzle_id)
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS practice_attempts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id     INTEGER NOT NULL REFERENCES practice_items(id),
                kind        TEXT    NOT NULL,
                source      TEXT    NOT NULL,
                at          TEXT    NOT NULL,            -- UTC, ISO 8601
                answer_uci  TEXT,                        -- NULL when the answer was shown without a move
                correct     INTEGER NOT NULL,
                time_ms     INTEGER,
                hint        INTEGER NOT NULL DEFAULT 0,
                revealed    INTEGER NOT NULL DEFAULT 0,
                loss        REAL,                        -- the judge's win-probability loss (Try it's)
                session     TEXT
            )""")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_practice_attempts_item ON practice_attempts(item_id)")
        self._conn.execute("""
            CREATE TRIGGER IF NOT EXISTS practice_attempts_append_only_u BEFORE UPDATE ON practice_attempts
            BEGIN SELECT RAISE(ABORT, 'practice_attempts is append-only'); END""")
        self._conn.execute("""
            CREATE TRIGGER IF NOT EXISTS practice_attempts_append_only_d BEFORE DELETE ON practice_attempts
            BEGIN SELECT RAISE(ABORT, 'practice_attempts is append-only'); END""")

    def _migrate_v25(self) -> None:
        # BRIL-2 B (owner, 2026-11-26): BR-F's depth-22 verification result per candidate ply
        # (`MoveAnalysis.verify_*`), so a label stays a function of stored data. Nullable, no
        # backfill: NULL `verify_depth` means "not searched".
        cols = {
            row[1]
            for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()
        }
        for col in ("verify_cp", "verify_mate", "verify_depth"):
            if col not in cols:
                self._conn.execute(f"ALTER TABLE move_analyses ADD COLUMN {col} INTEGER")

    def _migrate_v26(self) -> None:
        # BRIL-3 C (owner, 2026-11-27): M1's proof per brilliant ply (`avoids_mate_depth`, NULL: not searched;
        # `avoids_mate_json`, core/brilliant_backfill.only_move_proof) and the brilliant backfill's key per run
        # (`analysis_runs.brilliant_backfill`, "<classifier version>.<backfill version>"; NULL: not backfilled). Both
        # die with their run. Additive, nullable, no backfill here: the app's job fills them.
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()}
        if "avoids_mate_depth" not in cols:
            self._conn.execute("ALTER TABLE move_analyses ADD COLUMN avoids_mate_depth INTEGER")
        if "avoids_mate_json" not in cols:
            self._conn.execute("ALTER TABLE move_analyses ADD COLUMN avoids_mate_json TEXT")
        rcols = {row[1] for row in self._conn.execute("PRAGMA table_info(analysis_runs)").fetchall()}
        if "brilliant_backfill" not in rcols:
            self._conn.execute("ALTER TABLE analysis_runs ADD COLUMN brilliant_backfill TEXT")

    def _migrate_v27(self) -> None:
        # TIMELINE-1 B (owner, 2026-11-29; TIMELINE.md): the tactical event record per complete run (core/timeline.py),
        # recomputed when TIMELINE_VERSION, the coach's or the themes' version changes, or the run's coach moments are
        # recomputed; written by the sidecar's background refill, never read by a screen. And the coach's null-move
        # search results (owner decision 1): `coach_moments.null_json`, NULL on a row computed before it ("not kept").
        # Additive: one nullable column, three new tables, each dying with its run.
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(coach_moments)").fetchall()}
        if "null_json" not in cols:
            self._conn.execute("ALTER TABLE coach_moments ADD COLUMN null_json TEXT")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS timeline_runs (
                run_id            INTEGER PRIMARY KEY REFERENCES analysis_runs(id) ON DELETE CASCADE,
                timeline_version  INTEGER NOT NULL,
                coach_version     INTEGER NOT NULL,
                themes_version    INTEGER NOT NULL,
                coach_computed_at TEXT    NOT NULL,   -- the coach row's computed_at it was read from
                ideas             INTEGER NOT NULL,
                events            INTEGER NOT NULL,
                computed_at       TEXT    NOT NULL
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS timeline_ideas (
                run_id       INTEGER NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
                idea_key     TEXT    NOT NULL,         -- stable within the run (TIMELINE.md "Idea identity")
                side         TEXT    NOT NULL,         -- 'white' | 'black': the beneficiary
                themes_json  TEXT    NOT NULL,
                targets_json TEXT    NOT NULL,
                exec_square  TEXT,
                exec_piece   TEXT,
                value        REAL    NOT NULL,         -- pawns at stake (0 for a mate)
                mate         INTEGER NOT NULL,
                line         TEXT    NOT NULL,         -- the execution line, UCI, space-separated
                follow_up    TEXT    NOT NULL,
                fen          TEXT    NOT NULL,
                source_json  TEXT    NOT NULL,         -- {run, ply, rank, source}
                PRIMARY KEY (run_id, idea_key)
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS timeline_events (
                run_id             INTEGER NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
                seq                INTEGER NOT NULL,
                idea_key           TEXT    NOT NULL,
                kind               TEXT    NOT NULL,   -- SET_UP AVAILABLE UNADDRESSED PARRIED EXPLOITED MISSED LAPSED
                ply                INTEGER NOT NULL,
                side               TEXT    NOT NULL,   -- the side moving at that ply
                actor              TEXT,               -- SET_UP: 'set_up_by' | 'allowed_by'
                completes          INTEGER NOT NULL DEFAULT 0,
                certainty          TEXT    NOT NULL,
                detector_version   INTEGER NOT NULL,
                preconditions_json TEXT    NOT NULL,
                evidence_json      TEXT    NOT NULL,
                PRIMARY KEY (run_id, seq)
            )""")
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_timeline_events_kind ON timeline_events(kind, ply)")

    def _migrate_v28(self) -> None:
        # FIX-B11 (owner, 2026-11-29 23:48; COACH.md "FIX-B11", BRILLIANT.md "FIX-B11 — BR-H"). Additive, nullable, no backfill:
        # - `coach_moments.inputs_fp`: the fingerprint of everything the coach read from the run's rows
        #   (`coach_input_fingerprints`); a row whose fingerprint differs from its rows' now is recomputed (W32). NULL: not
        #   recorded (read as differing).
        # - `move_analyses.declined_json`: BR-H's depth-22 searches of each capture of the offered piece ({capture uci: [cp,
        #   mate, pv]}), written by the analysis loop only with `BRILLIANT_DECLINED` on; NULL: not searched.
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(coach_moments)").fetchall()}
        if "inputs_fp" not in cols:
            self._conn.execute("ALTER TABLE coach_moments ADD COLUMN inputs_fp TEXT")
        mcols = {row[1] for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()}
        if "declined_json" not in mcols:
            self._conn.execute("ALTER TABLE move_analyses ADD COLUMN declined_json TEXT")

    def _migrate_v29(self) -> None:
        # OPEN-2 B (ruling 22c; DESIGN.md "OPEN-2: Learn, Test, Review and the schedule"; core/open_schedule.py):
        # - `opening_line_schedule`: per line (ECO + name) and colour, its place on the review schedule (step, interval,
        #   due date as YYYY-MM-DD, the stored level 'learning' | 'learned', lapses, clean runs).
        # - `opening_trainer_runs`: every finished run (Learn, Test, Review), append-only (triggers): mode, time, the
        #   user's moves, wrong moves, hints, the run's own accuracy (NULL for Learn), the result, and the schedule's
        #   due date and interval before and after it. It closes ruling 18's note (no run's own accuracy was stored).
        # Additive. Today's records are mapped once, when the schedule's table is first made (probed in sqlite_master):
        # mastered lines start Learned with their first reviews spread over seven days, every other line Learning, due
        # today (`open_schedule.mapped`); nothing in the progress or completions tables is changed.
        had = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='opening_line_schedule'").fetchone() is not None
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS opening_line_schedule (
                eco           TEXT    NOT NULL,
                name          TEXT    NOT NULL,
                color         TEXT    NOT NULL,
                step          INTEGER NOT NULL,
                interval_days INTEGER NOT NULL,
                due_on        TEXT    NOT NULL,         -- YYYY-MM-DD, the machine's calendar day
                state         TEXT    NOT NULL,         -- 'learning' | 'learned' (Due is read against today)
                lapses        INTEGER NOT NULL DEFAULT 0,
                clean_runs    INTEGER NOT NULL DEFAULT 0,
                last_run_at   TEXT,
                created_at    TEXT    NOT NULL,
                source        TEXT    NOT NULL,         -- 'mapped' (migration v29) | 'learn' | 'test' | 'review'
                PRIMARY KEY (eco, name, color)
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS opening_trainer_runs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                eco             TEXT    NOT NULL,
                name            TEXT    NOT NULL,
                color           TEXT    NOT NULL,
                mode            TEXT    NOT NULL,       -- 'learn' | 'test' | 'review'
                accept          TEXT,                   -- Test's Accept: 'line' | 'popular' | 'any'
                replies         TEXT,                   -- Test's Replies: 'varied' | 'random' | 'pinned'
                at              TEXT    NOT NULL,       -- ISO time, UTC
                on_day          TEXT    NOT NULL,       -- the calendar day the schedule read
                moves           INTEGER NOT NULL,
                errors          INTEGER NOT NULL,
                hints           INTEGER NOT NULL,
                accuracy        REAL,                   -- the run's own; NULL for Learn (unscored)
                result          TEXT    NOT NULL,       -- 'clean' | 'hard' (v2: hints only) | 'miss' | 'learned'
                ended           TEXT    NOT NULL,       -- 'line_end' | 'book_end'
                due_before      TEXT,
                interval_before INTEGER,
                due_after       TEXT    NOT NULL,
                interval_after  INTEGER NOT NULL,
                schedule_version INTEGER NOT NULL
            )""")
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_trainer_runs_line ON opening_trainer_runs(eco, name, color)")
        self._conn.execute("""
            CREATE TRIGGER IF NOT EXISTS opening_trainer_runs_append_only_u BEFORE UPDATE ON opening_trainer_runs
            BEGIN SELECT RAISE(ABORT, 'opening_trainer_runs is append-only'); END""")
        self._conn.execute("""
            CREATE TRIGGER IF NOT EXISTS opening_trainer_runs_append_only_d BEFORE DELETE ON opening_trainer_runs
            BEGIN SELECT RAISE(ABORT, 'opening_trainer_runs is append-only'); END""")
        if not had:
            self.map_trainer_progress_to_schedule(date.today())

    def _migrate_v30(self) -> None:
        # TRAINER-2 B (DESIGN.md "TRAINER-2"; core/trainer_lines.py). Additive, no backfill:
        # - `trainer_engine_checks`: the engine's verdicts at the trainer's positions (depth 14): the best move and each
        #   judged move's win-probability loss (JSON), by position (EPD). A cache: deleting it costs only searches.
        # - `trainer_choices`: the user's own move at a position, per opening and colour ("Use this move instead", B4).
        # - `trainer_opening_prefs`: per opening, Replies "level" (At your level, the default) or "elite" (Main line).
        # - `trainer_line_events`: append-only record of what the extended lines did to the schedule: a schedule row
        #   merged into its line's kept name (B2) or reset to New when the user's choice changed its line (B4).
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS trainer_engine_checks (
                epd     TEXT PRIMARY KEY,
                depth   INTEGER NOT NULL,
                best    TEXT,
                loss    TEXT    NOT NULL,           -- JSON {uci: win-probability loss for the side to move}
                at      TEXT    NOT NULL
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS trainer_choices (
                family  TEXT NOT NULL,
                color   TEXT NOT NULL,
                epd     TEXT NOT NULL,
                uci     TEXT NOT NULL,
                at      TEXT NOT NULL,
                PRIMARY KEY (family, color, epd)
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS trainer_opening_prefs (
                family  TEXT PRIMARY KEY,
                replies TEXT NOT NULL,              -- 'level' | 'elite'
                at      TEXT NOT NULL
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS trainer_line_events (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                at        TEXT NOT NULL,
                family    TEXT NOT NULL,
                color     TEXT NOT NULL,
                kind      TEXT NOT NULL,            -- 'merge' | 'reset'
                eco       TEXT NOT NULL,
                name      TEXT NOT NULL,
                into_eco  TEXT,
                into_name TEXT,
                detail    TEXT                      -- JSON: the rows before
            )""")
        self._conn.execute("""
            CREATE TRIGGER IF NOT EXISTS trainer_line_events_append_only_u BEFORE UPDATE ON trainer_line_events
            BEGIN SELECT RAISE(ABORT, 'trainer_line_events is append-only'); END""")
        self._conn.execute("""
            CREATE TRIGGER IF NOT EXISTS trainer_line_events_append_only_d BEFORE DELETE ON trainer_line_events
            BEGIN SELECT RAISE(ABORT, 'trainer_line_events is append-only'); END""")

    def _migrate_v31(self) -> None:
        # OPEN-6 C (DESIGN.md "OPEN-6"; core/repertoire.py). Additive, no backfill (the sidecar adds the openings already
        # trained on their first read: `repertoire_join`):
        # - `repertoire`: the openings the user keeps, per opening (the trainer's family) and colour. `saved` 1 while it is
        #   in the repertoire; 0 once removed (the row stays, so an opening removed by hand never joins again on its own).
        #   `how`: 'saved' (by hand) or 'trained' (joined when its training started). Removing keeps every schedule row.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS repertoire (
                family     TEXT NOT NULL,
                color      TEXT NOT NULL CHECK (color IN ('white', 'black')),
                saved      INTEGER NOT NULL DEFAULT 1,
                how        TEXT NOT NULL,           -- 'saved' | 'trained'
                added_at   TEXT NOT NULL,
                removed_at TEXT,
                PRIMARY KEY (family, color)
            )""")

    def _migrate_v32(self) -> None:
        # COACH-3 D/E (COACH.md "COACH-3: the spec"): Spar's coach and Play's Humanlike opponent, per game: who played
        # (Maia and its model, or the Stockfish fallback and why) and at what strength (Maia's label, the target on the
        # Lichess scale, the ≈N shown), the user's score (the strength by results reads it), and Spar's moments (JSON).
        # Additive, no backfill.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS opponent_games (
                game_id   INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
                opponent  TEXT    NOT NULL,         -- 'coach' | 'humanlike'
                engine    TEXT    NOT NULL,         -- 'maia' | 'stockfish'
                model     TEXT,
                label     INTEGER,
                target    INTEGER,
                shown     INTEGER,
                option    TEXT,                     -- 'stronger' | 'equal' | 'rating'
                aim       TEXT,                     -- 'all' | a Focus item ('threat:hangingPiece'); Spar only
                speed     TEXT,
                score     REAL,                     -- the user's: 1, 0.5, 0; NULL when the game has no result
                moments   TEXT    NOT NULL DEFAULT '[]',
                reason    TEXT,                     -- why Stockfish played (the fallback), else NULL
                at        TEXT    NOT NULL
            )""")

    def _migrate_v33(self) -> None:
        # FIX-1 B3 (APPROVED 2026-12-02; COACH.md "FIX-1"): a Practice item the fixed rules no longer make (a trade offer,
        # a Spar threat he answered) is retired, never deleted: its attempts stay in the append-only log (ruling CP1).
        # `retired_at` (UTC, ISO 8601) and `retired_why` NULL while it is live. Additive, no backfill (the coach's
        # overview retires them, core/practice.retire_plan).
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(practice_items)").fetchall()}
        if "retired_at" not in cols:
            self._conn.execute("ALTER TABLE practice_items ADD COLUMN retired_at TEXT")
        if "retired_why" not in cols:
            self._conn.execute("ALTER TABLE practice_items ADD COLUMN retired_why TEXT")

    def _migrate_v34(self) -> None:
        # CHECK-1 B5 (APPROVED 2026-12-03; CHECK.md): each finished "Check my line" kept on this computer only: the
        # start position, the game and ply (Review), the line (UCI, JSON), what he expected, his optional note, the
        # verdict and its sentences (JSON), the time (UTC, ISO 8601). Never sent anywhere; Settings can delete them all.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS line_checks (
                id        INTEGER PRIMARY KEY,
                at        TEXT    NOT NULL,
                screen    TEXT    NOT NULL,             -- 'review' | 'analysis'
                game_id   INTEGER,
                ply       INTEGER,
                start_fen TEXT    NOT NULL,
                moves     TEXT    NOT NULL,             -- JSON list of UCI moves
                expect    TEXT    NOT NULL,             -- 'material' | 'mate' | 'better' | 'unsure'
                note      TEXT,
                verdict   TEXT,
                result    TEXT    NOT NULL DEFAULT '{}'
            )""")

    def _migrate_v35(self) -> None:
        # LEVEL-1 C (APPROVED 2026-12-08; COACH.md "LEVEL-1" P8): Maia-3 23M's probabilities for each move of his, per
        # standard run, filled in the background with the model installed. maia_runs marks a run done (also one with no
        # rating to feed Maia: no rows); maia_moves holds p(the stored best move), p(his move) and Maia's top moves.
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS maia_runs (
                run_id     INTEGER PRIMARY KEY REFERENCES analysis_runs(id) ON DELETE CASCADE,
                model      TEXT    NOT NULL,
                elo        INTEGER,
                opp_elo    INTEGER,
                moves      INTEGER NOT NULL,
                seconds    REAL,
                created_at TEXT    NOT NULL
            )""")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS maia_moves (
                run_id   INTEGER NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
                ply      INTEGER NOT NULL,
                p_best   REAL,
                p_played REAL,
                top_json TEXT    NOT NULL,
                PRIMARY KEY (run_id, ply)
            )""")

    def _migrate_v36(self) -> None:
        # UX-2 C (APPROVED 2026-12-09; DESIGN.md "UX-2" C, "This is my game"): whether a game is his. 1 (the default) for
        # every game already stored, so nothing he sees changes; synced games, Play, Spar and friend games are saved with 1;
        # a game imported or analysed from a PGN is 1 only on a name match (or his choice in the dialog), and Review's switch
        # changes it at any time. A game with 0 is read in the sides' names and left out of Coach, Focus, Practice, Insights,
        # the patterns, Home's figures and every count behind them (`_owned_sql`, `mine_sql`). Additive, no backfill.
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(games)").fetchall()}
        if "mine" not in cols:
            self._conn.execute("ALTER TABLE games ADD COLUMN mine INTEGER NOT NULL DEFAULT 1")

    def _migrate_v37(self) -> None:
        # SYNC-FIX (APPROVED 2026-12-10; BETA.md "SYNC-FIX" S5): Chess.com's game UUID beside its numeric id. Chess.com's PGN `Link`
        # now carries a UUID where it carried the number; the archive's JSON still gives both (`url`, `uuid`). A game is known by
        # either (core/game_identity), and the unique index makes a second copy under the same UUID impossible, as
        # idx_games_external does for the number. Additive; no backfill here (sync fills it from the JSON, the repair from the copies).
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(games)").fetchall()}
        if "external_uuid" not in cols:
            self._conn.execute("ALTER TABLE games ADD COLUMN external_uuid TEXT")
        self._conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_games_external_uuid ON games(source, external_uuid)"
            " WHERE external_uuid IS NOT NULL")

    def _migrate_v38(self) -> None:
        # BRIL-6 (APPROVED 2026-12-26; BRILLIANT.md "BRIL-6" R6): the depth-22 searches the rules D and M asked for at a ply, JSON
        # {FEN: [cp, mate, depth]} from the side to move there. Written by the analysis loop and the brilliant catch-up; a relabel reads
        # it and never searches. NULL: none stored. Additive, no backfill (the catch-up fills it).
        cols = {row[1] for row in self._conn.execute("PRAGMA table_info(move_analyses)").fetchall()}
        if "deep_json" not in cols:
            self._conn.execute("ALTER TABLE move_analyses ADD COLUMN deep_json TEXT")

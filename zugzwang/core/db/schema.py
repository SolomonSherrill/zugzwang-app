"""The schema: its version, the main database's tables, the puzzle file's (zugzwang/core/database.py re-exports
them).

Split out in CLEAN-1 D; unchanged."""


PUZZLE_DDL = """
CREATE TABLE IF NOT EXISTS {schema}puzzles (
    id               TEXT    PRIMARY KEY,
    fen              TEXT    NOT NULL,
    moves_uci        TEXT    NOT NULL,
    rating           INTEGER NOT NULL,
    rating_deviation INTEGER NOT NULL DEFAULT 80,
    popularity       INTEGER NOT NULL DEFAULT 0,
    nb_plays         INTEGER NOT NULL DEFAULT 0,
    themes           TEXT    NOT NULL DEFAULT '',
    game_url         TEXT,
    opening_tags     TEXT,
    imported_at      TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS {schema}idx_puzzles_rating ON puzzles(rating);
CREATE VIRTUAL TABLE IF NOT EXISTS {schema}puzzle_themes_fts USING fts5(
    themes, content='puzzles', content_rowid='rowid'
);
"""
PUZZLE_COLUMNS = ("id, fen, moves_uci, rating, rating_deviation, popularity, nb_plays, themes, game_url, "
                  "opening_tags, imported_at")


#: The version `_apply_schema` leaves the database at, i.e. the highest
#: `_migrate_vN` it runs. Recorded in `meta.schema_version` as a *record* of
#: what happened, never as a gate on what to do: each migration decides for
#: itself by probing `PRAGMA table_info`, which is what lets them run
#: unconditionally on every open and stay correct on a database whose stored
#: version says nothing useful. Bump this when adding a migration.
SCHEMA_VERSION = 36

_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    played_at    TEXT    NOT NULL,
    player_color TEXT    NOT NULL,
    skill_level  INTEGER NOT NULL,
    result       TEXT    NOT NULL,
    termination  TEXT    NOT NULL,
    move_count   INTEGER NOT NULL,
    opening_eco  TEXT,
    opening_name TEXT,
    pgn          TEXT    NOT NULL,
    final_fen    TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_games_played_at ON games(played_at DESC);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id      INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    engine_name  TEXT    NOT NULL,
    depth        INTEGER NOT NULL,
    created_at   TEXT    NOT NULL,
    payload_json TEXT    NOT NULL
);

-- `id DESC` because every reader of this table wants the *latest* run for a game,
-- so the ordering is part of the lookup rather than a sort applied after it. Not a
-- micro-optimisation: unindexed, `games_pending_analysis` scans the whole table
-- once per candidate game and takes 55 ms, and it is on the sync path.
CREATE INDEX IF NOT EXISTS idx_analysis_runs_game ON analysis_runs(game_id, id DESC);

CREATE TABLE IF NOT EXISTS move_analyses (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id            INTEGER NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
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

CREATE INDEX IF NOT EXISTS idx_move_analyses_run ON move_analyses(run_id);

CREATE TABLE IF NOT EXISTS puzzle_rating (
    id         INTEGER PRIMARY KEY DEFAULT 1,
    rating     REAL    NOT NULL DEFAULT 800.0,
    rd         REAL    NOT NULL DEFAULT 350.0,
    volatility REAL    NOT NULL DEFAULT 0.06,
    updated_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS puzzle_sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    mode         TEXT    NOT NULL,
    started_at   TEXT    NOT NULL,
    ended_at     TEXT,
    time_limit_s INTEGER,
    score        INTEGER NOT NULL DEFAULT 0,
    peak_rating  INTEGER
);

CREATE TABLE IF NOT EXISTS puzzle_attempts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    puzzle_id     TEXT    NOT NULL,
    session_id    INTEGER,
    mode          TEXT    NOT NULL,
    attempted_at  TEXT    NOT NULL,
    solved        INTEGER NOT NULL DEFAULT 0,
    failed        INTEGER NOT NULL DEFAULT 0,
    used_hint     INTEGER NOT NULL DEFAULT 0,
    gave_up       INTEGER NOT NULL DEFAULT 0,
    solve_time_s  REAL,
    rating_before REAL,
    rating_after  REAL
);

CREATE INDEX IF NOT EXISTS idx_attempts_puzzle  ON puzzle_attempts(puzzle_id);
CREATE INDEX IF NOT EXISTS idx_attempts_session ON puzzle_attempts(session_id);
CREATE INDEX IF NOT EXISTS idx_attempts_recent  ON puzzle_attempts(attempted_at DESC);

CREATE TABLE IF NOT EXISTS opening_book_coverage (
    eco         TEXT    NOT NULL,
    name        TEXT    NOT NULL,
    color       TEXT    NOT NULL,
    has_moves   INTEGER NOT NULL,
    PRIMARY KEY (eco, name, color)
);

CREATE TABLE IF NOT EXISTS opening_trainer_progress (
    eco             TEXT    NOT NULL,
    name            TEXT    NOT NULL,
    color           TEXT    NOT NULL,
    attempts        INTEGER NOT NULL DEFAULT 0,
    completions     INTEGER NOT NULL DEFAULT 0,
    distinct_lines  INTEGER NOT NULL DEFAULT 0,
    last_trained_at TEXT,
    best_accuracy   REAL,
    PRIMARY KEY (eco, name, color)
);

CREATE TABLE IF NOT EXISTS opening_trainer_completions (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    eco                  TEXT    NOT NULL,
    name                 TEXT    NOT NULL,
    color                TEXT    NOT NULL,
    mode                 TEXT    NOT NULL,
    terminal_zobrist_hex TEXT    NOT NULL,
    completed_at         TEXT    NOT NULL,
    moves_played         INTEGER NOT NULL,
    errors_made          INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_trainer_completions ON opening_trainer_completions(eco, name, color);

-- A position that killed the engine twice (VAL-DEATH). Keyed the measurement house
-- rule's way — platform game id + ply + FEN — because `games.id` does not survive a
-- re-pull; `game_id` is kept only as a convenience and carries no foreign key.
CREATE TABLE IF NOT EXISTS engine_failures (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at TEXT    NOT NULL,
    context     TEXT    NOT NULL,
    source      TEXT,
    external_id TEXT,
    game_id     INTEGER,
    ply         INTEGER,
    fen         TEXT    NOT NULL,
    exit_code   INTEGER,
    engine      TEXT,
    message     TEXT    NOT NULL
);
"""

"""The database's module-level types and helpers (zugzwang/core/database.py re-exports every one).

Split out in CLEAN-1 D; unchanged."""

import io
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import chess.pgn

import zugzwang.config as C


class AttributionPending(RuntimeError):
    """A game whose side cannot be attributed, offered to a database that has not
    run `Database.migrate_attribution` — so there is no honest way to store it."""

_TIME_CONTROL_RE = re.compile(r'\[TimeControl\s+"([^"]+)"\]')
_RATED_RE = re.compile(r'\[Rated\s+"([^"]+)"\]')
_EVENT_RE = re.compile(r'\[Event\s+"([^"]*)"\]')


def speed_from_time_control(tc: str | None) -> str | None:
    """Classify a PGN TimeControl string into bullet/blitz/rapid/classical using
    the Lichess estimate (base + 40·increment seconds). Returns None for
    correspondence ('-'), unclocked, or unparseable controls."""
    tc = (tc or "").strip()
    if not tc or tc in ("-", "?"):
        return None
    seg = tc.split(":")[0].split(",")[0].strip()
    if "/" in seg:  # correspondence, e.g. "1/259200"
        return None
    try:
        if "+" in seg:
            base_s, inc_s = seg.split("+", 1)
            base, inc = int(base_s), int(inc_s)
        else:
            base, inc = int(seg), 0
    except ValueError:
        return None
    estimate = base + 40 * inc
    if estimate < 180:
        return "bullet"
    if estimate < 480:
        return "blitz"
    if estimate < 1500:
        return "rapid"
    return "classical"


def speed_from_pgn(pgn: str | None) -> str | None:
    """Derive the game speed bucket from a PGN's TimeControl header, or None."""
    if not pgn:
        return None
    m = _TIME_CONTROL_RE.search(pgn)
    return speed_from_time_control(m.group(1)) if m else None


def rated_from_pgn(pgn: str | None) -> bool | None:
    """Derive rated vs. casual from a PGN's headers, or None if unknown.

    Chess.com sync injects a ``[Rated "true"/"false"]`` header; Lichess encodes
    it in the Event tag ("Rated …" / "Casual …"). Manual imports usually carry
    neither, so None means "unknown — don't filter or badge"."""
    if not pgn:
        return None
    m = _RATED_RE.search(pgn)
    if m:
        return m.group(1).strip().lower() == "true"
    e = _EVENT_RE.search(pgn)
    if e:
        event = e.group(1).lower()
        if "casual" in event:
            return False
        if "rated" in event:
            return True
    return None


def _rated_int(pgn: str | None) -> int | None:
    """rated_from_pgn as the 1/0/NULL form stored in the games.rated column."""
    rated = rated_from_pgn(pgn)
    return None if rated is None else int(rated)


@dataclass(frozen=True)
class InsightsFilter:
    """Optional filters applied to every insights query. `color` restricts to the
    side the player had; `speeds` restricts to the given time-control buckets
    (empty = all); `since` is an ISO timestamp lower bound on played_at; `rated`
    restricts to rated ('rated') or casual ('casual') games ('all' = both);
    `include_local` adds games played here against Stockfish, which are left out
    by default because the player chose the opponent's strength."""

    color: str = "all"  # 'all' | 'white' | 'black'
    speeds: tuple[str, ...] = ()
    since: str | None = None
    rated: str = "all"  # 'all' | 'rated' | 'casual'
    include_local: bool = False


@dataclass
class PuzzleRecord:
    id: str
    fen: str
    moves_uci: list[str]   # pre-split; [0] = opponent setup, rest = solution
    rating: int
    rating_deviation: int
    themes: str


@dataclass
class MoveAnalysis:
    ply: int
    fen_before: str
    played_uci: str
    # None when no best move was established. Rows written before this was
    # representable carry `''` instead; `move_analyses()` normalises them.
    best_uci: str | None
    pv_uci: str
    score_before_cp: int | None
    score_before_mate: int | None
    score_after_cp: int | None
    score_after_mate: int | None
    second_best_uci: str | None
    second_best_cp: int | None
    second_best_mate: int | None
    classification: str
    is_book: bool
    # top engine lines for the position before this ply: [{cp, mate, uci, san}]
    lines: list = field(default_factory=list)
    # The after-move search as the analysis loop ran it (depth `max(d−4, 10)`, MultiPV 1).
    # Since classifier version 3, `score_after_*` is the depth-14 score of the same
    # position (ply N+1's before-search; `labelling.after_score`) and this keeps the
    # shallower one, which only the game report's conservative swing reads (owner ruling
    # 10, 2026-11-11). None on rows labelled before version 3, whose `score_after_*` *is*
    # this search.
    after_search_cp: int | None = None
    after_search_mate: int | None = None
    # Owner ruling T8 (2026-11-12, FIXPLAN CLS-V3-T8): the position's best move is a hard
    # only move (`labelling.hard_only_move`) — the only one that holds, and quiet or a
    # sacrifice outside the old obvious strata. Not a label; stored for the game report.
    # None on rows labelled before it existed (migration v18).
    hard_only_move: bool | None = None
    # BRIL-2 B (owner, 2026-11-26; BRILLIANT.md "BRIL-2"): BR-F's verification search (check (2)), the
    # score of the position after the move from the mover's side at depth `verify_depth`
    # (`BRILLIANT_VERIFY_DEPTH`). Run by the analysis loop and the brilliant catch-up, only when a rule asks for
    # it (BR-F, BR-H and, since BRIL-6, M and D); a relabel reads it (`labelling.stored_verify`) and never searches.
    # `verify_depth` None: no search was run (migration v25).
    verify_cp: int | None = None
    verify_mate: int | None = None
    verify_depth: int | None = None
    # BRIL-3 C (owner, 2026-11-27): M1's proof ("The only move that avoids mate."), written by the brilliant
    # backfill for brilliant plies only (`core/brilliant_backfill.only_move_proof`); None: not searched (migration v26).
    avoids_mate_depth: int | None = None
    avoids_mate_json: str | None = None
    # FIX-B11 C (BR-H, BRILLIANT.md "FIX-B11 — BR-H"): the depth-22 searches of each capture of the offered piece, JSON
    # {capture uci: [cp, mate, pv uci list]} from the mover's side, written by the analysis loop only with
    # `BRILLIANT_DECLINED` on; a relabel reads it (`labelling.stored_declined`). None: not searched (migration v28).
    declined_json: str | None = None
    # BRIL-6 (R6): the depth-22 searches the rules D and M asked for at this ply, JSON {FEN: [cp, mate, depth]} from the side to move
    # there (the position after the move itself is `verify_*`); a relabel reads it (`labelling.stored_search`). None: none (migration v38).
    deep_json: str | None = None


@dataclass
class AnalysisRun:
    id: int
    game_id: int
    engine_name: str
    depth: int
    created_at: str
    payload_json: str
    white_accuracy: float | None = None
    black_accuracy: float | None = None
    final_lines_json: str | None = None     # v15; NULL before STORE-FINALPLY
    # ACC-FIX C2 (core/real_guard.py): not a column. {side: why} when the read guard caught a stored accuracy (or the write guard
    # had refused one); that side's accuracy is then None
    accuracy_fault: dict | None = None

    @property
    def final_lines(self) -> list[dict]:
        return json.loads(self.final_lines_json) if self.final_lines_json else []


def puzzles_path(db_path: Path | str) -> Path:
    """The puzzle set's own database file, beside the database (COACH-1 F, FIX-B6 decided item 6):
    `zugzwang.db` → `zugzwang-puzzles.db`. An update builds a new file and replaces this one, so the
    main database never grows by the set's size; the user's rating, attempts and sessions stay in the
    main database. The main connection attaches it as `pz`; unqualified names reach it (SQLite looks
    in main first, then the attached databases), so the queries are unchanged."""
    p = Path(db_path)
    return p.with_name(f"{p.stem}-puzzles{p.suffix or '.db'}")


def standard_run_sql(alias: str = "r") -> str:
    """RUNS-DEPTH (owner, 2026-11-20): a WHERE term true for a game's **standard run** — a
    Stockfish run at `ANALYSIS_STANDARD_DEPTH` (14), or a run that is not Stockfish's (Lichess
    cloud evals, stored at depth 0, which sync never re-analyses). Every aggregate reads only
    these; a deeper Analyse again run sits beside it for Review alone. A Stockfish run at any
    other depth (a beta tester's preset run at 10 or 18, before ruling 17) is not standard:
    the game stays pending until it has a depth-14 run."""
    # WEB-0 B6 (WEB.md W2): a run of the website's lite engine ("Stockfish lite …") is never standard, at any depth: it
    # would otherwise pass as a finished run (not 'Stockfish', so the cloud-eval branch) and the game would never be
    # analysed by the app. The game stays pending; the lite run sits beside the others as Review's own.
    # WEB-0b X3: the website's full engine ("Stockfish web …") likewise, until WEB-1 decides whether its runs count.
    return (f"(COALESCE({alias}.engine_name, '') NOT LIKE '{LITE_ENGINE_PREFIX}%' "
            f"AND COALESCE({alias}.engine_name, '') NOT LIKE '{WEB_FULL_ENGINE_NAME}%' "
            f"AND ({alias}.engine_name != 'Stockfish' "
            f"OR {alias}.depth = {int(C.ANALYSIS_STANDARD_DEPTH)}))")


#: WEB-0 B6 (WEB.md W1, W2): the engine name a run of the website's engine (Stockfish 18 lite, WebAssembly) is stored with,
#: or its prefix. Such a run is never standard (`standard_run_sql`, `run_slot`).
LITE_ENGINE_PREFIX = "Stockfish lite"
#: WEB-0b X3: the engine name a run of the website's full engine (Stockfish.js's full Stockfish 18) is stored with. Never
#: standard either (`standard_run_sql`, `run_slot`): whether such a run may stand for the app's is WEB-1's decision.
WEB_FULL_ENGINE_NAME = "Stockfish web"


def is_lite_engine(engine_name: str | None) -> bool:
    """WEB-0 B6: whether a run's engine is the website's lite engine (case as SQLite's LIKE: ASCII case-insensitive)."""
    return (engine_name or "").lower().startswith(LITE_ENGINE_PREFIX.lower())


def is_web_full_engine(engine_name: str | None) -> bool:
    """WEB-0b X3: whether a run's engine is the website's full engine (case as SQLite's LIKE)."""
    return (engine_name or "").lower().startswith(WEB_FULL_ENGINE_NAME.lower())


def run_slot(engine_name: str, depth: int) -> str:
    """Which run a newly completed run replaces (RUNS-DEPTH): the standard run, or a
    Stockfish run of the same depth. WEB-0 B6: a lite run has its own slot per depth, never the standard one."""
    if is_lite_engine(engine_name):
        return f"lite-depth-{int(depth)}"
    if is_web_full_engine(engine_name):                  # WEB-0b X3: its own slot per depth too
        return f"web-depth-{int(depth)}"
    if engine_name != "Stockfish" or int(depth) == int(C.ANALYSIS_STANDARD_DEPTH):
        return "standard"
    return f"depth-{int(depth)}"


@dataclass
class RunInfo:
    """One complete run of a game, for Review's run switch (RUNS-DEPTH)."""
    id: int
    engine_name: str
    depth: int
    completed_at: str
    standard: bool


@dataclass
class RunSummary:
    """The part of a game's latest `analysis_runs` row a game *list* needs. Kept
    separate from `AnalysisRun` because that one carries `payload_json`, and
    loading 1 837 of those to read two floats is the cost this avoids."""
    id: int
    white_accuracy: float | None
    black_accuracy: float | None


@dataclass
class GameRecord:
    id: int
    played_at: str
    player_color: str | None  # 'white' | 'black' | None (unknown; see O5 / migrate_attribution)
    skill_level: int
    result: str              # '1-0' | '0-1' | '1/2-1/2' | '*'
    termination: str
    move_count: int
    pgn: str
    final_fen: str
    opening_eco: str | None
    opening_name: str | None
    source: str = 'local'    # 'local' | 'imported' | 'lichess' | 'chesscom' | 'friends' (FRIENDS-2)
    external_id: str | None = None   # source platform game id (sync dedup)
    speed: str | None = None  # 'bullet' | 'blitz' | 'rapid' | 'classical' | None
    rated: int | None = None  # 1 rated / 0 casual / None unknown (stored as INTEGER)
    # Which level→Elo ladder `skill_level` was chosen on. NULL = played before
    # the ladder was recorded, so the number cannot be mapped to a current one.
    ladder_version: int | None = None
    # 1 = not the user's game (no configured handle on either side); excluded from
    # every aggregate. Only present after `migrate_attribution` (FIXPLAN O5).
    not_owner: int = 0
    # FRIENDS-2 (rulings R1-R3): a friend game's ratings at its start, apart from the real rating
    # fields (the PGN's WhiteElo / BlackElo, which a friend game never has: it is unrated). The
    # Chess.com rating for the mode, or 1 in *_est with a Lichess-only player's "≈" estimate; NULL
    # when unknown (shown blank). Only present after v21.
    start_white_rating: int | None = None
    start_black_rating: int | None = None
    start_white_est: int | None = None
    start_black_est: int | None = None
    # UX-2 C (v36): 1 = his game ("This is my game", Review's switch); 0 = someone else's, read in the sides' names and left
    # out of every aggregate about him. 1 for every game stored before v36.
    mine: int = 1
    # SYNC-FIX (v37): Chess.com's game UUID (its PGN `Link` since 2026-12), beside the numeric `external_id`; core/game_identity.
    external_uuid: str | None = None


def pgn_ply_count(pgn: str | None) -> int:
    """Half-moves in a PGN's mainline — exactly the plies `analyze_game_plies` walks,
    so a run is complete when it stores each of them once. Not `games.move_count`: on
    four Lichess games that column is two higher than the PGN (VAL-DEATH)."""
    game = chess.pgn.read_game(io.StringIO(pgn or ""))
    return 0 if game is None else sum(1 for _ in game.mainline_moves())


class IncompleteRun(RuntimeError):
    """A run was about to be marked complete without every ply of its game."""


@dataclass(frozen=True)
class RunAudit:
    """One run whose stored plies are not exactly its game's (`audit_run_completeness`)."""
    run_id: int
    game_id: int
    source: str
    external_id: str | None
    engine_name: str
    depth: int
    stored_plies: int
    game_plies: int
    completed: bool         # marked complete anyway — the defect this guards against"""


def trainer_mastered(row) -> bool:
    """Ruling 18's "mastered" as built: at least TRAINER_MASTERY_DISTINCT_LINES book ends and one run at
    TRAINER_MASTERY_MIN_ACCURACY or better, for one colour."""
    acc = row["best_accuracy"]
    return (int(row["distinct_lines"] or 0) >= C.TRAINER_MASTERY_DISTINCT_LINES
            and acc is not None and acc >= C.TRAINER_MASTERY_MIN_ACCURACY)


def _schedule_of(row):
    from zugzwang.core.open_schedule import Schedule
    return Schedule(step=int(row["step"]), interval_days=int(row["interval_days"]),
                    due_on=date.fromisoformat(row["due_on"]), state=row["state"], lapses=int(row["lapses"]),
                    clean_runs=int(row["clean_runs"]))


def _exact_plies(stored: int, lo: int | None, hi: int | None, n: int) -> bool:
    """`UNIQUE(run_id, ply)` makes count + range exact: n rows spanning 0..n-1."""
    return stored == n and (n == 0 or (lo == 0 and hi == n - 1))

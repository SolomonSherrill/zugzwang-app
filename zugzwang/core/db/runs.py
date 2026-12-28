"""Analysis runs and their per-ply rows: saving, completing, auditing, loading.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import json
import logging
from datetime import datetime, timezone

import zugzwang.config as C
from zugzwang.core import real_guard
from zugzwang.core.classification import CLASSIFIER_VERSION
from zugzwang.core.db.model import AnalysisRun, IncompleteRun, MoveAnalysis, RunAudit, RunInfo, _exact_plies, pgn_ply_count, run_slot, standard_run_sql

logger = logging.getLogger("zugzwang.core.database")  # the name these log lines have always carried


def _run_of(row) -> AnalysisRun:
    """A stored run as the app hands it on, through the read guard (ACC-FIX C2, core/real_guard.py): a stored accuracy outside
    0-100 (or not a number) becomes None, and `accuracy_fault` says why; a fault the write guard recorded is carried too."""
    run = AnalysisRun(**dict(row))
    try:
        summary = json.loads(run.payload_json or "{}")
    except ValueError:
        summary = {}
    faults = {}
    for side in ("white", "black"):
        stored = getattr(run, side + "_accuracy")
        why = real_guard.read_fault(stored, summary, side)
        if why:
            faults[side] = why
            if stored is not None and not real_guard.ok("accuracy", stored):
                setattr(run, side + "_accuracy", None)
    if faults:
        logger.warning("run %s: accuracy caught when read: %s", run.id, faults)
        run.accuracy_fault = faults
    return run


class RunsMixin:
    def save_analysis_run(
        self,
        *,
        game_id: int,
        engine_name: str,
        depth: int,
        summary_json: str = "{}",
        provenance: dict | None = None,
    ) -> int:
        # Clear abandoned attempts only. The game's complete run stays until this one
        # completes (`complete_analysis_run` replaces it then): deleting it here, as
        # this used to, meant a Re-analyse that lost its engine destroyed the good run
        # it was meant to improve. FK cascade removes the plies.
        self._conn.execute(
            "DELETE FROM analysis_runs WHERE game_id = ? AND completed_at IS NULL",
            (game_id,),
        )
        cur = self._conn.execute(
            """
            INSERT INTO analysis_runs
                (game_id, engine_name, depth, created_at, payload_json, provenance_json,
                 classifier_version)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                game_id,
                engine_name,
                depth,
                datetime.now(timezone.utc).isoformat(),
                summary_json,
                json.dumps(provenance) if provenance is not None else None,
                # Every run's plies are labelled by today's `classify()` (W22).
                CLASSIFIER_VERSION,
            ),
        )
        self._conn.commit()
        logger.info("Analysis run saved id=%s game_id=%s", cur.lastrowid, game_id)
        return cur.lastrowid

    def save_move_analysis(self, run_id: int, ma: MoveAnalysis) -> None:
        self._insert_move_analysis(run_id, ma)
        self._conn.commit()

    def _insert_move_analysis(self, run_id: int, ma: MoveAnalysis) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO move_analyses
                (run_id, ply, fen_before, played_uci, best_uci, pv_uci,
                 score_before_cp, score_before_mate, score_after_cp, score_after_mate,
                 second_best_uci, second_best_cp, second_best_mate,
                 classification, is_book, lines_json, after_search_cp, after_search_mate,
                 hard_only_move, verify_cp, verify_mate, verify_depth,
                 avoids_mate_depth, avoids_mate_json, declined_json, deep_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                run_id, ma.ply, ma.fen_before, ma.played_uci, ma.best_uci, ma.pv_uci,
                ma.score_before_cp, ma.score_before_mate,
                ma.score_after_cp, ma.score_after_mate,
                ma.second_best_uci, ma.second_best_cp, ma.second_best_mate,
                ma.classification, int(ma.is_book),
                json.dumps(ma.lines) if ma.lines else None,
                ma.after_search_cp, ma.after_search_mate,
                None if ma.hard_only_move is None else int(ma.hard_only_move),
                ma.verify_cp, ma.verify_mate, ma.verify_depth,
                # BOARD-2 E1: M1's proof, computed inside the analysis (it was the backfill's alone, written by UPDATE)
                getattr(ma, "avoids_mate_depth", None), getattr(ma, "avoids_mate_json", None),
                getattr(ma, "declined_json", None),             # FIX-B11 C: BR-H's capture searches
                getattr(ma, "deep_json", None),                 # BRIL-6: D's and M's depth-22 searches
            ),
        )

    def complete_analysis_run(
        self,
        run_id: int,
        summary: dict,
        *,
        white_accuracy: float | None = None,
        black_accuracy: float | None = None,
        plies: list[MoveAnalysis] = (),
        final_lines: list[dict] | None = None,
    ) -> None:
        """Make *run_id* the game's analysis, in one transaction: write *plies* (any not
        streamed already), check the run now holds every ply of its game, write the
        summary and `completed_at`, and delete the game's other runs **in the same slot**
        (RUNS-DEPTH, owner 2026-11-20: a standard run replaces the standard run, a deeper
        Stockfish run replaces a run of its own depth; a depth-18 run kept beside the
        depth-14 one stays) and any incomplete run of the game.

        Raises `IncompleteRun`, writing nothing, if a ply is missing — the guard on
        the class of defect VAL-DEATH found, where 15 runs a dead engine cut short were
        summarised as if complete."""
        try:
            for ma in plies:
                self._insert_move_analysis(run_id, ma)
            game_id, pgn, engine_name, depth = self._conn.execute(
                "SELECT g.id, g.pgn, r.engine_name, r.depth FROM analysis_runs r"
                " JOIN games g ON g.id = r.game_id WHERE r.id = ?", (run_id,)).fetchone()
            n = pgn_ply_count(pgn)
            stored, lo, hi = self._conn.execute(
                "SELECT COUNT(*), MIN(ply), MAX(ply) FROM move_analyses WHERE run_id = ?",
                (run_id,)).fetchone()
            if not _exact_plies(stored, lo, hi, n):
                raise IncompleteRun(
                    f"run {run_id} holds {stored} of its game's {n} plies; not completing it")
            # ACC-FIX C2: an accuracy outside 0-100 (or not a number) is never stored; the summary says why
            white_accuracy, black_accuracy, summary = real_guard.guard_accuracies(summary, white_accuracy, black_accuracy)
            if summary.get("accuracyFault"):
                logger.warning("run %s: accuracy refused when stored: %s", run_id, summary["accuracyFault"])
            self._conn.execute(
                """UPDATE analysis_runs
                   SET payload_json=?, white_accuracy=?, black_accuracy=?, completed_at=?,
                       final_lines_json=?
                   WHERE id=?""",
                (json.dumps(summary), white_accuracy, black_accuracy,
                 datetime.now(timezone.utc).isoformat(),
                 json.dumps(final_lines) if final_lines else None, run_id),
            )
            slot = run_slot(engine_name, depth)
            others = self._conn.execute(
                "SELECT id, engine_name, depth, completed_at FROM analysis_runs"
                " WHERE game_id = ? AND id != ?", (game_id, run_id)).fetchall()
            gone = [o[0] for o in others
                    if o[3] is None or run_slot(o[1], o[2]) == slot]
            if gone:
                self._conn.execute(
                    f"DELETE FROM analysis_runs WHERE id IN ({','.join('?' * len(gone))})",
                    gone)
        except BaseException:
            self._conn.rollback()
            raise
        self._conn.commit()

    def audit_run_completeness(self) -> list[RunAudit]:
        """Every run whose stored plies are not exactly its game's plies — complete or
        not. A row with `completed=True` is a defect (a partial run counted as done);
        rows with `completed=False` are abandoned or engine-killed attempts, which the
        readers already ignore. Part of the re-pull's cutover check (FIXPLAN REPULL).

        Measured against the PGN (`pgn_ply_count`), not `games.move_count`. Reads every
        game's PGN once: 1.7 s on the 3 261-game library."""
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(analysis_runs)")}
        done = "r.completed_at IS NOT NULL" if "completed_at" in cols else "0"
        rows = self._conn.execute(f"""
            SELECT r.id, g.id, g.source, g.external_id, r.engine_name, r.depth, g.pgn,
                   {done}, COUNT(m.id), MIN(m.ply), MAX(m.ply)
            FROM analysis_runs r JOIN games g ON g.id = r.game_id
            LEFT JOIN move_analyses m ON m.run_id = r.id
            GROUP BY r.id ORDER BY r.id""").fetchall()
        plies: dict[int, int] = {}
        out: list[RunAudit] = []
        for run_id, game_id, source, ext, engine, depth, pgn, completed, stored, lo, hi in rows:
            if game_id not in plies:
                plies[game_id] = pgn_ply_count(pgn)
            n = plies[game_id]
            if not _exact_plies(stored, lo, hi, n):
                out.append(RunAudit(run_id, game_id, source, ext, engine, depth,
                                    stored, n, bool(completed)))
        return out

    def record_engine_failure(self, *, context: str, fen: str, message: str,
                              source: str | None = None, external_id: str | None = None,
                              game_id: int | None = None, ply: int | None = None,
                              exit_code: int | None = None,
                              engine: str | None = None) -> None:
        self._conn.execute(
            """INSERT INTO engine_failures
               (occurred_at, context, source, external_id, game_id, ply, fen, exit_code,
                engine, message)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (datetime.now(timezone.utc).isoformat(), context, source, external_id,
             game_id, ply, fen, exit_code, engine, message),
        )
        self._conn.commit()

    def discard_analysis_run(self, run_id: int) -> None:
        """Drop a run that will never complete (its plies go with it)."""
        self._conn.execute("DELETE FROM analysis_runs WHERE id = ?", (run_id,))
        self._conn.commit()

    def needs_attention_ids(self, source: str, engine: str | None) -> set[int]:
        """Games of *source* that have poisoned *engine* (a version string such as
        'Stockfish 18') on `ENGINE_POISON_MAX_ATTEMPTS` or more runs and still have no
        complete analysis (VAL-DEATH-2). Keyed by platform id, which survives a re-pull.
        No engine version, no answer: a count across binaries would keep a game stuck
        after the binary that crashed on it is gone."""
        if engine is None:
            return set()
        rows = self._conn.execute(
            """
            SELECT g.id FROM games g
            JOIN engine_failures f ON f.source = g.source AND f.external_id = g.external_id
            WHERE g.source = ? AND f.engine = ?
              AND NOT EXISTS (SELECT 1 FROM analysis_runs r
                              WHERE r.game_id = g.id AND r.completed_at IS NOT NULL)
            GROUP BY g.id HAVING COUNT(*) >= ?
            """, (source, engine, C.ENGINE_POISON_MAX_ATTEMPTS)).fetchall()
        return {r[0] for r in rows}

    def update_analysis_summary(
        self,
        run_id: int,
        summary: dict,
        *,
        white_accuracy: float | None = None,
        black_accuracy: float | None = None,
    ) -> None:
        white_accuracy, black_accuracy, summary = real_guard.guard_accuracies(summary, white_accuracy, black_accuracy)
        self._conn.execute(
            """UPDATE analysis_runs
               SET payload_json=?, white_accuracy=?, black_accuracy=?
               WHERE id=?""",
            (json.dumps(summary), white_accuracy, black_accuracy, run_id),
        )
        self._conn.commit()

    _RUN_COLS = ("id, game_id, engine_name, depth, created_at, payload_json, "
                 "white_accuracy, black_accuracy, final_lines_json")

    def load_latest_run(self, game_id: int) -> AnalysisRun | None:
        """The run Review shows by default: the game's **deepest** *complete* run
        (RUNS-DEPTH, owner 2026-11-20; ties to the latest). An incomplete one is never
        shown. With one run per game, as before RUNS-DEPTH, that run."""
        return self.load_review_run(game_id)

    def load_review_run(self, game_id: int, run_id: int | None = None) -> AnalysisRun | None:
        """*run_id* when it is a complete run of this game (Review's run switch), else the
        deepest complete run. Never an incomplete run (VAL-DEATH)."""
        if run_id is not None:
            row = self._conn.execute(
                f"SELECT {self._RUN_COLS} FROM analysis_runs"
                " WHERE id=? AND game_id=? AND completed_at IS NOT NULL",
                (int(run_id), game_id)).fetchone()
            if row is not None:
                return _run_of(row)
        row = self._conn.execute(
            f"SELECT {self._RUN_COLS} FROM analysis_runs"
            " WHERE game_id=? AND completed_at IS NOT NULL ORDER BY depth DESC, id DESC LIMIT 1",
            (game_id,)).fetchone()
        return _run_of(row) if row else None

    def load_standard_run(self, game_id: int) -> AnalysisRun | None:
        """The game's complete **standard** run (`standard_run_sql`): what every aggregate
        reads (RUNS-DEPTH). None when the game has only a deeper run, or none."""
        row = self._conn.execute(
            f"SELECT {self._RUN_COLS} FROM analysis_runs r"
            f" WHERE r.game_id=? AND r.completed_at IS NOT NULL AND {standard_run_sql()}"
            " ORDER BY r.id DESC LIMIT 1", (game_id,)).fetchone()
        return _run_of(row) if row else None

    def list_complete_runs(self, game_id: int) -> list[RunInfo]:
        """Every complete run of the game, deepest first (Review's run switch)."""
        rows = self._conn.execute(
            f"""SELECT r.id, r.engine_name, r.depth, r.completed_at, {standard_run_sql()}
                FROM analysis_runs r WHERE r.game_id=? AND r.completed_at IS NOT NULL
                ORDER BY r.depth DESC, r.id DESC""", (game_id,)).fetchall()
        return [RunInfo(r[0], r[1], r[2], r[3], bool(r[4])) for r in rows]

    def load_move_analyses(self, run_id: int) -> list[MoveAnalysis]:
        # BRIL-6 R6: a read-only database from before v38 has no such column: no searches stored
        deep = "deep_json" if any(c[1] == "deep_json" for c in self._conn.execute("PRAGMA table_info(move_analyses)")) else "NULL"
        rows = self._conn.execute(
            f"""
            SELECT ply, fen_before, played_uci, best_uci, pv_uci,
                   score_before_cp, score_before_mate, score_after_cp, score_after_mate,
                   second_best_uci, second_best_cp, second_best_mate,
                   classification, is_book, lines_json, after_search_cp, after_search_mate,
                   hard_only_move, verify_cp, verify_mate, verify_depth,
                   avoids_mate_depth, avoids_mate_json, declined_json, {deep} AS deep_json
            FROM move_analyses WHERE run_id=? ORDER BY ply
            """,
            (run_id,),
        ).fetchall()
        return [
            MoveAnalysis(
                ply=r["ply"],
                fen_before=r["fen_before"],
                played_uci=r["played_uci"],
                # `''` is how "no best move" was stored before the column could
                # hold NULL. Normalised here rather than backfilled so the rows
                # keep whatever they were actually written with.
                best_uci=r["best_uci"] or None,
                pv_uci=r["pv_uci"],
                score_before_cp=r["score_before_cp"],
                score_before_mate=r["score_before_mate"],
                score_after_cp=r["score_after_cp"],
                score_after_mate=r["score_after_mate"],
                second_best_uci=r["second_best_uci"],
                second_best_cp=r["second_best_cp"],
                second_best_mate=r["second_best_mate"],
                classification=r["classification"],
                is_book=bool(r["is_book"]),
                lines=json.loads(r["lines_json"]) if r["lines_json"] else [],
                after_search_cp=r["after_search_cp"],
                after_search_mate=r["after_search_mate"],
                hard_only_move=(None if r["hard_only_move"] is None
                                else bool(r["hard_only_move"])),
                verify_cp=r["verify_cp"],
                verify_mate=r["verify_mate"],
                verify_depth=r["verify_depth"],
                avoids_mate_depth=r["avoids_mate_depth"],
                avoids_mate_json=r["avoids_mate_json"],
                declined_json=r["declined_json"],
                deep_json=r["deep_json"],
            )
            for r in rows
        ]

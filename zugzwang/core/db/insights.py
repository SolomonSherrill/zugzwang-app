"""The Insights screen's aggregates.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.

ACC-FIX C2 (core/real_guard.py): a stored accuracy outside 0-100 counts as none here (`CASE WHEN ... BETWEEN 0 AND 100`).
"""

import zugzwang.config as C
from zugzwang.core.db.model import InsightsFilter, standard_run_sql


class InsightsMixin:
    # ── Insights aggregation ────────────────────────────────────────────────────

    def _insights_in_clause(self) -> tuple[str, tuple]:
        sources = tuple(C.INSIGHTS_SOURCES)
        placeholders = ",".join("?" for _ in sources)
        return placeholders, sources

    def _insights_where(
        self, flt: "InsightsFilter | None", *, excluded_only: bool = False
    ) -> tuple[str, list]:
        """Build the shared WHERE body for insights queries: source membership
        plus the optional colour / speed filters. The games table must be
        aliased `g`. Returns (sql, params) to splice in after WHERE.

        `excluded_only` flips the source test to select exactly the games the
        screen is leaving out, so the count can be shown rather than implied."""
        sources = tuple(C.INSIGHTS_SOURCES)
        placeholders = ",".join("?" for _ in sources)
        # Not the user's game, or a side that cannot be attributed: never part of
        # an aggregate about the user (FIXPLAN O5). A no-op before the migration.
        clauses: list[str] = [self._owned_sql()]
        params: list = []
        # COACH-3 (ruling 2): Coach games (Spar) are never in Insights, not even with the games played here
        # included; nor are they counted among the games the screen leaves out ("games played here").
        clauses.append("g.source != ?")
        params.append(C.SPAR_SOURCE)
        if excluded_only:
            clauses.append(f"g.source NOT IN ({placeholders})")
            params += list(sources)
        elif not (flt and flt.include_local):
            clauses.append(f"g.source IN ({placeholders})")
            params += list(sources)
        if flt:
            if flt.color in ("white", "black"):
                clauses.append("g.player_color = ?")
                params.append(flt.color)
            if flt.speeds:
                # Daily (ruling 14) has no speed bucket: chess.com's "1/N" TimeControl.
                timed = [s for s in flt.speeds if s != "daily"]
                terms = []
                if timed:
                    terms.append(f"g.speed IN ({','.join('?' for _ in timed)})")
                    params.extend(timed)
                if "daily" in flt.speeds:
                    terms.append("(g.speed IS NULL AND g.pgn LIKE '%[TimeControl \"1/%')")
                clauses.append("(" + " OR ".join(terms) + ")")
            if flt.rated == "rated":
                clauses.append("g.rated = 1")
            elif flt.rated == "casual":
                clauses.append("g.rated = 0")
            if flt.since:
                clauses.append("g.played_at >= ?")
                params.append(flt.since)
        # Every source included and no other filter set leaves nothing to test.
        return " AND ".join(clauses) or "1", params

    def insights_overview(self, flt: "InsightsFilter | None" = None) -> dict:
        """Counts for the games this screen is built from, plus `excluded`: the
        games the source rule is leaving out under the same colour/speed/date
        filters. Zero when those games are being included."""
        where, params = self._insights_where(flt)
        total = self._conn.execute(
            f"SELECT COUNT(*) FROM games g WHERE {where}", params
        ).fetchone()[0]
        analyzed = self._conn.execute(
            f"""SELECT COUNT(*) FROM games g
                WHERE {where}
                  AND EXISTS (SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id
                              AND r.completed_at IS NOT NULL AND {standard_run_sql()})""",
            params,
        ).fetchone()[0]
        ex_where, ex_params = self._insights_where(flt, excluded_only=True)
        excluded = self._conn.execute(
            f"SELECT COUNT(*) FROM games g WHERE {ex_where}", ex_params
        ).fetchone()[0]
        return {
            "total": total,
            "analyzed": analyzed,
            "pending": total - analyzed,
            "excluded": 0 if (flt and flt.include_local) else excluded,
        }

    # Win / draw / loss from the player's POV, as SQL boolean expressions.
    _WIN_SQL = (
        "((g.result='1-0' AND g.player_color='white')"
        " OR (g.result='0-1' AND g.player_color='black'))"
    )
    _LOSS_SQL = (
        "((g.result='0-1' AND g.player_color='white')"
        " OR (g.result='1-0' AND g.player_color='black'))"
    )
    _DRAW_SQL = "(g.result='1/2-1/2')"

    def insights_opening_performance(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(eco, name, games, avg_player_accuracy, win, draw, loss)
        per opening, player-POV, over the player's analysed games."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT g.opening_eco AS eco,
                   g.opening_name AS name,
                   COUNT(*) AS games,
                   AVG(CASE WHEN g.player_color='white'
                            THEN (CASE WHEN r.white_accuracy BETWEEN 0 AND 100 THEN r.white_accuracy END) ELSE (CASE WHEN r.black_accuracy BETWEEN 0 AND 100 THEN r.black_accuracy END) END) AS acc,
                   SUM(CASE WHEN {self._WIN_SQL} THEN 1 ELSE 0 END) AS win,
                   SUM(CASE WHEN {self._DRAW_SQL} THEN 1 ELSE 0 END) AS draw,
                   SUM(CASE WHEN {self._LOSS_SQL} THEN 1 ELSE 0 END) AS loss
            FROM games g
            JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            WHERE {where}
              AND g.opening_name IS NOT NULL
              AND (CASE WHEN g.player_color='white'
                        THEN (CASE WHEN r.white_accuracy BETWEEN 0 AND 100 THEN r.white_accuracy END) ELSE (CASE WHEN r.black_accuracy BETWEEN 0 AND 100 THEN r.black_accuracy END) END) IS NOT NULL
            GROUP BY g.opening_name
            """,
            params,
        ).fetchall()
        return [
            (r["eco"], r["name"], r["games"], r["acc"], r["win"], r["draw"], r["loss"])
            for r in rows
        ]

    def insights_accuracy_trend(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(game_id, played_at, player_accuracy, opening_name, result, player_color)
        per analysed game, chronological — enough for a rich per-point tooltip."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT g.id AS game_id,
                   g.played_at AS played_at,
                   CASE WHEN g.player_color='white'
                        THEN (CASE WHEN r.white_accuracy BETWEEN 0 AND 100 THEN r.white_accuracy END) ELSE (CASE WHEN r.black_accuracy BETWEEN 0 AND 100 THEN r.black_accuracy END) END AS acc,
                   g.opening_name AS opening_name,
                   g.result AS result,
                   g.player_color AS color
            FROM games g
            JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            WHERE {where}
              AND (CASE WHEN g.player_color='white'
                        THEN (CASE WHEN r.white_accuracy BETWEEN 0 AND 100 THEN r.white_accuracy END) ELSE (CASE WHEN r.black_accuracy BETWEEN 0 AND 100 THEN r.black_accuracy END) END) IS NOT NULL
            ORDER BY g.played_at ASC, g.id ASC
            """,
            params,
        ).fetchall()
        return [
            (r["game_id"], r["played_at"], r["acc"], r["opening_name"], r["result"], r["color"])
            for r in rows
        ]

    def insights_move_scores(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(ply, player_color, score_before_cp, score_before_mate, score_after_cp,
        score_after_mate) for the player's own moves — for the accuracy-by-move-
        number curve. Scores are mover-POV, as stored."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT m.ply AS ply,
                   g.player_color AS color,
                   m.score_before_cp AS sb_cp,
                   m.score_before_mate AS sb_mate,
                   m.score_after_cp AS sa_cp,
                   m.score_after_mate AS sa_mate
            FROM games g
            JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            JOIN move_analyses m ON m.run_id = r.id
            WHERE {where}
              AND ((g.player_color='white' AND m.ply % 2 = 0)
                OR (g.player_color='black' AND m.ply % 2 = 1))
            """,
            params,
        ).fetchall()
        return [
            (r["ply"], r["color"], r["sb_cp"], r["sb_mate"], r["sa_cp"], r["sa_mate"])
            for r in rows
        ]

    def insights_castling_rows(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(pgn, player_color, result) for analysed games — used to detect the
        player's castling choice by replaying moves, and tie it to the outcome."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT g.pgn AS pgn, g.player_color AS color, g.result AS result
            FROM games g
            JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            WHERE {where}
            """,
            params,
        ).fetchall()
        return [(r["pgn"], r["color"], r["result"]) for r in rows]

    def insights_move_quality(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(player_color, classification, count) for the player's own moves,
        split by the colour the player was. The player's plies are the even
        plies when they were White, odd plies when Black."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT g.player_color AS color,
                   m.classification AS cls,
                   COUNT(*) AS n
            FROM games g
            JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            JOIN move_analyses m ON m.run_id = r.id
            WHERE {where}
              AND ((g.player_color='white' AND m.ply % 2 = 0)
                OR (g.player_color='black' AND m.ply % 2 = 1))
            GROUP BY g.player_color, m.classification
            """,
            params,
        ).fetchall()
        return [(r["color"], r["cls"], r["n"]) for r in rows]

    def insights_game_details(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(played_at, player_color, result, termination, accuracy) per game.
        LEFT JOIN so unanalysed games still count for W/D/L and terminations;
        accuracy is None for those."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT g.played_at AS played_at,
                   g.player_color AS color,
                   g.result AS result,
                   g.termination AS termination,
                   CASE WHEN g.player_color='white'
                        THEN (CASE WHEN r.white_accuracy BETWEEN 0 AND 100 THEN r.white_accuracy END) ELSE (CASE WHEN r.black_accuracy BETWEEN 0 AND 100 THEN r.black_accuracy END) END AS acc
            FROM games g
            LEFT JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            WHERE {where}
            """,
            params,
        ).fetchall()
        return [
            (r["played_at"], r["color"], r["result"], r["termination"], r["acc"])
            for r in rows
        ]

    def insights_phase_quality(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(run_id, ply, classification, fen_before, player_color), every ply.

        Not filtered to the player's own moves: the shaper divides each game into
        phases with Lichess's Divider, which reads the whole board sequence, so
        the opponent's positions are needed even though only the player's moves
        are counted."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""
            SELECT r.id AS run, m.ply AS ply, m.classification AS cls,
                   m.fen_before AS fen, g.player_color AS color
            FROM games g
            JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                 AND {standard_run_sql()}
            JOIN move_analyses m ON m.run_id = r.id
            WHERE {where}
            ORDER BY r.id, m.ply
            """,
            params,
        ).fetchall()
        return [(r["run"], r["ply"], r["cls"], r["fen"], r["color"]) for r in rows]

    def insights_game_rows(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(id, played_at, player_color, result, termination, opening_eco, opening_name,
        the user's accuracy, analysed) per game under the filters — the redesigned Insights
        (core/insights_v2.py). Analysed = a complete standard run (RUNS-DEPTH)."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""SELECT g.id, g.played_at, g.player_color, g.result, g.termination,
                       g.opening_eco, g.opening_name,
                       CASE WHEN g.player_color='white' THEN (CASE WHEN r.white_accuracy BETWEEN 0 AND 100 THEN r.white_accuracy END)
                            ELSE (CASE WHEN r.black_accuracy BETWEEN 0 AND 100 THEN r.black_accuracy END) END,
                       r.id IS NOT NULL
                FROM games g
                LEFT JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                     AND {standard_run_sql()}
                WHERE {where}
                ORDER BY g.played_at, g.id""", params).fetchall()
        return [tuple(r) for r in rows]

    def insights_plies(self, flt: "InsightsFilter | None" = None) -> list[tuple]:
        """(game id, player_color, ply, classification, fen_before, score_before_cp,
        score_before_mate, score_after_cp, score_after_mate) for every ply of every analysed
        game under the filters, by game then ply (standard runs only)."""
        where, params = self._insights_where(flt)
        rows = self._conn.execute(
            f"""SELECT g.id, g.player_color, m.ply, m.classification, m.fen_before,
                       m.score_before_cp, m.score_before_mate,
                       m.score_after_cp, m.score_after_mate
                FROM games g
                JOIN analysis_runs r ON r.game_id = g.id AND r.completed_at IS NOT NULL
                     AND {standard_run_sql()}
                JOIN move_analyses m ON m.run_id = r.id
                WHERE {where}
                ORDER BY g.id, m.ply""", params).fetchall()
        return [tuple(r) for r in rows]

"""Games: saving, listing, reading, deleting; the ids sync and analysis look for.

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import logging

import zugzwang.config as C
from zugzwang.core import real_guard
from zugzwang.core.db.model import AttributionPending, GameRecord, RunSummary, _rated_int, speed_from_pgn, standard_run_sql

logger = logging.getLogger("zugzwang.core.database")  # the name these log lines have always carried


class GamesMixin:
    def save_game(
        self,
        *,
        played_at: str,
        player_color: str | None,
        skill_level: int,
        result: str,
        termination: str,
        move_count: int,
        pgn: str,
        final_fen: str,
        opening_eco: str | None = None,
        opening_name: str | None = None,
        source: str = 'local',
        external_id: str | None = None,
        not_owner: bool = False,
        start_ratings: dict | None = None,
        mine: bool = True,
        external_uuid: str | None = None,
    ) -> int:
        """`player_color` None and `not_owner` need the attribution schema
        (`migrate_attribution`). Before it has run, such a game is refused with
        `AttributionPending` rather than stored under a guessed colour — the old
        White default is what W11 was.

        UX-2 C: *mine* False stores the game as someone else's (`games.mine` 0): no aggregate about him reads it, so it
        is never refused. Its side is kept when a name matched; else NULL, or, where the column cannot be NULL (no
        attribution migration), 'white' as a placeholder nothing reads while the game is not his (`set_game_mine`
        asks for the side when he turns it on)."""
        if not mine and player_color is None and not self.attribution_migrated:
            player_color = "white"
        elif (player_color is None or not_owner) and mine and not self.attribution_migrated:
            raise AttributionPending(
                "This game's side cannot be attributed (no configured handle "
                + ("matches either player" if not_owner else "identifies the user")
                + "), and this database has not yet run the attribution migration "
                "that lets a colour be unknown. Set your username in Settings, or run "
                "the migration (FIXPLAN O5)."
            )
        if self.attribution_migrated:
            cur = self._conn.execute(
                """
                INSERT INTO games
                    (played_at, player_color, skill_level, result, termination,
                     move_count, opening_eco, opening_name, pgn, final_fen, source,
                     external_id, speed, rated, ladder_version, not_owner, mine)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    played_at, player_color, skill_level, result, termination,
                    move_count, opening_eco, opening_name, pgn, final_fen, source,
                    external_id, speed_from_pgn(pgn), _rated_int(pgn),
                    C.ENGINE_LADDER_VERSION if source == 'local' else None,
                    int(bool(not_owner)),
                    int(bool(mine)),
                ),
            )
            self._set_start_ratings(cur.lastrowid, start_ratings)
            self._set_external_uuid(cur.lastrowid, external_uuid)
            self._conn.commit()
            logger.info("Game saved id=%s result=%s source=%s", cur.lastrowid, result,
                        source)
            return cur.lastrowid
        cur = self._conn.execute(
            """
            INSERT INTO games
                (played_at, player_color, skill_level, result, termination,
                 move_count, opening_eco, opening_name, pgn, final_fen, source,
                 external_id, speed, rated, ladder_version, mine)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                played_at, player_color, skill_level, result, termination,
                move_count, opening_eco, opening_name, pgn, final_fen, source,
                external_id, speed_from_pgn(pgn),
                _rated_int(pgn),
                # Derived, not a parameter: only a game played here chose a
                # level, so only it can carry a ladder version. A synced game's
                # skill_level is a placeholder 0 and stamping it would assert
                # something about an opponent the app never configured.
                C.ENGINE_LADDER_VERSION if source == 'local' else None,
                int(bool(mine)),
            ),
        )
        self._set_start_ratings(cur.lastrowid, start_ratings)
        self._set_external_uuid(cur.lastrowid, external_uuid)
        self._conn.commit()
        logger.info("Game saved id=%s result=%s source=%s", cur.lastrowid, result, source)
        return cur.lastrowid

    def _set_external_uuid(self, game_id: int, external_uuid: str | None) -> None:
        """SYNC-FIX (v37): Chess.com's game UUID, when the game has one."""
        if external_uuid:
            self._conn.execute("UPDATE games SET external_uuid = ? WHERE id = ?", (str(external_uuid).lower(), game_id))

    def _set_start_ratings(self, game_id: int, ratings: dict | None) -> None:
        """FRIENDS-2 (R1-R3): {"white": {"rating": int|None, "estimated": bool}, "black": ...}."""
        if not ratings:
            return
        vals = []
        for side in ("white", "black"):
            r = ratings.get(side) or {}
            rating = r.get("rating")
            rating = int(rating) if isinstance(rating, (int, float)) and rating > 0 else None
            vals += [rating, (1 if r.get("estimated") else 0) if rating is not None else None]
        self._conn.execute(
            "UPDATE games SET start_white_rating = ?, start_white_est = ?, start_black_rating = ?,"
            " start_black_est = ? WHERE id = ?", (*vals, game_id))

    # ── Platform sync helpers ───────────────────────────────────────────────────

    def existing_external_ids(self, source: str) -> set[str]:
        """The platform game ids a game from *source* must not duplicate: those stored
        for *source* itself **and those stored by a file import**, which carries the
        same chess.com / Lichess id (FIXPLAN IMPORT-EXTID). chess.com ids are numeric
        and Lichess ids eight characters, so the two never collide."""
        rows = self._conn.execute(
            "SELECT external_id FROM games"
            " WHERE source IN (?, 'imported') AND external_id IS NOT NULL",
            (source,),
        ).fetchall()
        return {r["external_id"] for r in rows}

    def known_game_rows(self, sources: tuple[str, ...] | None = None) -> list[tuple]:
        """SYNC-FIX: (id, external_id, external_uuid, played_at, final_fen, move_count) of the stored games a fetched or imported game
        must not duplicate (`game_identity.KnownGames`): those of *sources*, or every game when None. Sync passes its source and
        'imported' (a file import carries the same platform ids, FIXPLAN IMPORT-EXTID)."""
        sql = "SELECT id, external_id, external_uuid, played_at, final_fen, move_count FROM games"
        params: tuple = ()
        if sources:
            sql += f" WHERE source IN ({','.join('?' for _ in sources)})"
            params = tuple(sources)
        return [tuple(r) for r in self._conn.execute(sql, params).fetchall()]

    def known_games(self, sources: tuple[str, ...] | None = None):
        """`known_game_rows` as a `game_identity.KnownGames`."""
        from zugzwang.core.game_identity import KnownGames
        return KnownGames.from_rows(self.known_game_rows(sources))

    def game_pgn(self, game_id: int) -> str:
        row = self._conn.execute("SELECT pgn FROM games WHERE id = ?", (int(game_id),)).fetchone()
        return row[0] if row else ""

    def fill_game_ids(self, game_id: int, *, external_id: str | None = None, external_uuid: str | None = None,
                      commit: bool = True) -> dict:
        """SYNC-FIX: give a stored game the ids a platform just named it by, **filling only what is NULL** (an id is never
        overwritten). A numeric id given to a game that had none moves its Practice items from the `local-<id>` key the coach used
        to the platform id it uses now (`coach.py`, `level.py`: `external_id or local-<id>`), so they are not made again. An id
        another game already holds is not given (the unique indexes would refuse it). Returns what was filled."""
        row = self._conn.execute("SELECT source, external_id, external_uuid FROM games WHERE id = ?", (int(game_id),)).fetchone()
        if row is None:
            return {}
        source, ext, uid = row[0], row[1], row[2]
        done: dict = {}
        if external_id and not ext:
            taken = self._conn.execute("SELECT 1 FROM games WHERE source = ? AND external_id = ? AND id != ?",
                                       (source, str(external_id), int(game_id))).fetchone()
            if not taken:
                self._conn.execute("UPDATE games SET external_id = ? WHERE id = ?", (str(external_id), int(game_id)))
                self._rekey_practice(f"local-{int(game_id)}", str(external_id))
                done["external_id"] = str(external_id)
        if external_uuid and not uid:
            u = str(external_uuid).lower()
            taken = self._conn.execute("SELECT 1 FROM games WHERE source = ? AND external_uuid = ? AND id != ?",
                                       (source, u, int(game_id))).fetchone()
            if not taken:
                self._conn.execute("UPDATE games SET external_uuid = ? WHERE id = ?", (u, int(game_id)))
                done["external_uuid"] = u
        if commit and done:
            self._conn.commit()
        return done

    def _rekey_practice(self, old_key: str, new_key: str) -> None:
        """Practice items of a game move from *old_key* to *new_key*. Where the new key already has the same item (source, ply, kind):
        an unpractised old item is removed; a practised old item replaces an unpractised one; when both were practised, both are kept and
        the old one is retired under a key of its own. Attempts are append-only and never lost (the repair's rule, sync_repair)."""
        def practised(item_id: int) -> bool:
            return self._conn.execute("SELECT 1 FROM practice_attempts WHERE item_id = ?", (item_id,)).fetchone() is not None
        rows = self._conn.execute("SELECT id, source, ply, kind FROM practice_items WHERE game_key = ?", (old_key,)).fetchall()
        for item_id, source, ply, kind in rows:
            clash = self._conn.execute("SELECT id FROM practice_items WHERE source = ? AND game_key = ? AND ply IS ? AND kind = ?",
                                       (source, new_key, ply, kind)).fetchone()
            if clash is None:
                self._conn.execute("UPDATE practice_items SET game_key = ? WHERE id = ?", (new_key, item_id))
            elif not practised(item_id):
                self._conn.execute("DELETE FROM practice_items WHERE id = ?", (item_id,))
            elif not practised(clash[0]):
                self._conn.execute("DELETE FROM practice_items WHERE id = ?", (clash[0],))
                self._conn.execute("UPDATE practice_items SET game_key = ? WHERE id = ?", (new_key, item_id))
            else:
                from datetime import datetime, timezone
                self._conn.execute(
                    "UPDATE practice_items SET game_key = ?, retired_at = ?, retired_why = ? WHERE id = ?",
                    (f"{new_key}#was-{old_key}", datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "the game was given its platform id; an item already there was practised too, so this one is kept, retired",
                     item_id))

    def all_external_ids(self) -> set[str]:
        """Every stored platform game id, whatever its source — what a file import
        must not duplicate."""
        rows = self._conn.execute(
            "SELECT external_id FROM games WHERE external_id IS NOT NULL").fetchall()
        return {r["external_id"] for r in rows}

    def games_pending_analysis(
        self, source: str, min_depth: int = 0, *,
        recent: int | None = None, limit: int | None = None,
    ) -> list[GameRecord]:
        """Synced games of *source* still needing analysis at *min_depth* — the
        resume queue, ordered **newest first** (BETA-PUB Q4, owner 2026-11-12: a user's
        first reviews are of their latest games, not years-old ones; it was oldest
        first before).

        *recent* keeps only games among the source's *recent* most recent games
        (analysed or not): sync analyses the 100 most recent automatically and leaves
        the rest for "Analyse more" (`config.SYNC_AUTO_ANALYSE_RECENT`). *limit* caps
        how many are returned — "Analyse more" in a step the user chose.

        A game is pending unless it already has a *satisfying* **standard** run (RUNS-DEPTH:
        a deeper Analyse again run never stands in for it) — a **complete**
        one (VAL-DEATH: a run cut short by a dead engine used to count as done, so
        nothing ever re-analysed its game) and either a non-Stockfish run (Lichess cloud evals, which store depth 0 but are far
        deeper than any local search and must never be clobbered) or a Stockfish
        run at depth >= ``min_depth``. With ``min_depth=0`` this collapses to the
        old "any run counts" behaviour, so a game analysed at a higher depth is
        skipped when a lower depth is later selected (upgrade-only re-analysis)."""
        params: list = [source, min_depth]
        window = ""
        if recent is not None:
            window = (
                "AND g.id IN (SELECT w.id FROM games w WHERE w.source = ? AND {owned_w}"
                " ORDER BY w.played_at DESC, w.id DESC LIMIT ?)"
            ).replace("{owned_w}", self._not_foreign_sql("w"))
            params += [source, max(0, int(recent))]
        cap = ""
        if limit is not None:
            cap = "LIMIT ?"
            params.append(max(0, int(limit)))
        rows = self._conn.execute(
            """
            SELECT g.id, g.played_at, g.player_color, g.skill_level, g.result,
                   g.termination, g.move_count, g.pgn, g.final_fen,
                   g.opening_eco, g.opening_name, g.source, g.external_id
            FROM games g
            WHERE g.source = ?
              AND {owned}
              AND NOT EXISTS (
                  SELECT 1 FROM analysis_runs r
                  WHERE r.game_id = g.id
                    AND r.completed_at IS NOT NULL
                    AND {standard}
                    AND (r.engine_name != 'Stockfish' OR r.depth >= ?)
              )
              {window}
            ORDER BY g.played_at DESC, g.id DESC
            {cap}
            """.replace("{owned}", self._not_foreign_sql())
               .replace("{standard}", standard_run_sql())
               .replace("{window}", window).replace("{cap}", cap),
            params,
        ).fetchall()
        return [GameRecord(**dict(r)) for r in rows]

    def games_pending_for_sync(self, source: str, min_depth: int = 0, *,
                               recent: int, gap_limit: int) -> list[GameRecord]:
        """What a sync analyses automatically (BETA-PUB Q4; FIX-B8 D, owner note 12), newest first: the pending
        games among the source's *recent* most recent games, and up to *gap_limit* pending games played on or
        after the source's oldest game with a satisfying standard run (a gap: a game a later sync brought in,
        dated inside the span already analysed). Q4's first-sync backlog, every game older than the oldest
        analysed one, still waits for "Analyse more". Before FIX-B8 a gap was never analysed by any sync, so
        Settings' "N games from Chess.com waiting for analysis" stayed after every sync."""
        window = self.games_pending_analysis(source, min_depth, recent=recent)
        oldest = self._conn.execute(
            """SELECT MIN(g.played_at) FROM games g
               WHERE g.source = ? AND {owned}
                 AND EXISTS (SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id
                             AND r.completed_at IS NOT NULL AND {standard}
                             AND (r.engine_name != 'Stockfish' OR r.depth >= ?))"""
            .replace("{owned}", self._not_foreign_sql()).replace("{standard}", standard_run_sql()),
            (source, min_depth),
        ).fetchone()[0]
        seen = {g.id for g in window}
        gaps: list[GameRecord] = []
        if oldest is not None and gap_limit > 0:
            for g in self.games_pending_analysis(source, min_depth):
                if len(gaps) >= gap_limit or (g.played_at or "") < oldest:
                    break               # newest first: the rest are older still
                if g.id not in seen:
                    gaps.append(g)
        out = window + gaps
        out.sort(key=lambda g: (g.played_at or "", g.id), reverse=True)
        return out

    def games_with_standard_run(self, game_ids, min_depth: int = 0) -> set[int]:
        """Of *game_ids*, those that already have a satisfying complete standard run — the
        test `games_pending_analysis` makes, for an explicit set of games of any source
        (UI-BUILD-3 E: Import PGN's games are analysed at depth 14)."""
        ids = [int(g) for g in game_ids]
        if not ids:
            return set()
        ph = ",".join("?" for _ in ids)
        rows = self._conn.execute(
            f"""SELECT DISTINCT r.game_id FROM analysis_runs r
                WHERE r.game_id IN ({ph}) AND r.completed_at IS NOT NULL
                  AND {standard_run_sql()}
                  AND (r.engine_name != 'Stockfish' OR r.depth >= ?)""",
            (*ids, int(min_depth)),
        ).fetchall()
        return {int(r[0]) for r in rows}

    def list_games(self, limit: int | None = None) -> list[GameRecord]:
        sql = """
            SELECT id, played_at, player_color, skill_level, result, termination,
                   move_count, pgn, final_fen, opening_eco, opening_name, source,
                   speed, ladder_version
            FROM games
            ORDER BY played_at DESC
        """
        params: tuple = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)
        rows = self._conn.execute(sql, params).fetchall()
        return [GameRecord(**dict(r)) for r in rows]

    def list_games_with_runs(
        self, limit: int | None = None
    ) -> list[tuple[GameRecord, RunSummary | None]]:
        """`list_games`, plus whether each game has a run and what it scored.

        Exists because calling `load_latest_run` per game was 1 859 unindexed
        scans of `analysis_runs` — 26 ms, growing with the library, and it only
        ever used three of the eight columns it loaded. The correlated subquery is
        a deliberate literal transcription of `load_standard_run`'s ordering (the
        standard run first, RUNS-DEPTH, then the latest), so the two cannot disagree
        about which run a list shows; it is also the form a `LIMIT` still applies to.

        `None` means no run. A run with `None` accuracies is a different thing —
        analysed before v4 added the columns — which is why this returns a summary
        object rather than a bare pair of floats.

        The form depends on `idx_analysis_runs_game`: unindexed, the subquery is
        1 859 table scans and no faster than the loop it replaces. That is safe here
        only because this is never called on a read-only handle, which cannot create
        the index — if it ever is, switch to a materialised `GROUP BY game_id`, which
        measured the same 1.8 ms with or without it.
        """
        sql = """
            SELECT g.id, g.played_at, g.player_color, g.skill_level, g.result,
                   g.termination, g.move_count, g.pgn, g.final_fen,
                   g.opening_eco, g.opening_name, g.source, g.speed,
                   g.ladder_version, g.external_id,
                   g.start_white_rating, g.start_black_rating, g.start_white_est, g.start_black_est,
                   r.id AS run_id, r.white_accuracy, r.black_accuracy
            FROM games g
            LEFT JOIN analysis_runs r ON r.id = (
                SELECT s.id FROM analysis_runs s
                WHERE s.game_id = g.id AND s.completed_at IS NOT NULL
                ORDER BY {standard} DESC, s.id DESC LIMIT 1
            )
            ORDER BY g.played_at DESC
        """.replace("{standard}", standard_run_sql("s"))
        params: tuple = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)
        out: list[tuple[GameRecord, RunSummary | None]] = []
        for r in self._conn.execute(sql, params):
            d = dict(r)
            run_id = d.pop("run_id")
            wa, ba = d.pop("white_accuracy"), d.pop("black_accuracy")
            # ACC-FIX C2: a stored accuracy outside 0-100 is never handed on (core/real_guard.py)
            wa = wa if wa is None or real_guard.ok("accuracy", wa) else None
            ba = ba if ba is None or real_guard.ok("accuracy", ba) else None
            out.append((
                GameRecord(**d),
                None if run_id is None else RunSummary(run_id, wa, ba),
            ))
        return out

    def get_game(self, game_id: int) -> GameRecord | None:
        row = self._conn.execute(
            "SELECT * FROM games WHERE id = ?", (game_id,)
        ).fetchone()
        return GameRecord(**dict(row)) if row else None

    def update_game_opening(
        self, game_id: int, eco: str, name: str
    ) -> None:
        self._conn.execute(
            "UPDATE games SET opening_eco=?, opening_name=? WHERE id=? AND opening_eco IS NULL",
            (eco, name, game_id),
        )
        self._conn.commit()

    def repair_player_colors(self, usernames: list[str]) -> int:
        """Re-detect player_color from each stored PGN's headers using the
        player's known username(s) and correct any mismatches. Only games whose
        PGN carries real platform handles are touched (imported / lichess /
        chesscom); local games vs Stockfish use 'You' headers and are left
        alone. Returns the number of rows changed.

        A game neither of whose players is in *usernames* is left as it is. The
        settings hold one handle per platform, so a game from another of the
        user's accounts matches nothing; resetting it to the import default
        ('white') is what put 826 games on the wrong side (W11), and every sync
        re-ran it."""
        # Imported locally to avoid a module-level cycle (import_pgn is Qt-free).
        import io as _io

        import chess.pgn as _pgn

        from ..import_pgn import attribute

        wanted = [u for u in usernames if u and u.strip()]
        if not wanted:
            return 0
        migrated = self.attribution_migrated

        ph, _params = self._insights_in_clause()
        rows = self._conn.execute(
            f"SELECT id, pgn, player_color FROM games WHERE source IN ({ph})",
            tuple(C.INSIGHTS_SOURCES),
        ).fetchall()

        changed = 0
        for r in rows:
            headers = _pgn.read_headers(_io.StringIO(r["pgn"]))
            if headers is None:
                continue
            side = attribute(headers, wanted)
            if side.color is not None and side.color != r["player_color"]:
                # Former handles count (handles.former_handles), so a pre-rename
                # game is the user's and gets the side the old name played.
                self._conn.execute(
                    "UPDATE games SET player_color=? WHERE id=?", (side.color, r["id"])
                )
                changed += 1
            elif side.not_owner and migrated:
                # Not the user's game: marked, and its colour cleared rather than
                # left as a guess. Without the migration a game stays as it is.
                cur = self._conn.execute(
                    "UPDATE games SET not_owner=1, player_color=NULL"
                    " WHERE id=? AND (not_owner=0 OR player_color IS NOT NULL)", (r["id"],))
                changed += cur.rowcount
        if changed:
            self._conn.commit()
        logger.info("repair_player_colors: corrected %d games", changed)
        return changed

    #: UX-2 C: the sources whose side the app knows from where the game was played (Play, Spar, a friend game): turning
    #: such a game back on keeps its stored side when no linked username names a player
    SIDE_KNOWN_SOURCES = ("local", "coach", "friends")

    def set_game_mine(self, game_id: int, mine: bool, *, side: str | None = None,
                      usernames: list[str] | None = None) -> dict:
        """UX-2 C, "This is my game" (Review's switch): mark one game his or not. Off keeps everything stored (its side,
        its coach moments, its Practice items: hidden while it is off, never deleted). On: the side is *side* when given,
        else the player a linked username (or a former handle) names, else the stored side of a game played here
        (`SIDE_KNOWN_SOURCES`); with none of them nothing changes and the answer asks for the side
        (`{"needsSide": True}`). Returns {"mine", "playerColor", "sideChanged"}; `sideChanged` says the stored side
        moved (the caches read from it, pattern facts and Maia's rows, are then stale)."""
        import io as _io

        import chess.pgn as _pgn

        from ..import_pgn import attribute

        row = self._conn.execute("SELECT pgn, player_color, source FROM games WHERE id = ?", (int(game_id),)).fetchone()
        if row is None:
            raise RuntimeError(f"no game with id {game_id}")
        pgn, stored, source = row[0], row[1], row[2]
        if not mine:
            self._conn.execute("UPDATE games SET mine = 0 WHERE id = ?", (int(game_id),))
            self._conn.commit()
            return {"mine": False, "playerColor": stored, "sideChanged": False}
        colour = side if side in ("white", "black") else None
        if colour is None:
            headers = _pgn.read_headers(_io.StringIO(pgn or ""))
            names = [u for u in (usernames or []) if u and u.strip()]
            if headers is not None and names:
                colour = attribute(headers, names).color
        if colour is None and source in self.SIDE_KNOWN_SOURCES and stored in ("white", "black"):
            colour = stored
        if colour is None:
            return {"mine": False, "playerColor": stored, "needsSide": True, "sideChanged": False}
        if self.attribution_migrated:
            self._conn.execute("UPDATE games SET mine = 1, player_color = ?, not_owner = 0 WHERE id = ?",
                               (colour, int(game_id)))
        else:
            self._conn.execute("UPDATE games SET mine = 1, player_color = ? WHERE id = ?", (colour, int(game_id)))
        self._conn.commit()
        return {"mine": True, "playerColor": colour, "sideChanged": colour != stored}

    def delete_game(self, game_id: int) -> int:
        """Delete one game and, by `ON DELETE CASCADE`, its runs and plies. Returns
        the number of games deleted (0 or 1)."""
        cur = self._conn.execute("DELETE FROM games WHERE id=?", (game_id,))
        self._conn.commit()
        return cur.rowcount

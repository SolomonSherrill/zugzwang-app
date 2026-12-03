"""Friends' public games, stored apart from the user's (FRIENDS-1).

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""


class FriendsMixin:
    # ── friends' games (FRIENDS-1; never read by Games or Insights) ───────────

    _FRIEND_COLS = ("site", "platform_id", "player", "white", "black", "white_elo", "black_elo",
                    "result", "time_control", "base_s", "inc_s", "speed", "rated", "termination",
                    "ended_at", "eco", "opening", "first_move", "pgn")

    def save_friend_games(self, rows: list[dict]) -> int:
        """Store a friend's fetched games; a game already stored for that player is kept as it is.
        Returns how many were new."""
        cols = self._FRIEND_COLS
        before = self._conn.total_changes
        try:
            self._conn.executemany(
                f"INSERT OR IGNORE INTO friend_games ({', '.join(cols)}) VALUES "
                f"({', '.join('?' for _ in cols)})",
                [tuple(r.get(c) for c in cols) for r in rows])
        except BaseException:
            self._conn.rollback()
            raise
        self._conn.commit()
        return self._conn.total_changes - before

    def friend_player(self, site: str, username: str) -> dict | None:
        row = self._conn.execute(
            "SELECT site, username, fetched_at, oldest, complete FROM friend_players "
            "WHERE site = ? AND username = ?", (site, username)).fetchone()
        return dict(row) if row else None

    def set_friend_player(self, site: str, username: str, *, fetched_at: str | None = None,
                          oldest: str | None = None, complete: bool | None = None) -> None:
        cur = self.friend_player(site, username) or {}
        self._conn.execute(
            "INSERT OR REPLACE INTO friend_players (site, username, fetched_at, oldest, complete) "
            "VALUES (?, ?, ?, ?, ?)",
            (site, username, fetched_at or cur.get("fetched_at"), oldest or cur.get("oldest"),
             int(complete if complete is not None else bool(cur.get("complete")))))
        self._conn.commit()

    def friend_games_of(self, players: list[tuple[str, str]]) -> list[dict]:
        """Every stored game of these (site, username) players, without the PGN, newest first."""
        if not players:
            return []
        cols = [c for c in self._FRIEND_COLS if c != "pgn"]
        where = " OR ".join("(site = ? AND player = ?)" for _ in players)
        rows = self._conn.execute(
            f"SELECT id, {', '.join(cols)} FROM friend_games WHERE {where} "
            "ORDER BY ended_at DESC", [v for p in players for v in p]).fetchall()
        return [dict(r) for r in rows]

    def friend_game(self, game_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM friend_games WHERE id = ?", (game_id,)).fetchone()
        return dict(row) if row else None

    def latest_friend_game(self, site: str, username: str) -> str | None:
        row = self._conn.execute(
            "SELECT MAX(ended_at) FROM friend_games WHERE site = ? AND player = ?",
            (site, username)).fetchone()
        return row[0] if row else None

    def delete_friend_data(self, players: list[tuple[str, str]] | None = None) -> int:
        """Forget friends' games: these players', or every friend's (None)."""
        if players is None:
            n = self._conn.execute("DELETE FROM friend_games").rowcount
            self._conn.execute("DELETE FROM friend_players")
        else:
            n = 0
            for site, user in players:
                n += self._conn.execute("DELETE FROM friend_games WHERE site = ? AND player = ?",
                                        (site, user)).rowcount
                self._conn.execute("DELETE FROM friend_players WHERE site = ? AND username = ?",
                                   (site, user))
        self._conn.commit()
        return n

    def friend_game_saved(self, game_id: str) -> int | None:
        """The library id of the friend game the server knows as *game_id* (FRIENDS-2), or None."""
        row = self._conn.execute("SELECT id FROM games WHERE source = 'friends' AND external_id = ?",
                                 (game_id,)).fetchone()
        return row[0] if row else None

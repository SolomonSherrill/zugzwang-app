"""Games against Spar's coach and Play's Humanlike (COACH-3).

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import sqlite3
from datetime import datetime, timezone


class OpponentsMixin:
    def save_opponent_game(self, *, game_id: int, opponent: str, engine: str, model: str | None, label: int | None,
                           target: int | None, shown: int | None, option: str | None, aim: str | None,
                           speed: str | None, score: float | None, moments: list, reason: str | None) -> None:
        """COACH-3: the opponent's record of one finished game (opponent_games)."""
        import json as _json
        from zugzwang.core import real_guard
        real_guard.check("score", score, "a game's score")      # ACC-FIX C2
        self._conn.execute(
            "INSERT OR REPLACE INTO opponent_games (game_id, opponent, engine, model, label, target, shown, option, aim,"
            " speed, score, moments, reason, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (game_id, opponent, engine, model, label, target, shown, option, aim, speed, score, _json.dumps(moments),
             reason, datetime.now(timezone.utc).isoformat()))
        self._conn.commit()

    def opponent_scores(self, opponent: str) -> list[float]:
        """The user's scores against *opponent*, oldest first (the strength by results). UX-2 C: a game he turned off
        ("This is my game") is not one of his results."""
        mine = self.mine_sql("g")
        hidden = ("" if mine == "1" else
                  f" AND NOT EXISTS (SELECT 1 FROM games g WHERE g.id = opponent_games.game_id AND NOT ({mine}))")
        return [float(r[0]) for r in self._conn.execute(
            "SELECT score FROM opponent_games WHERE opponent = ? AND score IS NOT NULL"
            f" AND COALESCE(option, '') != 'rating'{hidden} ORDER BY at, game_id",
            (opponent,))]

    def opponent_games(self, opponent: str, limit: int = 20) -> list[sqlite3.Row]:
        """The latest games against *opponent*, newest first, with the game's own fields."""
        prev = self._conn.row_factory
        self._conn.row_factory = sqlite3.Row
        try:
            return self._conn.execute(
                "SELECT o.*, g.played_at, g.result, g.player_color, g.termination, g.move_count"
                " FROM opponent_games o JOIN games g ON g.id = o.game_id WHERE o.opponent = ?"
                " ORDER BY o.at DESC, o.game_id DESC LIMIT ?", (opponent, limit)).fetchall()
        finally:
            self._conn.row_factory = prev

    def opponent_game(self, game_id: int) -> sqlite3.Row | None:
        prev = self._conn.row_factory
        self._conn.row_factory = sqlite3.Row
        try:
            return self._conn.execute("SELECT * FROM opponent_games WHERE game_id = ?", (game_id,)).fetchone()
        finally:
            self._conn.row_factory = prev

    def spar_moment_rows(self) -> list[tuple[int, str]]:
        """(game id, moments JSON) of every game against Spar's coach (FIX-1 B3: Practice's retirement reads them)."""
        return [(r[0], r[1]) for r in self._conn.execute(
            "SELECT game_id, moments FROM opponent_games WHERE opponent = 'coach' ORDER BY game_id")]

"""Practice's items and its append-only attempt log (COACH-2).

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import sqlite3
from datetime import datetime, timezone


class PracticeMixin:
    # ── Practice (COACH-2 C) ──────────────────────────────────────────────────

    _ITEM_COLS = ("source", "kind", "theme", "grp", "fen", "answer_uci", "line_json", "played_uci", "opp_uci",
                  "opp_label", "threat_fen", "game_id", "game_key", "ply", "played_at", "opponent", "puzzle_id",
                  "puzzle_rating", "created_at")

    def add_practice_items(self, items: list) -> list[int]:
        """Insert core/practice.Item rows not already there (by game and ply, or by puzzle); the new ids."""
        import json as _json
        now = datetime.now(timezone.utc).isoformat()
        ids = []
        for it in items:
            vals = (it.source, it.kind, it.theme, it.grp, it.fen, it.answer_uci, _json.dumps(it.line_uci),
                    it.played_uci, it.opp_uci, it.opp_label, it.threat_fen, it.game_id, it.game_key, it.ply,
                    it.played_at, it.opponent, it.puzzle_id, it.puzzle_rating, it.created_at or now)
            cur = self._conn.execute(
                f"INSERT OR IGNORE INTO practice_items ({', '.join(self._ITEM_COLS)}) "
                f"VALUES ({', '.join('?' * len(self._ITEM_COLS))})", vals)
            if cur.rowcount:
                ids.append(cur.lastrowid)
        self._conn.commit()
        return ids

    def practice_items(self, *, retired: bool = False) -> list[sqlite3.Row]:
        """Practice's items, the live ones only unless *retired* (FIX-1 B3: a retired item keeps its row and its attempts,
        and an answer to it already on screen is still taken). UX-2 C: the live ones leave out the items of a game turned
        off ("This is my game"): hidden while it is off, never deleted; *retired* reads every row, as before."""
        prev = self._conn.row_factory
        self._conn.row_factory = sqlite3.Row
        try:
            mine = self.mine_sql("g")
            hidden = ("" if mine == "1" else
                      f" AND NOT EXISTS (SELECT 1 FROM games g WHERE g.id = practice_items.game_id AND NOT ({mine}))")
            where = "" if retired else " WHERE retired_at IS NULL" + hidden
            return self._conn.execute(f"SELECT * FROM practice_items{where} ORDER BY id").fetchall()
        finally:
            self._conn.row_factory = prev

    def practice_attempt_rows(self) -> list[sqlite3.Row]:
        """The attempt log, oldest first. UX-2 C: the attempts on the items of a game turned off ("This is my game")
        are left out, as its items are (Practice's panel figures read this): hidden while it is off, never deleted."""
        prev = self._conn.row_factory
        self._conn.row_factory = sqlite3.Row
        try:
            mine = self.mine_sql("g")
            hidden = ("" if mine == "1" else
                      " WHERE NOT EXISTS (SELECT 1 FROM practice_items i JOIN games g ON g.id = i.game_id"
                      f" WHERE i.id = practice_attempts.item_id AND NOT ({mine}))")
            return self._conn.execute(f"SELECT * FROM practice_attempts{hidden} ORDER BY at, id").fetchall()
        finally:
            self._conn.row_factory = prev

    def add_practice_attempt(self, *, item_id: int, kind: str, source: str, at: str, answer_uci: str | None,
                             correct: bool, time_ms: int | None, hint: bool, revealed: bool, loss: float | None,
                             session: str | None) -> int:
        """Append one attempt (the log is append-only)."""
        from zugzwang.core import real_guard
        real_guard.check("practice_loss", loss, "a Practice answer's loss")      # ACC-FIX C2: refused, never stored
        cur = self._conn.execute(
            "INSERT INTO practice_attempts (item_id, kind, source, at, answer_uci, correct, time_ms, hint, revealed,"
            " loss, session) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (item_id, kind, source, at, answer_uci, int(correct), time_ms, int(hint), int(revealed), loss, session))
        self._conn.commit()
        return cur.lastrowid

    def practice_keys_for_game(self, game_key: str) -> set[tuple[int, str]]:
        """(ply, kind) of the game's Practice items ("Added to Practice" in its report)."""
        return {(r[0], r[1]) for r in self._conn.execute(
            "SELECT ply, kind FROM practice_items WHERE source = 'game' AND game_key = ? AND retired_at IS NULL",
            (game_key,))}

    def practice_game_item_keys(self) -> list[tuple[int, str, int, str, bool]]:
        """(id, game key, ply, kind, retired) of every item from a game (FIX-1 B3's retirement reads them)."""
        return [(r[0], r[1], r[2], r[3], r[4] is not None) for r in self._conn.execute(
            "SELECT id, game_key, ply, kind, retired_at FROM practice_items WHERE source = 'game' ORDER BY id")]

    def set_practice_retired(self, retire: list[int], revive: list[int], why: str) -> int:
        """FIX-1 B3: mark items retired (the fixed rules no longer make them) or live again (they make them again); the
        attempt log is not touched. The rows changed."""
        now = datetime.now(timezone.utc).isoformat()
        n = 0
        for i in range(0, len(retire), 500):
            chunk = retire[i:i + 500]
            n += self._conn.execute(
                f"UPDATE practice_items SET retired_at = ?, retired_why = ? WHERE retired_at IS NULL"
                f" AND id IN ({','.join('?' * len(chunk))})", (now, why, *chunk)).rowcount
        for i in range(0, len(revive), 500):
            chunk = revive[i:i + 500]
            n += self._conn.execute(
                f"UPDATE practice_items SET retired_at = NULL, retired_why = NULL WHERE retired_at IS NOT NULL"
                f" AND id IN ({','.join('?' * len(chunk))})", chunk).rowcount
        self._conn.commit()
        return n

    def pick_probe_puzzle(self, tag: str, rating: float, rng: int) -> tuple | None:
        """One unseen puzzle tagged *tag* within *rng* of *rating*: never attempted in Puzzles and not already a
        Practice item. (id, fen, moves, rating) or None. No puzzles downloaded: None."""
        try:
            row = self._conn.execute(
                """SELECT p.id, p.fen, p.moves_uci, p.rating FROM puzzles p
                   JOIN puzzle_themes_fts f ON p.rowid = f.rowid
                   WHERE puzzle_themes_fts MATCH ? AND p.rating BETWEEN ? AND ?
                     AND NOT EXISTS (SELECT 1 FROM puzzle_attempts a WHERE a.puzzle_id = p.id)
                     AND NOT EXISTS (SELECT 1 FROM practice_items i WHERE i.puzzle_id = p.id)
                   ORDER BY RANDOM() LIMIT 1""",
                (f'"{tag}"', int(rating - rng), int(rating + rng))).fetchone()
        except sqlite3.OperationalError:
            return None
        return tuple(row) if row else None

"""Check my line's kept checks (CHECK-1 B5; CHECK.md): this computer only.

Part of Database (zugzwang/core/database.py). Nothing here is ever sent: Friends' sync, shared PGNs, reports and uploads
read none of it, and the release's scan (`release/scan_public.py`) fails a published file that holds a note.
"""

import json


class LineChecksMixin:
    def save_line_check(self, *, at: str, screen: str, game_id: int | None, ply: int | None, start_fen: str,
                        moves: list[str], expect: str, note: str | None, verdict: str | None, result: str) -> int:
        cur = self._conn.execute(
            "INSERT INTO line_checks (at, screen, game_id, ply, start_fen, moves, expect, note, verdict, result)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (at, screen, game_id, ply, start_fen, json.dumps(list(moves)), expect, note, verdict, result))
        self._conn.commit()
        return int(cur.lastrowid)

    def count_line_checks(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM line_checks").fetchone()[0])

    def line_checks(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, at, screen, game_id, ply, start_fen, moves, expect, note, verdict, result FROM line_checks"
            " ORDER BY id").fetchall()
        keys = ("id", "at", "screen", "game_id", "ply", "start_fen", "moves", "expect", "note", "verdict", "result")
        return [dict(zip(keys, r)) for r in rows]

    def delete_line_checks(self) -> int:
        n = self.count_line_checks()
        self._conn.execute("DELETE FROM line_checks")
        self._conn.commit()
        return n

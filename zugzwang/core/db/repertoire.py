"""The repertoire: openings saved per opening and colour (OPEN-6).

Part of Database (zugzwang/core/database.py), split out by area in CLEAN-1 D; the methods are unchanged.
"""

import logging
import sqlite3
import urllib.parse
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class RepertoireMixin:
    # ── the repertoire (OPEN-6 C, v31) ──────────────────────────────────────

    def repertoire_rows(self) -> list[dict]:
        """Every repertoire row (saved and removed), oldest first."""
        return [dict(r) for r in self._conn.execute(
            "SELECT family, color, saved, how, added_at, removed_at FROM repertoire ORDER BY added_at, family, color")]

    def repertoire_save(self, family: str, color: str, how: str = "saved") -> bool:
        """Save an opening in a colour (again, if it was removed). Returns whether it was not saved before."""
        if color not in ("white", "black"):
            raise ValueError(f"unknown colour: {color!r}")
        now = datetime.now(timezone.utc).isoformat()
        with self._conn:
            row = self._conn.execute("SELECT saved FROM repertoire WHERE family=? AND color=?", (family, color)).fetchone()
            if row is not None and row[0]:
                return False
            self._conn.execute(
                "INSERT INTO repertoire (family, color, saved, how, added_at, removed_at) VALUES (?,?,1,?,?,NULL) "
                "ON CONFLICT(family, color) DO UPDATE SET saved=1, how=excluded.how, added_at=excluded.added_at, "
                "removed_at=NULL", (family, color, how, now))
        return True

    def repertoire_join(self, family: str, color: str) -> bool:
        """An opening whose training starts joins on its own, unless it has a row already (saved, or removed by hand).
        Returns whether it joined."""
        if color not in ("white", "black"):
            raise ValueError(f"unknown colour: {color!r}")
        with self._conn:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO repertoire (family, color, saved, how, added_at) VALUES (?,?,1,'trained',?)",
                (family, color, datetime.now(timezone.utc).isoformat()))
        joined = cur.rowcount > 0
        if joined:
            self._check_joined(family, color)
        return joined

    def _check_joined(self, family: str, color: str) -> bool:
        """W34 (FIX-1 F2): a row the auto-join wrote was missing from one saved database, though the reply listed it and
        the cause was not found. After a join, the row is read back through a connection of its own (read only), which
        sees only what reached the file: missing, the transaction still open on this connection is committed and an
        error logged with what it saw, so the next time it happens the log says how. Returns whether it was there."""
        path = getattr(self, "path", None)
        if path is None:
            return True
        open_tx = self._conn.in_transaction
        try:
            ro = sqlite3.connect(f"file:{urllib.parse.quote(str(path))}?mode=ro", uri=True, timeout=5)
            try:
                found = ro.execute("SELECT 1 FROM repertoire WHERE family=? AND color=?", (family, color)).fetchone()
            finally:
                ro.close()
        except sqlite3.Error as exc:
            logger.warning("W34 check: the repertoire row could not be read back (%s)", exc)
            return True
        if found is None:
            logger.error("W34: the joined repertoire row (%s, %s) is not in the file after the commit; "
                         "this connection in a transaction: %s", family, color, open_tx)
            if self._conn.in_transaction:
                self._conn.commit()
            return False
        return True

    def repertoire_remove(self, family: str, color: str) -> bool:
        """Remove an opening from the repertoire; its lines' schedules are kept. Returns whether it was saved."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE repertoire SET saved=0, removed_at=? WHERE family=? AND color=? AND saved=1",
                (datetime.now(timezone.utc).isoformat(), family, color))
        return cur.rowcount > 0

    def repertoire_change_color(self, family: str, color: str) -> str:
        """Move a saved opening to the other colour (the schedules stay with their colour). Returns the new colour."""
        other = "black" if color == "white" else "white"
        row = self._conn.execute("SELECT how FROM repertoire WHERE family=? AND color=? AND saved=1",
                                 (family, color)).fetchone()
        if row is None:
            raise ValueError(f"{family} is not saved as {color}")
        self.repertoire_remove(family, color)
        self.repertoire_save(family, other, how=row[0])
        return other

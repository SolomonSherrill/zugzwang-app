"""SYNC-FIX (APPROVED 2026-12-10; BETA.md "SYNC-FIX" S5): storing what a sync fetched, without ever storing a game twice.

Separate from the sidecar's SyncRunner so the proof (review/scratch/syncfix) runs the app's own code against Chess.com's live API on a
copy without analysing anything. Order, per fetched game:

  1. known by its platform id or its UUID (`game_identity.KnownGames.match_ids`): not stored; the stored game is given whichever of the
     two ids it lacked (`Database.fill_game_ids`, NULLs only). This happens before the guard looks, and stands even when it stops: it
     only fills an id the platform named a game already recognised by its other id;
  2. otherwise "new by id". Of those, a game whose content matches one stored game (start time, final position, plies, moves) is never
     stored (belt and braces);
  3. the guard: when those content matches are at least `SYNC_COPY_GUARD_MIN` and more than `SYNC_COPY_GUARD_SHARE` of the games new by
     id, the sync stops: no game is stored and no id is written from a content match, and `StoreResult.stopped` holds the message for
     the user;
  4. otherwise the content matches give their stored game the ids it lacked, and the rest are stored.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from zugzwang.core.db.model import AttributionPending
from zugzwang.core.game_identity import copy_guard, copy_guard_message

logger = logging.getLogger(__name__)

SITE_NAMES = {"chesscom": "Chess.com", "lichess": "Lichess"}


def _mark_key(source: str, username: str) -> str:
    return f"sync_mark:{source}:{(username or '').strip().lower()}"


def sync_since(db, source: str, username: str) -> str | None:
    """WEB-1 C (WEB.md Y7): where an incremental sync of this account starts: the newest game of its last *completed* sync
    (`set_sync_mark`); None when no sync of it has completed, and the sync then reads the whole history. A sync cancelled or
    stopped part way writes no mark, so the games it did not store are fetched by the next (Lichess sends the newest first:
    the newest stored game is no sign that the older ones are). By the account, not the source alone: a new username's games
    are fetched whole the first time."""
    if not (username or "").strip():
        return None
    row = db._conn.execute("SELECT value FROM meta WHERE key=?", (_mark_key(source, username),)).fetchone()
    return row[0] if row and row[0] else None


def set_sync_mark(db, source: str, username: str, games, since: str | None) -> str | None:
    """A sync of this account completed: every game it fetched is stored or known. The mark is the newest of them (or the
    mark it started from, when it fetched nothing newer)."""
    times = [pg.played_at for pg in games if getattr(pg, "played_at", None)]
    mark = max([t for t in times + [since] if t], default=None)
    if mark is not None and (username or "").strip():
        db._conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (_mark_key(source, username), mark))
        db._conn.commit()
    return mark


def unread_ids_message(site: str, n: int) -> str:
    """SYNC-FIX C5: the warning when a sync stored games whose id it could not read (each checked first against the library by its
    content: the start time, final position and moves). A game whose id cannot be read is never stored silently as new."""
    games = f"{n} game{'s' if n != 1 else ''}"
    return (f"{games} from {site} came without a game id Zugzwang could read, so "
            f"{'they were' if n != 1 else 'it was'} added after checking by {'their' if n != 1 else 'its'} moves that "
            f"{'they are' if n != 1 else 'it is'} not already in your library.")


def _label(pgn: str) -> str:
    """"White vs Black" from a PGN's headers (the sync warning's words, as before)."""
    import re
    tags = dict(re.findall(r'^\[(\w+) "(.*)"\]', pgn or "", re.M))
    return f"{tags.get('White', '?')} vs {tags.get('Black', '?')}"


@dataclass
class StoreResult:
    new: int = 0                    # games stored
    known_by_id: int = 0            # recognised by platform id or UUID
    known_by_content: int = 0       # recognised by content only (never stored)
    ids_filled: int = 0             # stored games given an id they lacked
    stopped: str | None = None      # the guard's message, when it stopped the sync
    skipped: list[str] = field(default_factory=list)   # AttributionPending messages
    stored_ids: list[int] = field(default_factory=list)
    stored_without_id: int = 0      # SYNC-FIX C5: stored with no platform id read (checked by content first); never silent


def store_fetched(db, source: str, games, *, cancelled=lambda: False) -> StoreResult:
    """Store the games of *source* that are really new (see the module's docstring). *games* are ParsedGame objects."""
    steps = store_fetched_steps(db, source, games, cancelled=cancelled)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


#: games looked at between two of store_fetched_steps' yields
STORE_STEP = 50


def store_fetched_steps(db, source: str, games, *, cancelled=lambda: False):
    """store_fetched in steps (WEB-1 C: the website stores a sync between requests): the same order and the same guard,
    over the whole fetch, before anything is stored; it yields None every STORE_STEP games and returns the StoreResult."""
    res = StoreResult()
    known = db.known_games((source, "imported"))
    new_by_id = []
    for n, pg in enumerate(games):
        if n and n % STORE_STEP == 0:
            yield None
        gid = known.match_ids(pg.external_id, getattr(pg, "external_uuid", None))
        if gid is not None:
            res.known_by_id += 1
            filled = db.fill_game_ids(gid, external_id=pg.external_id, external_uuid=getattr(pg, "external_uuid", None),
                                      commit=False)
            if filled:
                res.ids_filled += 1
                known.learn(gid, filled.get("external_id"), filled.get("external_uuid"))
            continue
        new_by_id.append(pg)
    db._conn.commit()
    content = []
    rest = []
    for n, pg in enumerate(new_by_id):
        if n and n % STORE_STEP == 0:
            yield None
        gid = known.match_content(pg.played_at, pg.final_fen, pg.move_count, pg.pgn, db.game_pgn)
        (content.append((pg, gid)) if gid is not None else rest.append(pg))
    res.known_by_content = len(content)
    if copy_guard(len(content), len(new_by_id)):
        res.stopped = copy_guard_message(SITE_NAMES.get(source, source), len(content))
        logger.warning("sync %s stopped by the copy guard: %d of %d games new by id match stored games by content",
                       source, len(content), len(new_by_id))
        return res
    for pg, gid in content:
        filled = db.fill_game_ids(gid, external_id=pg.external_id, external_uuid=getattr(pg, "external_uuid", None), commit=False)
        if filled:
            res.ids_filled += 1
            known.learn(gid, filled.get("external_id"), filled.get("external_uuid"))
    db._conn.commit()
    for n, pg in enumerate(rest):
        if n and n % STORE_STEP == 0:
            yield None
        if cancelled():
            break
        # a game this very fetch named twice is stored once
        if known.match_ids(pg.external_id, getattr(pg, "external_uuid", None)) is not None:
            continue
        try:
            gid = db.save_game(
                played_at=pg.played_at, player_color=pg.player_color, skill_level=0, result=pg.result,
                termination=pg.termination, move_count=pg.move_count, pgn=pg.pgn, final_fen=pg.final_fen,
                opening_eco=pg.opening_eco, opening_name=pg.opening_name, source=source,
                external_id=pg.external_id, not_owner=pg.not_owner, external_uuid=getattr(pg, "external_uuid", None),
            )
        except AttributionPending as exc:
            # Skipped, not guessed: it stays unsynced, so a later sync with the right handle picks it up.
            res.skipped.append(f"{_label(pg.pgn)}: {exc}")
            continue
        known.add(gid, pg.external_id, getattr(pg, "external_uuid", None), pg.played_at, pg.final_fen, pg.move_count)
        res.new += 1
        if not pg.external_id and not getattr(pg, "external_uuid", None):
            res.stored_without_id += 1
        res.stored_ids.append(gid)
    return res

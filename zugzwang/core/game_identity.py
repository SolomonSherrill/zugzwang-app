"""SYNC-FIX (APPROVED 2026-12-10; BETA.md "SYNC-FIX"): how a stored game is recognised when a platform sends it again.

Chess.com changed its PGN `Link` from `…/game/live/<number>` to `…/game/live/<UUID>` (measured 2026-12-10 across his archives, 2021 to
2026, review/scratch/syncfix/b1_read.out). The JSON beside the PGN still names the game both ways: `url` ends in the numeric id and `uuid` is
the UUID the new `Link` carries. A PGN-only reader saw no id at all, so sync and the unique index on (source, external_id) both missed every
game and his whole history was stored a second time.

A game is now known by any of three things, in this order:
  1. its platform id (`games.external_id`: Chess.com's number, Lichess's eight characters), as before;
  2. Chess.com's UUID (`games.external_uuid`, schema v37), so a UUID and a number for the same game both match it;
  3. **its content** (belt and braces): the same start time to the second, the same final position, the same number of plies and the same moves.
     A game whose ids miss but whose content matches a stored one is never inserted, so the next change of format cannot repeat this.

The guard (`copy_guard`): a sync whose "new" games (not known by any id) mostly match stored games by content stops, adds nothing and says
so, rather than trusting a format it no longer reads.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import chess.pgn

import zugzwang.config as C

#: a UUID as Chess.com writes it (lower-case hex, 8-4-4-4-12)
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
#: Chess.com's numeric game id in a URL: six or more digits as a whole path segment
CHESSCOM_NUMBER_RE = re.compile(r"/(\d{6,})(?=[/?#]|$)")


def chesscom_number(url: str | None) -> str | None:
    """The numeric game id in a Chess.com URL (`…/game/live/<number>`, `…/game/daily/<number>`), or None."""
    if not url or "chess.com/" not in url:
        return None
    found = CHESSCOM_NUMBER_RE.findall(url.split("#")[0])
    return found[-1] if found else None


def chesscom_uuid(text: str | None) -> str | None:
    """The game UUID in a Chess.com URL or a bare UUID (lower case), or None."""
    if not text:
        return None
    if "/" in text and "chess.com/" not in text:
        return None
    m = UUID_RE.search(text)
    return m.group(0).lower() if m else None


def chesscom_ids_from_json(game: dict) -> tuple[str | None, str | None]:
    """(numeric id, UUID) from one game of a Chess.com monthly archive: `url` ends in the number, `uuid` is the UUID. UPDATE-1 C3: read
    through the rules file's recipes (core/rules.py), so tools/id_watch.py checks what the app reads."""
    from zugzwang.core.rules import chesscom_ids_from_json as by_rules
    return by_rules(game)


def content_key(played_at: str | None, final_fen: str | None, move_count: int | None) -> tuple:
    """The key a game's content is looked up by: start time (to the second), final position, plies. The moves are
    compared after, on the few stored games that share the key (`same_moves`)."""
    return (played_at or "", final_fen or "", int(move_count or 0))


def mainline_uci(pgn: str | None) -> str:
    """The game's moves as one string of UCI moves ("" for no game)."""
    game = chess.pgn.read_game(io.StringIO(pgn or ""))
    return " ".join(m.uci() for m in game.mainline_moves()) if game is not None else ""


@dataclass
class KnownGames:
    """The stored games a fetched or imported game must not duplicate: by platform id, by UUID, by content.

    Built from `Database.known_game_rows` (id, external_id, external_uuid, played_at, final_fen, move_count). The PGN of a stored game
    is read only when its content key matches (`pgn_of`), so a sync costs one pass over the keys."""
    by_ext: dict[str, int] = field(default_factory=dict)
    by_uuid: dict[str, int] = field(default_factory=dict)
    by_content: dict[tuple, list[int]] = field(default_factory=dict)
    ids_of: dict[int, tuple[str | None, str | None]] = field(default_factory=dict)

    @classmethod
    def from_rows(cls, rows) -> "KnownGames":
        k = cls()
        for r in rows:
            k.add(int(r[0]), r[1], r[2], r[3], r[4], r[5])
        return k

    def add(self, game_id: int, external_id, external_uuid, played_at, final_fen, move_count) -> None:
        if external_id:
            self.by_ext.setdefault(str(external_id), game_id)
        if external_uuid:
            self.by_uuid.setdefault(str(external_uuid).lower(), game_id)
        self.by_content.setdefault(content_key(played_at, final_fen, move_count), []).append(game_id)
        self.ids_of[game_id] = (external_id, external_uuid)

    def learn(self, game_id: int, external_id=None, external_uuid=None) -> None:
        """Record ids a stored game was just given (`Database.fill_game_ids`)."""
        ext, uid = self.ids_of.get(game_id, (None, None))
        if external_id and not ext:
            self.by_ext.setdefault(str(external_id), game_id)
            ext = external_id
        if external_uuid and not uid:
            self.by_uuid.setdefault(str(external_uuid).lower(), game_id)
            uid = external_uuid
        self.ids_of[game_id] = (ext, uid)

    def match_ids(self, external_id, external_uuid) -> int | None:
        """The stored game with this platform id or this UUID, or None."""
        if external_id and str(external_id) in self.by_ext:
            return self.by_ext[str(external_id)]
        if external_uuid and str(external_uuid).lower() in self.by_uuid:
            return self.by_uuid[str(external_uuid).lower()]
        return None

    def match_content(self, played_at, final_fen, move_count, pgn, pgn_of) -> int | None:
        """The one stored game with the same start time, final position, plies **and moves**, or None (none, or more than one:
        two stored games of the same content are not this function's to choose between). *pgn_of(game_id)* reads a stored PGN."""
        cands = self.by_content.get(content_key(played_at, final_fen, move_count), [])
        if not cands:
            return None
        moves = mainline_uci(pgn)
        same = [g for g in cands if mainline_uci(pgn_of(g)) == moves]
        return same[0] if len(same) == 1 else None


_PLATFORM_TAG = re.compile(r'^\[(?:Site|Link) "[^"]*(?:chess\.com|lichess\.org)/', re.M)


def names_a_platform(pgn: str | None) -> bool:
    """Whether a PGN's Site or Link names a game on Chess.com or Lichess. A file import compares content only for such games: a PGN
    with no platform and no date gets "now" as its start (import_pgn._parse_played_at), so its content key means nothing, and
    re-importing it is allowed (tests/test_sidecar_rpc.py, R5)."""
    return bool(_PLATFORM_TAG.search(pgn or ""))


def copy_guard(content_matches: int, new_by_id: int) -> bool:
    """True when a sync must stop (SYNC-FIX S5): of the games no id recognised, at least `SYNC_COPY_GUARD_MIN` and more than
    `SYNC_COPY_GUARD_SHARE` of them are stored games by content. That is a platform sending games we have under ids we cannot read."""
    if content_matches < C.SYNC_COPY_GUARD_MIN or new_by_id <= 0:
        return False
    return content_matches > C.SYNC_COPY_GUARD_SHARE * new_by_id


def copy_guard_message(site: str, content_matches: int) -> str:
    """The guard's words (SYNC-FIX S5; quoted in the report)."""
    return (f"Sync stopped: {site} sent {content_matches} games that are already in your library, under links Zugzwang does not "
            f"recognise. Nothing was added, so nothing is stored twice. Your games are as they were; an update of Zugzwang will fix this.")

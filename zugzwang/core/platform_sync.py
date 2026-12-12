"""
Qt-free platform-sync fetch layer.

Downloads a player's recent rated games from external chess platforms and
returns them as ``ParsedGame`` objects (sharing the import parser so colour
detection, opening tagging and dedup ids all work the same as manual import).

Only the network fetch + parse lives here. Deciding which games are new,
running/queuing analysis and emitting progress is the caller's job (the sidecar
SyncRunner / PyQt worker), keeping this module free of threading and DB code.
"""

from __future__ import annotations

import functools
import re
import ssl
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
import urllib.error
import urllib.parse
import urllib.request
from typing import TYPE_CHECKING

import zugzwang.config as C
from zugzwang.core.import_pgn import ParsedGame, parse_pgn_games

if TYPE_CHECKING:
    from zugzwang.core.openings import OpeningsBook

logger = logging.getLogger(__name__)

_LICHESS_GAMES_URL = "https://lichess.org/api/games/user/{username}"
_CHESSCOM_ARCHIVES_URL = "https://api.chess.com/pub/player/{username}/games/archives"
_CHESSCOM_PLAYER_URL = "https://api.chess.com/pub/player/{username}"
_LICHESS_USER_URL = "https://lichess.org/api/user/{username}"

# Standard chess starting position. Chess.com sets ``initial_setup`` to this for
# normal games; odds / custom-position games (which carry rules == "chess" but
# can't be replayed by our standard-chess board/opening/classification code)
# differ, so we exclude any game whose setup isn't the standard start.
_CHESSCOM_STANDARD_SETUP = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


class SyncError(Exception):
    """Raised when a platform fetch fails irrecoverably."""


# ── Incremental sync (WEB-1 C, WEB.md Y7): from the newest stored game, on the site and in the app ─────────────────

def _since_time(since: str) -> datetime:
    """The stored game time *since* (an ISO played_at), less C.SYNC_SINCE_MARGIN_S: a game the platform files a little
    earlier than we stored it is fetched again (and known by its id) rather than missed."""
    t = datetime.fromisoformat(since)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t - timedelta(seconds=C.SYNC_SINCE_MARGIN_S)


def lichess_since_ms(since: str | None) -> int | None:
    """Lichess's `since` (milliseconds since 1970: the games created at or after it) for the newest stored game *since*."""
    return None if not since else int(_since_time(since).timestamp() * 1000)


def chesscom_from_month(since: str | None) -> str | None:
    """"YYYY/MM", the first of Chess.com's monthly archives an incremental sync reads, for the newest stored game *since*."""
    return None if not since else _since_time(since).strftime("%Y/%m")


_ARCHIVE_MONTH = re.compile(r"/(\d{4})/(\d{2})/?$")


def chesscom_archives_from(archives: list[str], from_month: str | None) -> list[str]:
    """The archive addresses of *from_month* ("YYYY/MM") and after, oldest first as Chess.com lists them; all of them for None.
    An address whose month cannot be read is kept (never a game missed for a changed address)."""
    if not from_month:
        return list(archives)
    out = []
    for url in archives:
        m = _ARCHIVE_MONTH.search(url or "")
        if m is None or f"{m.group(1)}/{m.group(2)}" >= from_month:
            out.append(url)
    return out


def lichess_games_url(username: str, *, max_games: int | None = C.SYNC_MAX_GAMES, since_ms: int | None = None) -> str:
    """The address of *username*'s standard games on Lichess (the app's query), from *since_ms* when given.

    ``perfType`` restricts to standard time-control play; this excludes variants, mirroring the chess.com
    ``rules == "chess"`` filter."""
    params = {
        "perfType": "ultraBullet,bullet,blitz,rapid,classical,correspondence",
        "evals": "true",
        "opening": "true",
        "clocks": "false",
        "moves": "true",
    }
    if max_games is not None:
        params["max"] = max_games  # omitted ⇒ Lichess streams the full history
    if since_ms is not None:
        params["since"] = since_ms
    # UPDATE-1 C3: the address from the rules file (core/rules.py: lichess.org only), the query from here
    from zugzwang.core.rules import endpoint
    return f"{endpoint('lichess', 'games', username)}?{urllib.parse.urlencode(params)}"


def chesscom_archive_records(games: list) -> list[tuple[str, str | None, str | None]]:
    """One monthly archive's standard games (its JSON's `games`), newest first, each (pgn tagged rated or casual, numeric
    id, UUID): `rules == "chess"` and the standard start only (fetch_chesscom_records' filters)."""
    from zugzwang.core.rules import chesscom_ids_from_json
    out: list[tuple[str, str | None, str | None]] = []
    for g in reversed(games or []):  # newest-first within the month
        if g.get("rules") != "chess":  # exclude 960/bughouse/etc.
            continue
        setup = g.get("initial_setup")
        if setup and setup != _CHESSCOM_STANDARD_SETUP:
            continue  # odds / custom-position game — not standard chess
        pgn = g.get("pgn")
        if pgn:
            number, uuid = chesscom_ids_from_json(g)
            out.append((_tag_rated(pgn, g.get("rated")), number, uuid))
    return out


def chesscom_parsed(pgn: str, number: str | None, uuid: str | None, *, usernames: list[str],
                    openings: "OpeningsBook | None" = None) -> list[ParsedGame]:
    """One Chess.com record parsed alone, the JSON's ids over the PGN's (SYNC-FIX)."""
    out = []
    for pg in parse_pgn_games(pgn, usernames=usernames, openings=openings, keep_comments=True):
        pg.external_id = number or pg.external_id
        pg.external_uuid = uuid or pg.external_uuid
        out.append(pg)
    return out


@functools.lru_cache(maxsize=1)
def _tls_context() -> ssl.SSLContext | None:
    """Certificates from `certifi` when it is installed (BETA, M12).

    A Python's OpenSSL looks for CA certificates where it was built to: Homebrew's points
    at `/opt/homebrew/etc/openssl@…/cert.pem`. A frozen copy on a Mac without Homebrew has
    no CA bundle at all, and every fetch would fail certificate verification. The packaged
    app ships `certifi`; None leaves urllib's default, which a checkout always had."""
    try:
        import certifi
    except ImportError:
        return None
    return ssl.create_default_context(cafile=certifi.where())


def _http_get(
    url: str,
    headers: dict[str, str],
    *,
    timeout: int = 60,
    max_retries: int = 3,
) -> str:
    """GET *url* and return the decoded body. Retries on HTTP 429 with the
    server's Retry-After (or exponential backoff). Raises SyncError on
    persistent failure."""
    backoff = 2.0
    for attempt in range(max_retries):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            ctx = _tls_context()
            extra = {"context": ctx} if ctx is not None else {}
            with urllib.request.urlopen(req, timeout=timeout, **extra) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < max_retries - 1:
                retry_after = exc.headers.get("Retry-After")
                wait = float(retry_after) if retry_after else backoff
                logger.warning("Rate limited (429); waiting %.1fs", wait)
                time.sleep(wait)
                backoff *= 2
                continue
            if exc.code == 404:
                raise SyncError(
                    f"User not found (HTTP 404) for {url} — check the username is "
                    "correct and on the right platform."
                ) from exc
            raise SyncError(f"HTTP {exc.code} fetching {url}: {exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise SyncError(f"Network error fetching {url}: {exc.reason}") from exc
    raise SyncError(f"Gave up fetching {url} after {max_retries} attempts")


# ── Username check (UI-BUILD-3 G, ruling 5) ──────────────────────────────────────

#: The platforms a username can be checked on, by the key the frontend uses.
USERNAME_PLATFORMS = ("chesscom", "lichess")


def _username_url(platform: str, username: str) -> str:
    if platform == "chesscom":
        # Chess.com's public API takes the username in lower case.
        return _CHESSCOM_PLAYER_URL.format(username=urllib.parse.quote(username.lower(), safe=""))
    if platform == "lichess":
        return _LICHESS_USER_URL.format(username=urllib.parse.quote(username, safe=""))
    raise ValueError(f"unknown platform: {platform}")


def check_username(platform: str, username: str, *,
                   timeout: float = C.USERNAME_CHECK_TIMEOUT_S) -> dict:
    """Whether *username* is a player on *platform* ("chesscom" or "lichess"), by one GET of the
    site's public player endpoint: {"status": "found" | "not_found" | "unreachable",
    "message": None | why it could not be told}.

    A 2xx is found; 404 (and 410, gone) is not found; anything else (429 rate limit, 5xx, a
    timeout, no network, a bad certificate) is unreachable: the site did not say. One try, no
    retry and no Retry-After wait, so Settings is never kept waiting by a busy site."""
    url = _username_url(platform, username.strip())
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": C.SYNC_USER_AGENT}, method="GET")
    try:
        ctx = _tls_context()
        extra = {"context": ctx} if ctx is not None else {}
        with urllib.request.urlopen(req, timeout=timeout, **extra) as resp:
            status = getattr(resp, "status", 200)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            return {"status": "not_found", "message": None}
        if exc.code == 429:
            return {"status": "unreachable", "message": "Too many requests (HTTP 429)"}
        return {"status": "unreachable", "message": f"HTTP {exc.code}"}
    except urllib.error.URLError as exc:
        return {"status": "unreachable", "message": str(exc.reason)}
    except (TimeoutError, OSError, ValueError) as exc:
        # A timeout while connecting or reading, a reset connection, a malformed answer.
        return {"status": "unreachable", "message": str(exc) or type(exc).__name__}
    if 200 <= status < 300:
        return {"status": "found", "message": None}
    return {"status": "unreachable", "message": f"HTTP {status}"}


def username_answer(status: int | None, message: str | None = None) -> dict:
    """WEB-1 C: check_username's answer for an HTTP status the page's fetch got (0 or None: no answer, *message* says why):
    2xx found; 404 and 410 not found; anything else unreachable, as check_username reads it."""
    if not status:
        return {"status": "unreachable", "message": message or "No answer"}
    if 200 <= status < 300:
        return {"status": "found", "message": None}
    if status in (404, 410):
        return {"status": "not_found", "message": None}
    if status == 429:
        return {"status": "unreachable", "message": "Too many requests (HTTP 429)"}
    return {"status": "unreachable", "message": f"HTTP {status}"}


def check_usernames(names: dict[str, str], *,
                    timeout: float = C.USERNAME_CHECK_TIMEOUT_S) -> dict[str, dict | None]:
    """check_username for each platform at once, in parallel: {platform: result or None}, None
    for an empty name (no request). Returns within *timeout* plus a second whatever the network
    does: a check still running then is reported unreachable and left to finish on its own."""
    out: dict[str, dict | None] = {}
    threads: list[tuple[str, threading.Thread]] = []
    for platform in USERNAME_PLATFORMS:
        name = names.get(platform)
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            out[platform] = None
            continue
        from zugzwang.core import rules
        off = rules.sync_refusal(platform)
        if off:                               # UPDATE-1 U7: a site whose Sync is off is not fetched
            out[platform] = {"status": "unreachable", "message": off}
            continue

        def run(platform: str = platform, name: str = name) -> None:
            try:
                out[platform] = check_username(platform, name, timeout=timeout)
            except Exception as exc:          # never let one site's surprise lose the other's
                logger.exception("username check failed: %s", platform)
                out[platform] = {"status": "unreachable", "message": str(exc)}

        t = threading.Thread(target=run, name=f"username-{platform}", daemon=True)
        t.start()
        threads.append((platform, t))
    deadline = time.monotonic() + timeout + 1.0
    for platform, t in threads:
        t.join(max(0.0, deadline - time.monotonic()))
    return {p: (out.get(p) if p in out else
                {"status": "unreachable", "message": f"No answer in {timeout:g} s"})
            for p in USERNAME_PLATFORMS}


def fetch_lichess_pgn(username: str, *, max_games: int | None = C.SYNC_MAX_GAMES, since_ms: int | None = None) -> str:
    """Return the raw multi-game PGN for *username*'s last *max_games* standard
    games (rated and casual), with embedded ``[%eval]`` annotations and opening
    tags requested. ``max_games=None`` fetches the player's entire history.

    ``perfType`` restricts to standard time-control play; this excludes variants
    (Crazyhouse, Chess960, Atomic, …) which our board/opening/classification
    code can't handle, mirroring the chess.com ``rules == "chess"`` filter."""
    username = username.strip()
    if not username:
        raise SyncError("No Lichess username configured.")
    url = lichess_games_url(username, max_games=max_games, since_ms=since_ms)
    return _http_get(
        url,
        {
            "Accept": "application/x-chess-pgn",
            "User-Agent": C.SYNC_USER_AGENT,
        },
    )


def fetch_lichess_games(
    username: str,
    *,
    usernames: list[str] | None = None,
    openings: "OpeningsBook | None" = None,
    max_games: int | None = C.SYNC_MAX_GAMES,
    since: str | None = None,
) -> list[ParsedGame]:
    """Fetch and parse *username*'s recent rated Lichess games. The PGN keeps
    move comments so embedded evals survive for later classification. *since* (WEB-1 C): the newest stored game's
    time; only the games from it on are fetched (all of them: an incremental sync is never capped)."""
    if since:
        max_games = None
    pgn = fetch_lichess_pgn(username, max_games=max_games, since_ms=lichess_since_ms(since))
    return list(
        parse_pgn_games(
            pgn,
            usernames=usernames or [username],
            openings=openings,
            keep_comments=True,
        )
    )


# ── Chess.com ─────────────────────────────────────────────────────────────────

def _http_get_json(url: str) -> dict:
    body = _http_get(
        url,
        {"Accept": "application/json", "User-Agent": C.SYNC_USER_AGENT},
    )
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise SyncError(f"Bad JSON from {url}: {exc}") from exc


def _tag_rated(pgn: str, rated: object) -> str:
    """Prepend a ``[Rated "true"|"false"]`` header to a Chess.com game PGN.

    Chess.com PGNs carry no rated/casual indicator (unlike Lichess, whose Event
    header reads "Rated …"/"Casual …"); the flag lives only in the JSON. We fold
    it into the stored PGN so display code can derive rated vs. casual without a
    schema or ``source`` change. python-chess re-exports headers in canonical
    order, so prepending is safe even though Event conventionally comes first."""
    return f'[Rated "{str(bool(rated)).lower()}"]\n{pgn}'


def fetch_chesscom_pgn(
    username: str, *, max_games: int | None = C.SYNC_MAX_GAMES
) -> str:
    """The concatenated PGN of `fetch_chesscom_records` (kept for its callers; sync reads the records, which carry the JSON's ids)."""
    return "\n\n".join(pgn for pgn, _, _ in fetch_chesscom_records(username, max_games=max_games))


def fetch_chesscom_records(
    username: str, *, max_games: int | None = C.SYNC_MAX_GAMES, from_month: str | None = None
) -> list[tuple[str, str | None, str | None]]:
    """*username*'s last *max_games* standard games, each with its ids.
    ``max_games=None`` collects the player's entire archive history.

    Chess.com publishes games in monthly archives (oldest→newest). We walk the
    archives newest-first, collecting standard-chess games (rated or casual)
    until we have enough, then return them in chronological order.

    Two filters keep this to games our board/opening/classification code can
    replay: (1) ``rules == "chess"`` drops every named variant (chess960,
    bughouse, crazyhouse, threecheck, king-of-the-hill, …); (2) the starting
    position must be the standard one, dropping odds / custom-position games that
    carry ``rules == "chess"`` but begin from a non-standard ``initial_setup``.
    Both rated and unrated games are kept by design. Chess.com PGNs carry no
    ``[%eval]``, so these games are later analysed with local Stockfish.

    Returns (pgn, numeric id, UUID) per game, oldest first. SYNC-FIX: the ids come from the archive's JSON (`url` ends in the number,
    `uuid` is the UUID), because the PGN's `Link` carries only the UUID since 2026-12 (review/scratch/syncfix/b1_read.out)."""
    # UPDATE-1 C3: the ids and the archives' address through the rules file (core/rules.py)
    from zugzwang.core.rules import endpoint

    username = username.strip().lower()
    if not username:
        raise SyncError("No Chess.com username configured.")
    archives_url = endpoint("chesscom", "archives", username)
    # WEB-1 C: an incremental sync reads the archives of the newest stored game's month and after
    archives = chesscom_archives_from(_http_get_json(archives_url).get("archives", []), from_month)

    collected: list[tuple[str, str | None, str | None]] = []
    for archive_url in reversed(archives):
        if max_games is not None and len(collected) >= max_games:
            break
        for rec in chesscom_archive_records(_http_get_json(archive_url).get("games", [])):
            if max_games is not None and len(collected) >= max_games:
                break
            collected.append(rec)

    collected.reverse()  # back to chronological order
    return collected


def fetch_chesscom_games(
    username: str,
    *,
    usernames: list[str] | None = None,
    openings: "OpeningsBook | None" = None,
    max_games: int | None = C.SYNC_MAX_GAMES,
    since: str | None = None,
) -> list[ParsedGame]:
    """Fetch and parse *username*'s recent standard Chess.com games (rated and
    casual; variants and custom-position games excluded by fetch_chesscom_records).

    Each game is parsed alone so it keeps the ids the JSON gave it (SYNC-FIX): the JSON's numeric id and UUID win over what the PGN's
    headers say, and the headers are the fallback when the JSON has none. *since* (WEB-1 C): the newest stored game's time;
    only the archives of its month and after are read, whole."""
    if since:
        max_games = None
    out: list[ParsedGame] = []
    for pgn, number, uuid in fetch_chesscom_records(username, max_games=max_games, from_month=chesscom_from_month(since)):
        out.extend(chesscom_parsed(pgn, number, uuid, usernames=usernames or [username], openings=openings))
    return out

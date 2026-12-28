"""The Games screen's list (UI-BUILD-3 E; DESIGN.md fourth rulings, 7; mockup
`design/mockups/MinimalGames.html`): one page of the user's games under the screen's filters,
with each month's record over **every** game the filters keep (not only the page), and each
listed game's two accuracies from its **standard** run (RUNS-DEPTH: `database.standard_run_sql`,
the depth-14 run first, as `list_games_with_runs` reads it). The stacked list (UI-BUILD-4 B, fifth
rulings 5) shows each player's accuracy on that player's line and no "Your errors" column, so the
page carries no error counts.

Read-only. The filters are the old Games screen's, moved to the backend so the page, the count and
the month records agree:

- **result** `win` / `draw` / `loss` from the user's side (`insights._outcome`, as Home and
  Insights read it); a game whose side is unknown or that is unfinished matches none of them.
- **color**, **source**, **rated** (`[Rated]` or Lichess's Event, `rated_from_pgn`, as the old
  list read it), **analysis** (a complete standard run or not).
- **speeds**: any of bullet, blitz, rapid, classical, daily (chess.com's "1/N" TimeControl,
  `home_summary.bucket`); none selected keeps every game.
- **since** / **until**: ISO instants, since inclusive, until exclusive (the screen turns "Last
  week", a custom range and the like into these).
- **opening**: a substring of the opening's name or ECO.
- **search**: a game id names one game exactly ("#483" the app's id; a bare token either the app's
  or the platform's id; a pasted Chess.com or Lichess game link its platform id, FIX-B8 D), else a
  substring of the opponent, the opening, the ECO or the date.

Months are local calendar months (the sidecar runs on the user's machine).
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, tzinfo

from .database import rated_from_pgn, standard_run_sql
from .home_summary import bucket, headers, parse_time
from .bulk import fetch_rows
from .insights import _outcome
from .real_guard import ok as _real_ok


def _acc(v):
    """ACC-FIX C2: a stored accuracy outside 0-100 (or not a number) is never handed on (core/real_guard.py)."""
    return v if v is None or _real_ok("accuracy", v) else None

SPEEDS = ("bullet", "blitz", "rapid", "classical", "daily")
SORTS = ("recent", "oldest", "accuracy_low", "accuracy_high", "opening")
PAGE = 50
PAGE_MAX = 500


@dataclass
class GamesQuery:
    search: str = ""
    result: str = "all"          # all | win | draw | loss
    color: str = "all"           # all | white | black
    speeds: Sequence[str] = field(default_factory=tuple)
    source: str = "all"          # all | local | chesscom | lichess | imported | friends | coach
    rated: str = "all"           # all | rated | casual
    analysis: str = "all"        # all | analyzed | unanalyzed
    opening: str = ""
    since: str | None = None
    until: str | None = None
    sort: str = "recent"
    offset: int = 0
    limit: int = PAGE

    @classmethod
    def from_params(cls, p: dict) -> "GamesQuery":
        q = cls()
        for k in ("search", "result", "color", "source", "rated", "analysis", "opening", "sort"):
            v = p.get(k)
            if isinstance(v, str):
                setattr(q, k, v)
        q.speeds = tuple(s for s in (p.get("speeds") or []) if s in SPEEDS)
        q.since = p.get("since") or None
        q.until = p.get("until") or None
        q.offset = max(0, int(p.get("offset") or 0))
        q.limit = min(PAGE_MAX, max(1, int(p.get("limit") or PAGE)))
        if q.sort not in SORTS:
            q.sort = "recent"
        return q


@dataclass
class Row:
    """One game as the list reads it: the stored columns, the header fields it shows, and its
    standard run (None when it has none)."""
    id: int
    played_at: str
    player_color: str | None
    skill_level: int
    ladder_version: int | None
    result: str
    termination: str
    move_count: int
    opening_eco: str | None
    opening_name: str | None
    source: str
    external_id: str | None
    speed: str | None
    head: str                     # the PGN's header block
    run_id: int | None
    white_accuracy: float | None
    black_accuracy: float | None
    # FRIENDS-2: a friend game's ratings at its start (R1-R3), NULL when unknown
    start_white_rating: int | None = None
    start_white_est: int | None = None
    start_black_rating: int | None = None
    start_black_est: int | None = None
    # UX-2 C: 1 his game, 0 someone else's ("This is my game"): read with no side of his (`side`)
    mine: int = 1
    # derived once
    h: dict = field(default_factory=dict)
    t: datetime | None = None

    def __post_init__(self) -> None:
        self.h = headers(self.head)
        self.t = parse_time(self.played_at)

    @property
    def side(self) -> str | None:
        """His side, or None: unknown, or a game he turned off (UX-2 C), which the list reads as it reads a game whose
        side is unknown (both names, no result of his, no accuracy of his)."""
        return self.player_color if self.mine and self.player_color in ("white", "black") else None

    @property
    def outcome(self) -> str | None:
        if self.side is None:
            return None
        return _outcome(self.side, self.result)

    @property
    def time_control(self) -> str | None:
        tc = (self.h.get("TimeControl") or "").strip()
        return tc if tc and tc not in ("-", "?") else None

    @property
    def speed_bucket(self) -> str | None:
        return bucket(self.speed, self.h.get("TimeControl"))

    @property
    def rated(self) -> bool | None:
        return rated_from_pgn(self.head)

    def name(self, side: str) -> str | None:
        v = (self.h.get("White" if side == "white" else "Black") or "").strip()
        return v or None

    def elo(self, side: str) -> int | None:
        v = (self.h.get("WhiteElo" if side == "white" else "BlackElo") or "").strip()
        return int(v) if v.isdigit() and int(v) > 0 else None

    @property
    def opponent(self) -> str:
        if self.source == "local":          # Play: Stockfish, or Humanlike (COACH-3 E), as the PGN names it
            n = self.name("white" if self.player_color == "black" else "black")
            return n if n in ("Stockfish", "Humanlike") else "Stockfish"
        if self.source == "coach":          # Spar (COACH-3 D)
            return "Coach"
        side = "white" if self.side == "black" else "black"
        return self.name(side) or "Unknown"

    def user_accuracy(self) -> float | None:
        if self.run_id is None or self.side is None:
            return None
        return _acc(self.white_accuracy if self.side == "white" else self.black_accuracy)


def load_rows(conn) -> list[Row]:
    """Every game with its header block and standard run, newest first. The header block only
    (`substr` up to the first blank line), so a 3,620-game library does not move every move."""
    sql = """
        SELECT g.id, g.played_at, g.player_color, g.skill_level, g.ladder_version, g.result,
               g.termination, g.move_count, g.opening_eco, g.opening_name, g.source,
               g.external_id, g.speed,
               CASE WHEN instr(g.pgn, char(10) || char(10)) > 0
                    THEN substr(g.pgn, 1, instr(g.pgn, char(10) || char(10)))
                    ELSE g.pgn END AS head,
               r.id AS run_id, r.white_accuracy, r.black_accuracy,
               g.start_white_rating, g.start_white_est, g.start_black_rating, g.start_black_est, {mine} AS mine
        FROM games g
        LEFT JOIN analysis_runs r ON r.id = (
            SELECT s.id FROM analysis_runs s
            WHERE s.game_id = g.id AND s.completed_at IS NOT NULL
            ORDER BY {standard} DESC, s.id DESC LIMIT 1
        )
    """.replace("{standard}", standard_run_sql("s"))
    # UX-2 C: `games.mine` (v36); 1 on a database no v36 connection has opened
    sql = sql.replace("{mine}", "g.mine" if any(r[1] == "mine" for r in conn.execute("PRAGMA table_info(games)")) else "1")
    # POLISH-1 D: in one SQLite step (core/bulk.py), so a start's background threads do not hold every row up
    return [Row(*r) for r in fetch_rows(conn, sql, order_by='"played_at" DESC, "id" DESC')]


#: A Chess.com game link: /game/live/<id>, /game/daily/<id>, /live/game/<id>, /daily/game/<id>, /game/<id>, and the
#: same under /analysis/ (FIX-B8 D, owner note 3).
_CHESSCOM_URL = re.compile(r"chess\.com/(?:analysis/)?(?:game/(?:live/|daily/)?|live/(?:game/)?|daily/(?:game/)?)(\d+)")
#: A Lichess game link: lichess.org/<8-character id>, or the 12-character link a player's own view uses (the game's
#: id and 4 more), with /white, /black or a #ply after it.
_LICHESS_URL = re.compile(r"lichess\.org/([a-z0-9]{8})(?:[a-z0-9]{4})?(?=$|[/?#])", re.IGNORECASE)


def id_from_link(query: str) -> str | None:
    """The platform game id in a pasted Chess.com or Lichess game link, else None."""
    q = query.strip()
    m = _CHESSCOM_URL.search(q) or _LICHESS_URL.search(q)
    return m.group(1).lower() if m else None


def matches_id(query: str, game_id: int, external_id: str | None) -> bool:
    """Whether *query* names the game by id: "#483" is the app's id only; a bare token is the
    app's id or the platform's (chess.com numeric, Lichess 8 characters), exactly, never as a
    substring ("483" must not pull in every opponent whose name holds 483); a pasted game link
    names the platform's id it holds (FIX-B8 D)."""
    q = query.strip().lower()
    if not q:
        return False
    if q.startswith("#"):
        return q[1:] == str(game_id)
    link = id_from_link(q)
    if link is not None:
        return external_id is not None and link == external_id.lower()
    return q == str(game_id) or (external_id is not None and q == external_id.lower())


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _search_text(row: Row, tz: tzinfo | None) -> str:
    parts = [row.opponent, row.opening_name or "", row.opening_eco or "", row.played_at]
    if row.t is not None:
        lt = row.t.astimezone(tz)
        parts.append(f"{lt.day} {_MONTHS[lt.month - 1]} {lt.year}")
    return " ".join(parts).lower()


def matches(row: Row, q: GamesQuery, since: datetime | None, until: datetime | None,
            tz: tzinfo | None = None) -> bool:
    if q.result in ("win", "draw", "loss") and row.outcome != q.result:
        return False
    if q.color in ("white", "black") and row.side != q.color:
        return False
    if q.source != "all" and row.source != q.source:
        return False
    if q.speeds and row.speed_bucket not in q.speeds:
        return False
    if q.rated == "rated" and row.rated is not True:
        return False
    if q.rated == "casual" and row.rated is not False:
        return False
    if q.analysis == "analyzed" and row.run_id is None:
        return False
    if q.analysis == "unanalyzed" and row.run_id is not None:
        return False
    if since is not None and (row.t is None or row.t < since):
        return False
    if until is not None and (row.t is None or row.t >= until):
        return False
    o = q.opening.strip().lower()
    if o and o not in (row.opening_name or "").lower() and o not in (row.opening_eco or "").lower():
        return False
    s = q.search.strip().lower()
    if s and not matches_id(s, row.id, row.external_id):
        if s.startswith("#") or id_from_link(s) is not None or s not in _search_text(row, tz):
            return False
    return True


def month_key(row: Row, tz: tzinfo | None = None) -> str | None:
    if row.t is None:
        return None
    lt = row.t.astimezone(tz)
    return f"{lt.year:04d}-{lt.month:02d}"


def month_records(rows: Sequence[Row], tz: tzinfo | None = None) -> list[dict]:
    """Won, lost and drawn per local month over *rows* (every game the filters keep), newest
    month first; `games` counts every game of the month, unfinished and unattributed ones too."""
    by: dict[str, dict] = {}
    for r in rows:
        k = month_key(r, tz)
        if k is None:
            continue
        m = by.setdefault(k, {"month": k, "games": 0, "won": 0, "lost": 0, "drawn": 0})
        m["games"] += 1
        o = r.outcome
        if o == "win":
            m["won"] += 1
        elif o == "loss":
            m["lost"] += 1
        elif o == "draw":
            m["drawn"] += 1
    return [by[k] for k in sorted(by, reverse=True)]


def _sorted(rows: list[Row], sort: str) -> list[Row]:
    if sort == "oldest":
        return list(reversed(rows))
    if sort in ("accuracy_low", "accuracy_high"):
        have = [r for r in rows if r.user_accuracy() is not None]
        rest = [r for r in rows if r.user_accuracy() is None]   # unanalysed sink, newest first
        have.sort(key=lambda r: r.user_accuracy(), reverse=(sort == "accuracy_high"))
        return have + rest
    if sort == "opening":
        return sorted(rows, key=lambda r: ((r.opening_name or "~").lower(),))
    return rows                                                      # recent: as loaded


def start_ratings(w: int | None, w_est: int | None, b: int | None, b_est: int | None) -> dict | None:
    """A friend game's ratings at its start (FRIENDS-2), or None when neither is known."""
    if w is None and b is None:
        return None
    return {"white": {"rating": w, "estimated": bool(w_est)} if w is not None else None,
            "black": {"rating": b, "estimated": bool(b_est)} if b is not None else None}


def _diff(v: str | None) -> int | None:
    v = (v or "").strip()
    try:
        return int(v) if v else None
    except ValueError:
        return None


def rating_changes(rows: Sequence[Row]) -> dict[int, dict]:
    """WEB-1 E (the prompt's rule): each game's rating change as the platform gives it, nothing estimated.
    Lichess: both sides, from the WhiteRatingDiff and BlackRatingDiff tags. Chess.com: his own side only, this game's listed
    rating minus his previous rated Chess.com game's in the same time class (the listed rating is the one after the game:
    WEB-0 C11). None for an unrated game, a game whose side is unknown (Chess.com), a first game in its class, and every
    other source. *rows* in any order; the result maps a game id to {"white": int | None, "black": int | None}."""
    out: dict[int, dict] = {}
    last: dict[str, int] = {}                      # Chess.com time class -> his listed rating in his latest rated game
    for r in sorted(rows, key=lambda r: (r.played_at or "", r.id)):
        if r.rated is False:
            continue
        if r.source == "lichess":
            w, b = _diff(r.h.get("WhiteRatingDiff")), _diff(r.h.get("BlackRatingDiff"))
            if w is not None or b is not None:
                out[r.id] = {"white": w, "black": b}
        elif r.source == "chesscom" and r.rated and r.side is not None:
            cls = (r.speed or r.speed_bucket or "").lower()
            mine = r.elo(r.side)
            if not cls or mine is None:
                continue
            if cls in last:
                out[r.id] = {"white": None, "black": None, r.side: mine - last[cls]}
            last[cls] = mine
    return out


def game_item(r: Row, change: dict | None = None) -> dict:
    """One listed game, in `list_games`'s field names plus `timeControl` and `outcome`, and `ratingChange` (WEB-1 E;
    rating_changes)."""
    return {
        # UX-2 C: a game he turned off has no side of his here (the list reads it as an unknown side's) and says so (mine)
        "id": r.id, "playedAt": r.played_at, "playerColor": r.side, "mine": bool(r.mine),
        "skillLevel": r.skill_level, "ladderVersion": r.ladder_version,
        "result": r.result, "termination": r.termination, "moveCount": r.move_count,
        "openingEco": r.opening_eco, "openingName": r.opening_name, "source": r.source,
        "externalId": r.external_id, "speed": r.speed, "speedBucket": r.speed_bucket,
        "rated": r.rated, "timeControl": r.time_control,
        "white": r.name("white"), "black": r.name("black"),
        "whiteElo": r.elo("white"), "blackElo": r.elo("black"),
        # FRIENDS-2 (R1-R3): stored apart from the real ratings; "≈" when estimated
        "startRatings": start_ratings(r.start_white_rating, r.start_white_est,
                                      r.start_black_rating, r.start_black_est),
        # ACC-FIX C2: a stored accuracy outside 0-100 is never handed on (core/real_guard.py)
        "whiteAccuracy": _acc(r.white_accuracy) if r.run_id is not None else None,
        "blackAccuracy": _acc(r.black_accuracy) if r.run_id is not None else None,
        "analyzed": r.run_id is not None,
        "outcome": r.outcome,
        "ratingChange": change,
    }


def games_page(conn, q: GamesQuery, tz: tzinfo | None = None) -> dict:
    """One page under *q*: `games` (the page), `total` (games the filters keep), `all`
    (every stored game), `months` (each month's record over the kept games)."""
    rows = load_rows(conn)
    since = parse_time(q.since) if q.since else None
    until = parse_time(q.until) if q.until else None
    kept = [r for r in rows if matches(r, q, since, until, tz)]
    ordered = _sorted(kept, q.sort)
    page = ordered[q.offset:q.offset + q.limit]
    changes = rating_changes(rows)              # over every game: the previous rated game may be filtered out
    return {
        "games": [game_item(r, changes.get(r.id)) for r in page],
        "total": len(kept),
        "all": len(rows),
        "offset": q.offset,
        "months": month_records(kept, tz),
    }


# ── WEB-1 E: the website's Games figures that need no engine (the board WB2Games' row of four) ──────────────────────────

#: games played here (against Stockfish, Humanlike or the coach) are out of these figures, as Home's win rate leaves them out
_HERE = ("local", "coach")
_LOSS_ENDS = (("resignation", "Resigned"), ("checkmate", "Checkmated"), ("timeout", "On time"), ("abandonment", "Left the game"))


def games_overview(rows: Sequence[Row], minimum: int) -> dict:
    """Results by colour, how his losses end, and his most-played openings with his score in each: over his games whose side
    is known, games played here left out. Every figure carries the games it rests on (`games`) and `shown`: whether it
    rests on *minimum* games or more (the prompt: "every figure with its sample size and a minimum before it shows")."""
    colours = {"white": {"win": 0, "draw": 0, "loss": 0}, "black": {"win": 0, "draw": 0, "loss": 0}}
    lost: dict[str, int] = {}
    won_on_time = 0
    openings: dict[tuple[str, str], list[int]] = {}
    for r in rows:
        o = r.outcome
        if o is None or r.source in _HERE:
            continue
        colours[r.side][o] += 1
        if o == "loss":
            lost[r.termination or ""] = lost.get(r.termination or "", 0) + 1
        elif o == "win" and r.termination == "timeout":
            won_on_time += 1
        if r.opening_name:
            fam = r.opening_name.split(":")[0].strip()
            w = openings.setdefault((r.side, fam), [0, 0, 0])
            w[("win", "draw", "loss").index(o)] += 1

    def score(w: int, d: int, n: int) -> float | None:
        return round(100.0 * (w + d / 2) / n, 1) if n else None

    by_colour = {}
    for side, c in colours.items():
        n = c["win"] + c["draw"] + c["loss"]
        by_colour[side] = {**c, "games": n, "score": score(c["win"], c["draw"], n), "shown": n >= minimum}
    losses = sum(lost.values())
    ends = [{"key": k, "label": lab, "count": lost.get(k, 0)} for k, lab in _LOSS_ENDS]
    other = losses - sum(e["count"] for e in ends)
    if other:
        ends.append({"key": "other", "label": "Other ways", "count": other})
    top = sorted(openings.items(), key=lambda kv: (-sum(kv[1]), kv[0][1]))[:4]
    return {
        "minimum": minimum,
        "byColour": by_colour,
        "losses": {"games": losses, "ends": ends, "wonOnTime": won_on_time, "shown": losses >= minimum},
        "openings": [{"color": side, "name": fam, "games": sum(w), "score": score(w[0], w[1], sum(w)),
                      "shown": sum(w) >= minimum} for (side, fam), w in top],
    }

"""OPEN-6 C (DESIGN.md "OPEN-6"): the user's repertoire, what it does not cover yet, and the openings' scores.

Pure functions over plain data, so each rule is tested on fixtures; the sidecar reads the database and the explorer's files
and hands them in.

**An opening's defining moves** (`defining_moves`): the moves of the ECO table's row named for the opening itself (the
Ruy Lopez's "1. e4 e5 2. Nf3 Nc6 3. Bb5", the Queen's Pawn Game's "1. d4"), the shortest where several rows carry the name;
an opening without such a row takes the shortest row naming it as a variation of another ("Queen's Pawn Game: Torre Attack",
"Queen's Pawn Game: Colle System"); else the moves at least 90 % of its names share (the trainer's `names_color` rule);
with none shared, its shortest name's moves (the Rat Defense's "1. d4 d6 2. c4 e5", the English Rat).

**Whose opening it is** (`opening_side`): a "Defense" is Black's; else the side that plays the last move of the opening's
own ECO row: the Ruy Lopez (3.Bb5) is White's, the Sicilian (1...c5) and the Four Knights (3...Nf6) Black's; an "Accepted"
or "Declined" family without a row of its own is the other side's from its gambit; else the side whose move ends the moves
its names share. The defining moves then end on that side's move (the King's Indian Defense: 1.d4 Nf6 2.c4 g6, not its row's
3.Nc3; an "Accepted" or "Declined" family keeps its gambit's move). Explore's "Play as White" lists White's openings and scores them for White; "Play as Black" Black's.

**Your games** (`load_games`): the user's own games against people (Lichess, Chess.com and Friends games; games against the
app's engine and imported PGNs are left out) of the last 12 months (`WINDOW_DAYS`), with at least two moves (plies), each as
its colour, its result and its first `MAX_PLY` moves.

**Not covered yet** (`not_covered`): for one colour, each of the user's games is followed move by move to the first move of
the opponent's that nothing saved for that colour answers; a saved opening answers a move when its defining moves pass
through it (the moves so far are the start of its defining moves, or its defining moves are the start of the moves so
far: the Ruy Lopez answers 1...e5, 2...Nc6 and everything after 3.Bb5, not 2...Nf6 or 2...d6). The rows: those moves, each
with the games that reached it, met in at least `MIN_GAMES` (50) games, most games first; the first `MAX_ROWS` (6) shown,
the rest summed up in one line. As Black, each row carries the user's own usual replies there (`hint`: at most two, each in
at least 15 % of the row's games and at least 20 games).

**Scores** (`level_score`, `your_score`): "At your level" is the score (wins plus half the draws) of a side in the "Your
level" files' games that played the opening's last defining move from the position before it; "You" is the user's score in
their games (as above) in that colour that the app named by one of the opening's names (the game's `opening_name`, grouped
into families by the trainer's `family_key`: the Queen's Gambit Declined's Marshall Defense is the Queen's Gambit Declined),
shown from `MIN_YOURS` (30) games; "in N of your games" counts the same games.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, Sequence

import chess

WINDOW_DAYS = 365
MIN_PLIES = 2
MAX_PLY = 40
MIN_GAMES = 50
MAX_ROWS = 6
MIN_YOURS = 30
#: the user's replies shown in a Black row: at most two, each played in at least this share of the row's games
HINT_SHARE = 0.15
HINT_MIN = 20
HINT_MAX = 2
#: the sources whose games are against people
PEOPLE = ("lichess", "chesscom", "friends")

_MOVE_NUM = re.compile(r"^\d+\.(\.\.)?$")


def san_tokens(pgn_moves: str) -> list[str]:
    """The SAN moves of a movetext such as "1. e4 e5 2. Nf3" (move numbers and results dropped)."""
    out = []
    for t in pgn_moves.split():
        t = re.sub(r"^\d+\.(\.\.)?", "", t)
        if not t or _MOVE_NUM.match(t) or t in ("1-0", "0-1", "1/2-1/2", "*"):
            continue
        out.append(t)
    return out


def ucis_of(pgn_moves: str) -> tuple[str, ...] | None:
    """The movetext as UCI moves from the start, or None when a move is not legal."""
    b = chess.Board()
    out = []
    try:
        for s in san_tokens(pgn_moves):
            m = b.parse_san(s)
            out.append(m.uci())
            b.push(m)
    except ValueError:
        return None
    return tuple(out)


def defining_moves(family: str, eco_rows: Iterable[tuple[str, str, str]],
                   names: Sequence[tuple[str, str, str, str]] = ()) -> tuple[str, ...]:
    """The opening's defining moves as UCI (see the module's docstring). *eco_rows*: (eco, name, movetext) of every ECO
    row; *names*: the family's (eco, name, fen, movetext), for the fallback."""
    best: tuple[int, str, tuple[str, ...]] | None = None
    for eco, name, pgn in eco_rows:
        if name != family:
            continue
        u = ucis_of(pgn)
        if u and (best is None or (len(u), eco) < best[:2]):
            best = (len(u), eco, u)
    if best is not None:
        return best[2]
    # a variation of another opening named for it: "Queen's Pawn Game: Torre Attack"
    for eco, name, pgn in eco_rows:
        if ":" not in name or name.split(":", 1)[1].strip() != family:
            continue
        u = ucis_of(pgn)
        if u and (best is None or (len(u), eco) < best[:2]):
            best = (len(u), eco, u)
    if best is not None:
        return best[2]
    # else the moves 90 % of its names share (the trainer's rule); none shared: its shortest name's moves
    from zugzwang.core.openings import _shared_prefix
    moves = [u for u in (ucis_of(p) for _e, _n, _f, p in names) if u]
    if not moves:
        return ()
    shared = tuple(_shared_prefix([list(m) for m in moves], 0.9))
    return shared or min(moves, key=lambda m: (len(m), m))


def chooser(moves: Sequence[str]) -> str:
    """The side that plays the last of the moves ("white" for none)."""
    return "white" if not moves or len(moves) % 2 == 1 else "black"


_BLACK_NAMES = ("Defense", "Defence", "Countergambit")


def opening_side(family: str, eco_rows: Sequence[tuple[str, str, str]],
                 names: Sequence[tuple[str, str, str, str]] = ()) -> tuple[str, tuple[str, ...]]:
    """Whose opening it is and its defining moves, ending on that side's move (see the module's docstring):

    - a name ending "Defense" (or "Defence", "Countergambit") is Black's;
    - else, with an ECO row of its own name, the side whose move ends that row;
    - else an "… Accepted" or "… Declined" family is the other side's from the opening it accepts or declines;
    - else the side whose move ends its defining moves.

    The defining moves are `defining_moves`, cut back to the chooser's last move when they end on the other side's (the
    King's Indian Defense's row "1. d4 Nf6 2. c4 g6 3. Nc3" gives "1. d4 Nf6 2. c4 g6"), unless that leaves none or the family
    accepts or declines a gambit (the King's Gambit Declined keeps 2.f4)."""
    moves = defining_moves(family, eco_rows, names)
    own_row = any(n == family for _e, n, _p in eco_rows)
    if family.endswith(_BLACK_NAMES):
        side = "black"
    elif own_row:
        side = chooser(moves)
    elif family.endswith((" Accepted", " Declined")):
        base = family.rsplit(" ", 1)[0]
        other, _m = opening_side(base, eco_rows) if any(n == base for _e, n, _p in eco_rows) else (chooser(moves), ())
        side = "white" if other == "black" else "black"
    else:
        side = chooser(moves)
    if moves and chooser(moves) != side and len(moves) > 1 and not family.endswith((" Accepted", " Declined")):
        moves = moves[:-1]
    return side, moves


def san_text(moves: Sequence[str], start: int = 0, numbered_black: bool = True) -> str:
    """UCI moves as "1. e4 e5 2. Nf3" (from ply *start*; a first Black move as "1... e5")."""
    b = chess.Board()
    parts = []
    for i, u in enumerate(moves):
        m = chess.Move.from_uci(u)
        if i >= start:
            n = i // 2 + 1
            if i % 2 == 0:
                parts.append(f"{n}. {b.san(m)}")
            elif i == start and numbered_black:
                parts.append(f"{n}... {b.san(m)}")
            else:
                parts.append(b.san(m))
        b.push(m)
    return " ".join(parts)


def move_label(moves: Sequence[str]) -> str:
    """The last move as the drawings write it: "1…d5", "2…Nf6", "1.e4"."""
    b = chess.Board()
    for u in moves[:-1]:
        b.push_uci(u)
    m = chess.Move.from_uci(moves[-1])
    n = (len(moves) - 1) // 2 + 1
    return f"{n}.{b.san(m)}" if len(moves) % 2 == 1 else f"{n}…{b.san(m)}"


def after_label(moves: Sequence[str]) -> str | None:
    """The moves before the last, as "after 1.e4 e5 2.Nf3" (None for a first move)."""
    if len(moves) < 2:
        return None
    b = chess.Board()
    parts = []
    for i, u in enumerate(moves[:-1]):
        m = chess.Move.from_uci(u)
        s = b.san(m)
        parts.append(f"{i // 2 + 1}.{s}" if i % 2 == 0 else s)
        b.push(m)
    return "after " + " ".join(parts)


# ── your games ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Game:
    color: str                      # "white" | "black": the user's
    result: str                     # "1-0", "0-1", "1/2-1/2"
    moves: tuple[str, ...]          # the first MAX_PLY moves, UCI
    #: the opening family the app named the game by (its `opening_name`, by the trainer's `family_key`), or None
    family: str | None = None


def _movetext(pgn: str) -> str:
    body = re.sub(r"^\s*\[[^\]]*\]\s*$", "", pgn, flags=re.M)
    body = re.sub(r"\{[^}]*\}", " ", body)
    body = re.sub(r"\([^()]*\)", " ", body)
    body = re.sub(r"\$\d+", " ", body)
    return body


def game_moves(pgn: str, max_ply: int = MAX_PLY) -> tuple[str, ...]:
    """The main line's first *max_ply* moves as UCI (a game from a set-up position: none)."""
    if '[SetUp "1"]' in pgn or "[FEN " in pgn:
        return ()
    b = chess.Board()
    out: list[str] = []
    for s in san_tokens(_movetext(pgn)):
        if len(out) >= max_ply:
            break
        s = s.rstrip("!?")
        try:
            m = b.parse_san(s)
        except ValueError:
            break
        out.append(m.uci())
        b.push(m)
    return tuple(out)


def load_games(db_path: Path | str, today: date, *, window_days: int = WINDOW_DAYS) -> list[Game]:
    """The user's games of the window (see the module's docstring), read only."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(games)")}
        own = "AND COALESCE(not_owner, 0) = 0" if "not_owner" in cols else ""
        if "mine" in cols:                      # UX-2 C: a game he turned off ("This is my game") is not his
            own += " AND mine = 1"
        since = (today - timedelta(days=window_days)).isoformat()
        rows = con.execute(
            f"SELECT player_color, result, pgn, opening_name FROM games WHERE source IN ({','.join('?' * len(PEOPLE))}) "
            f"AND played_at >= ? {own} AND player_color IN ('white', 'black') ORDER BY played_at",
            (*PEOPLE, since)).fetchall()
    finally:
        con.close()
    from zugzwang import config as C
    from zugzwang.core.openings import family_key
    out = []
    for color, result, pgn, opening in rows:
        moves = game_moves(pgn or "")
        if len(moves) >= MIN_PLIES:
            fam = family_key(opening, C.TRAINER_FAMILY_ALIASES) if opening else None
            out.append(Game(color, result or "*", moves, fam))
    return out


def _won(g: Game) -> bool:
    return (g.color == "white" and g.result == "1-0") or (g.color == "black" and g.result == "0-1")


# ── coverage: Not covered yet ─────────────────────────────────────────────────

def answers(defining: Sequence[str], moves: Sequence[str]) -> bool:
    """Whether an opening with these defining moves answers the line *moves* (one passes through the other)."""
    n = min(len(defining), len(moves))
    return tuple(defining[:n]) == tuple(moves[:n])


@dataclass
class Gap:
    moves: tuple[str, ...]
    games: int
    replies: dict[str, int] = field(default_factory=dict)      # the user's next move (UCI) -> games, as Black


def not_covered(games: Iterable[Game], color: str, saved: Sequence[Sequence[str]], *,
                min_games: int = MIN_GAMES) -> list[Gap]:
    """The opponent's moves nothing saved for *color* answers (the shallowest on each game), met in at least
    *min_games* games, most games first (then by the moves, for a stable order)."""
    opp_parity = 1 if color == "white" else 0           # the opponent's plies: White's 0, 2, …; Black's 1, 3, …
    found: dict[tuple[str, ...], Gap] = {}
    for g in games:
        if g.color != color:
            continue
        for i in range(opp_parity, len(g.moves), 2):
            node = g.moves[:i + 1]
            if any(answers(d, node) for d in saved):
                continue
            gap = found.setdefault(node, Gap(node, 0))
            gap.games += 1
            if i + 1 < len(g.moves):
                r = g.moves[i + 1]
                gap.replies[r] = gap.replies.get(r, 0) + 1
            break
    rows = [x for x in found.values() if x.games >= min_games]
    rows.sort(key=lambda x: (-x.games, len(x.moves), x.moves))
    return rows


def hint(gap: Gap, share: float = HINT_SHARE, least: int = HINT_MIN, most: int = HINT_MAX) -> list[tuple[str, int]]:
    """The user's usual replies at a gap: at most *most*, each in at least *share* of its games and at least *least*
    games, most first (UCI)."""
    r = sorted(gap.replies.items(), key=lambda kv: (-kv[1], kv[0]))
    return [(u, n) for u, n in r if n >= share * gap.games and n >= least][:most]


# ── scores ────────────────────────────────────────────────────────────────────

def score(n: int, wins: int, draws: int) -> float | None:
    """Wins plus half the draws, as a share of the games (None for none)."""
    return (wins + draws / 2) / n if n else None


def level_counts(files, defining: Sequence[str]) -> tuple[int, int, int] | None:
    """(games, White wins, draws) of the explorer *files* at the defining moves' last move, from the position before it;
    None when a file is missing or the opening has no moves."""
    if not defining or not files or any(f is None for f in files):
        return None
    from zugzwang.core.explorer import poly_key, poly_move
    b = chess.Board()
    for u in defining[:-1]:
        b.push_uci(u)
    m = chess.Move.from_uci(defining[-1])
    key, pm = poly_key(b), poly_move(b, m)
    n = w = d = 0
    for f in files:
        for mv, nn, ww, dd in f.moves(key):
            if mv == pm:
                n, w, d = n + nn, w + ww, d + dd
    return n, w, d


def side_score(counts: tuple[int, int, int] | None, color: str) -> float | None:
    """A side's score from (games, White wins, draws)."""
    if not counts or not counts[0]:
        return None
    n, w, d = counts
    s = score(n, w, d)
    return s if color == "white" or s is None else 1 - s


def your_counts(games: Iterable[Game], family: str, color: str) -> tuple[int, int, int]:
    """(games, wins, draws) of the user's games in *color* the app named by an opening of *family*."""
    n = w = dr = 0
    for g in games:
        if g.color == color and g.family == family:
            n += 1
            w += _won(g)
            dr += g.result == "1/2-1/2"
    return n, w, dr


def games_in(games: Iterable[Game], family: str, color: str) -> int:
    """"In N of your games": the user's games in *color* named by an opening of *family* (`your_counts`)."""
    return your_counts(games, family, color)[0]

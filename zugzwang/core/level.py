"""LEVEL-1 C (COACH.md "LEVEL-1"): difficulty at his level, from Maia-3 23M's probabilities stored per move (schema v35).

What the app says from them (P4, B1 passed: half B's AUC 0.893): on his misses, how often players at his level play the
better move, as a share rounded to the nearest 5 % ("less than 15 %" below it, "more than 95 %" at 0.95 or more), never as
a promise; a second line where it helps ("Most players at your level find this", or the moves most of them play instead);
and the time he took, from the PGN's clocks. The ratings Maia is fed: each side's rating in the game, a Chess.com rating
converted by the ChessGoals table at the game's speed (daily and classical by the rapid column, decided for the owner), a
Lichess rating as it is; any other game (an imported PGN, Spar, a game with no rating) gets none. Pure: no database, no Maia.
"""
from __future__ import annotations

import re

#: the Maia model the measurement used (B1) and the app reads (the published maia-v1, 23M)
MODEL = "23m"

#: his moves that get the card's line (P3: "moves where a better move existed")
MISS_CLASSES = frozenset({"inaccuracy", "mistake", "miss", "blunder"})

#: P6: a miss "most players at your level find" (Practice serves these sooner)
FINDABLE = 0.5

#: how many of Maia's moves are kept per position
TOP = 5

_SPEEDS = {"bullet": "bullet", "blitz": "blitz", "rapid": "rapid", "classical": "rapid", "daily": "rapid"}
_ELO = re.compile(r'^\[(WhiteElo|BlackElo) "(\d+)"\]', re.M)


def ratings(source: str | None, speed: str | None, pgn: str | None) -> tuple[int, int] | None:
    """(White's, Black's) rating on Lichess's scale for Maia, or None where the game gives none."""
    heads = dict(_ELO.findall(pgn or ""))
    try:
        we, be = int(heads["WhiteElo"]), int(heads["BlackElo"])
    except (KeyError, ValueError):
        return None
    if we <= 0 or be <= 0:
        return None
    if source == "lichess":
        return we, be
    if source == "chesscom":
        from zugzwang.core.explorer import chesscom_to_lichess
        col = _SPEEDS.get(speed or "", "rapid")
        return chesscom_to_lichess(we, col)[0], chesscom_to_lichess(be, col)[0]
    return None


def share(p: float) -> tuple[str, int]:
    """(the words, the bar's percent) for a probability: nearest 5 %, "less than 15%", "more than 95%"."""
    if p < 0.15:
        return "less than 15%", 15
    if p >= 0.95:
        return "more than 95%", 95
    n = int(round(p * 100 / 5.0)) * 5
    return f"{n}%", n


def _or(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]


def lines(best_san: str, p_best: float, others: list[tuple[str, float]], practised: bool = False) -> dict:
    """The card's level lines for a miss whose better move is *best_san*: {"line", "share", "detail"}. *others*: Maia's
    most likely moves other than the better one, most likely first, as (SAN, p). *practised*: Practice holds the moment."""
    words, bar = share(p_best)
    if p_best < 0.15:
        line = f"A hard one: players at your level play {best_san} {words} of the time."
    else:
        line = f"Players at your level play {best_san} {words} of the time."
    detail = None
    if p_best >= FINDABLE:
        detail = "Most players at your level find this" + (": Practice brings it back sooner." if practised else ".")
    else:
        got, names = 0.0, []
        for san, p in others[:3]:
            got += p
            names.append(san)
            if got > 0.5:
                detail = f"More than half play {_or(names)} here."
                break
    return {"line": line, "share": bar, "detail": detail}


def _clock(s: float) -> str:
    s = int(s)
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _took(s: float) -> str:
    if s < 9.95:
        v = f"{s:.1f}"
        return "1 second" if v == "1.0" else f"{v} seconds"
    if s < 60:
        return f"{int(round(s))} seconds"
    return _clock(s)


def time_line(spent: float | None, left: float | None) -> str | None:
    """"You moved in 1.4 seconds, with 1:50 left." from the PGN's clocks, or None without them."""
    if spent is None or left is None or spent < 0 or left < 0:
        return None
    return f"You moved in {_took(spent)}, with {_clock(left)} left."

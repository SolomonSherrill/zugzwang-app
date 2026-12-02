"""COACH-3: the coach's strength and the ratings shown beside it (COACH.md "COACH-3: the spec (APPROVED 2026-12-01)").

The owner's rulings: Maia samples its moves like a player; the start is read from MAIA-0 D's tables; it adjusts by results (up
above about half won over recent games, down below about a third), which keeps it a little stronger than him. Options "A
little stronger" (the default) and "Equal". Shown as ≈N on the user's own scale (his Chess.com rating at that time control;
Lichess-only: the ChessGoals conversion with "≈"; none linked: a mid-range start, results only), never Maia's label as a
promise (MAIA-0: the label is not the strength).

**The start (the rule, COACH-3 B; `review/scratch/coach3/b_measure.md`).** The target is the user's Lichess-scale rating at the
game's speed plus OFFSETS[option] plus the results' adjustment. Maia's label for a target is read from MAIA-0 D's human
anchor (`review/scratch/maia0/d_anchor.md`: "plays like (Lichess blitz)" of 23M sampling at 16 labels): the least-squares line
through those 16 points, plays-like = ANCHOR_A + ANCHOR_B × label, inverted, rounded to the nearest 100, within 600–2600.
For the owner (Chess.com blitz 1034 ≈ Lichess 1447): Equal 1800, A little stronger 1900.

**Results (the rule).** Per opponent (Spar's coach, Play's Humanlike), after each game: when at least MIN_GAMES games have
been played since the strength last moved, their mean score (the last WINDOW of them) above UP moves it up STEP Lichess
points, below DOWN moves it down STEP; otherwise it stays. A win scores 1, a draw ½, a loss 0. Both options share the
adjustment (it measures the user against the coach, not the option).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

#: MAIA-0 D's anchor, 23M sampling: plays like (Lichess blitz) ≈ ANCHOR_A + ANCHOR_B × label (least squares, 16 labels)
ANCHOR_A = 129.3358758888171
ANCHOR_B = 0.7455229476405947
LABEL_MIN, LABEL_MAX = 600, 2600
#: the options (Lichess points over the user's level)
OFFSETS = {"stronger": 100, "equal": 0}
DEFAULT_OPTION = "stronger"
#: none linked: a mid-range start (Lichess blitz), then results only
MID_RANGE = 1500
#: results
STEP = 100
WINDOW = 5
MIN_GAMES = 3
UP = 0.5
DOWN = 1 / 3

SPEEDS = ("bullet", "blitz", "rapid", "classical")


def label_clamp(rating: float) -> int:
    """A Maia label: to the nearest 100, within LABEL_MIN–LABEL_MAX."""
    return int(max(LABEL_MIN, min(LABEL_MAX, round(rating / 100) * 100)))


def label_for(target_lichess: float) -> int:
    """Maia's label whose sampled play is anchored at *target_lichess* (MAIA-0 D's line), to the nearest 100."""
    return label_clamp((target_lichess - ANCHOR_A) / ANCHOR_B)


def speed_of_tc(tc: str | None) -> str:
    """Chess.com's speed for a time control "base+inc" in seconds (friends.rating_compare.speed_of): 3+2 and 5+0 blitz,
    10+0 and 15+10 rapid."""
    from zugzwang.core.friends.rating_compare import speed_of
    try:
        base, inc = (int(x) for x in (tc or "").split("+"))
    except ValueError:
        return "blitz"
    return speed_of(base, inc) or "blitz"


@dataclass(frozen=True)
class Level:
    """The user's level at a speed: Lichess scale (for Maia), and as shown (Chess.com scale)."""
    lichess: int
    shown: int | None          # the user's strip: Chess.com rating, or its "≈" estimate from Lichess
    approx: bool               # shown is an estimate (Lichess-only)
    source: str                # "chesscom" | "lichess" | "none"
    speed: str
    platform_speed: str        # the speed the rating came from (the game's own, else the most played)
    sentence: str              # "your Chess.com blitz is 1034"


def user_level(ratings: Sequence[dict], speed: str) -> Level:
    """From explorer.user_ratings: the Chess.com rating at *speed*, else the Lichess one (converted), else the most-played
    speed's of either; none: the mid-range start."""
    from zugzwang.core.explorer import chesscom_to_lichess
    from zugzwang.core.friends.rating_compare import lichess_to_chesscom

    def pick(platform: str, sp: str):
        return next((r for r in ratings if r.get("platform") == platform and r.get("speed") == sp and r.get("rating")),
                    None)
    order = [speed] + [s for s in sorted(SPEEDS, key=lambda s: -sum(r.get("games", 0) for r in ratings
                                                                   if r.get("speed") == s)) if s != speed]
    for sp in order:
        cc = pick("chesscom", sp)
        if cc is not None:
            li, _where = chesscom_to_lichess(int(cc["rating"]), sp if sp != "classical" else "rapid")
            name = "classical" if sp == "classical" else sp
            return Level(lichess=int(li or MID_RANGE), shown=int(cc["rating"]), approx=False, source="chesscom",
                         speed=speed, platform_speed=sp, sentence=f"your Chess.com {name} is {int(cc['rating'])}")
        li = pick("lichess", sp)
        if li is not None:
            est = lichess_to_chesscom(int(li["rating"]), sp)
            return Level(lichess=int(li["rating"]), shown=est, approx=True, source="lichess", speed=speed,
                         platform_speed=sp, sentence=f"your Lichess {sp} is {int(li['rating'])}")
    return Level(lichess=MID_RANGE, shown=None, approx=False, source="none", speed=speed, platform_speed=speed,
                 sentence="no rating of yours is linked")


def adjustment(scores: Iterable[float]) -> tuple[int, int, list[int]]:
    """Replay the results, oldest first: (the adjustment in Lichess points, games since it last moved, the moves made
    after each game: +STEP, -STEP or 0)."""
    delta, since, moves = 0, [], []
    for s in scores:
        since.append(float(s))
        move = 0
        if len(since) >= MIN_GAMES:
            recent = since[-WINDOW:]
            mean = sum(recent) / len(recent)
            if mean > UP:
                move = STEP
            elif mean < DOWN:
                move = -STEP
        if move:
            delta += move
            since = []
        moves.append(move)
    return delta, len(since), moves


def to_shown(target_lichess: float, level: Level) -> int:
    """The coach's ≈N on the user's scale (Chess.com at the speed), to the nearest 10."""
    from zugzwang.core.friends.rating_compare import lichess_to_chesscom
    sp = level.speed if level.speed in ("bullet", "blitz", "rapid") else "rapid"
    est = lichess_to_chesscom(target_lichess, sp)
    if est is None:                    # off the table: keep the user's own offset
        base = level.shown if level.shown is not None else lichess_to_chesscom(MID_RANGE, sp) or 1000
        est = base + (target_lichess - level.lichess)
    return int(round(est / 10) * 10)


def plan(level: Level, option: str, scores: Sequence[float]) -> dict:
    """The coach's strength for the next game: its target, Maia's label, the ≈N shown."""
    delta, since, moves = adjustment(scores)
    target = level.lichess + OFFSETS.get(option, OFFSETS[DEFAULT_OPTION]) + delta
    return {"target": target, "label": label_for(target), "shown": to_shown(target, level), "delta": delta,
            "since": since, "games": len(scores), "lastMove": moves[-1] if moves else 0}

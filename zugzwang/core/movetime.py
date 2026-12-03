"""FIX-1 C3 (APPROVED 2026-12-02): how long a person takes over a move, for the coach and Humanlike.

The model is the simple one: against Maia-3's ponder head on MAIA-0's held-out month (review/scratch/fix1/c_movetime.out,
tools/fix1/movetime_fit.py: 133768 positions of 2144 Lichess games with clocks) its error on log time is lower at every
speed (the mean absolute error on log(t + 0.5) on half B: bullet 0.5803 against the head's 0.6442, blitz 0.6356 / 0.7335,
rapid 0.7494 / 0.8469, classical 0.8422 / 0.8968), and the tool picks by that error. On the spread and the instant replies
neither wins everywhere (half B, head / simple / real): the head's spread is nearer the real one in bullet (sd 0.8296 /
0.8609 / 0.8251), blitz (0.9393 / 0.9150 / 0.9281) and classical (1.1403 / 1.1510 / 1.1067), the simple model's in rapid
(1.0685 / 1.0346 / 1.0472); the KS distance favours the head in bullet (0.193 / 0.209) and rapid (0.071 / 0.074), the
simple model in blitz (0.124 / 0.111) and classical (0.065 / 0.058); the instant replies (t <= 1 s) are nearer the real
share with the head in blitz, rapid and classical (0.194 / 0.182 / 0.285, 0.100 / 0.096 / 0.142, 0.053 / 0.052 / 0.055)
and with the simple model in bullet (0.424 / 0.441 / 0.596). All are small beside the error's margin, so the simple model
ships (decided for the owner, the report). Least squares of y = log(t + 0.5) on the time control (log of base + 40 x
increment), the clock left (log of seconds + 1, and as a share of the base), the move number (/40, capped; the first ten
apart) and Maia's top probability (and its square); one spread per speed. A move's time: exp(mean + spread x a normal
draw) - 0.5, never below 0.

Its known gap (the report's "Decided for the owner"): fewer instant replies than people make (t <= 1 s on half B: bullet
0.441 sampled against 0.596 real, blitz 0.182 / 0.285, rapid 0.096 / 0.142; classical 0.052 / 0.055).

The time comes off the bot's clock (the sidecar waits until it has passed since it asked). The drawn time is kept under
half of what is left, less a second (`think_time`), so the wait it adds never flags the bot; the search's own time is
charged on top, as before FIX-1.
"""
from __future__ import annotations

import math
import random

#: the coefficients, in feats' order (c_movetime.out, "shipped constants")
BETA = (-0.678843, 0.445755, 0.083943, -0.10812, -0.689693, -0.777801, 0.11916, -1.072941)
#: the residual spread on log(t + 0.5) per speed (half A)
SD = {"bullet": 0.7341, "blitz": 0.8198, "rapid": 0.959, "classical": 1.0851}
#: Maia's top probability where no model plays (Stockfish's fallback): the median of the fit's 133768 positions: 0.5254
DEFAULT_TOP = 0.5254
#: an untimed game is timed as 15+0 for the model (its clock never runs down)
UNTIMED = (900.0, 0.0)


def speed(base: float, inc: float) -> str:
    """Lichess's speed for a time control (its estimated duration, base + 40 x increment): the fit's speeds."""
    est = base + 40 * inc
    if est < 179:
        return "bullet"
    if est < 479:
        return "blitz"
    if est < 1499:
        return "rapid"
    return "classical"


def feats(base: float, inc: float, before: float, move_number: int, top: float) -> list[float]:
    mv = max(1, int(move_number))
    return [1.0, math.log(base + 40 * inc), math.log(max(0.0, before) + 1), before / max(base, 1), min(mv, 40) / 40,
            1.0 if mv <= 10 else 0.0, top, top ** 2]


def mean_log(base: float, inc: float, before: float, move_number: int, top: float) -> float:
    return sum(b * x for b, x in zip(BETA, feats(base, inc, before, move_number, top)))


def think_time(tc: tuple[float, float] | None, before: float | None, move_number: int, top: float | None,
               rng: random.Random) -> float:
    """Seconds the bot takes over its move: *tc* (base, increment) or None (untimed), *before* the bot's clock before
    the move (None: untimed), *move_number* the full-move number, *top* Maia's top probability (None: DEFAULT_TOP).
    Capped so the clock never runs out: at most half of what is left less a second (0 with under a second)."""
    base, inc = tc if tc is not None else UNTIMED
    left = before if (tc is not None and before is not None) else base
    mu = mean_log(base, inc, left, move_number, DEFAULT_TOP if top is None else top)
    t = math.exp(mu + SD[speed(base, inc)] * rng.gauss(0.0, 1.0)) - 0.5
    t = max(0.0, t)
    if tc is not None and before is not None:
        t = min(t, max(0.0, (before - 1.0) * 0.5))
    return t

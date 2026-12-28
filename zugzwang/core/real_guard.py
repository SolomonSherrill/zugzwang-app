"""ACC-FIX C2 (WEB.md "ACC-FIX", AF6; owner's go 2026-12-13): the REAL values the app stores, each held to its own range.

The website showed an accuracy of 858,993,459 for both players of a review on an iPhone (0x33333333: exactly the low 32 bits of
67.3, the accuracy the core computes for one side of that game). It did not reproduce in Chromium or WebKit here
(review/scratch/accfix/B.md), so every step guards the value instead, and says in its report where it was caught:

- **write** (`Database.complete_analysis_run`, `update_analysis_summary`, the relabels): an accuracy outside 0-100, or not a number, is
  never stored: the column gets NULL and the run's summary records why (`accuracyFault`);
- **read** (`Database`'s run loaders, the Games list, Home): a stored one is never handed on: None, with the reason
  (`AnalysisRun.accuracy_fault`, the RPC's `analysis.accuracyFault`);
- **the page** (desktop/src/lib/accuracy.ts): the same check on what reaches the screen, and the text it shows built twice;
- **repair at start** (`core/accuracy_repair.py`): a stored bad value is recomputed from the run's stored moves.

Each caught value becomes "–" on the screen and an error report the user is asked to send (REPORTS-1), its message in words that
survive the report's scrubbing (no number of five digits or more): where it was caught, what kind of value it was, and how it
relates to the value the core computed (equal, its low 32 bits read as an integer, its high 32 bits, or another value).

The other REAL values B2 listed (review/scratch/accfix/B.md) are checked when written, by their own ranges in RANGES: the puzzle
rating, its deviation and volatility, an attempt's time and ratings, Practice's loss, the opening trainer's accuracies, Maia's
probabilities and seconds, a game's score against the coach or Humanlike, a tactical idea's material. One outside is refused
(`RealOutOfRange`, which the RPC turns into an error with its report) and never stored. A stored puzzle rating out of range is
repaired when read (`Database.get_puzzle_rating`).
"""
from __future__ import annotations

import math
import struct

#: the range each kind of REAL value must lie in, both ends included
RANGES: dict[str, tuple[float, float]] = {
    "accuracy": (0.0, 100.0),                    # a game's or a run's accuracy, Lichess's formula (classification.game_accuracy)
    "puzzle_rating": (0.0, 4000.0),              # Glicko-2: the start is 800 (config.PUZZLE_RATING_DEFAULT)
    "puzzle_rd": (0.0, 1000.0),                  # its deviation: the start is 350
    "puzzle_volatility": (0.0, 1.0),             # its volatility: the start is 0.06
    "solve_time_s": (0.0, 7 * 24 * 3600.0),      # a puzzle attempt's seconds
    "practice_loss": (0.0, 1.0),                 # a win-probability loss (retry.judge_move: max(0, best - value))
    "trainer_accuracy": (0.0, 1.0),              # an opening trainer run's own accuracy (open_schedule.run_accuracy), a fraction
    "probability": (0.0, 1.0),                   # Maia's p(best move), p(his move)
    "seconds": (0.0, 7 * 24 * 3600.0),           # a Maia read's seconds
    "score": (0.0, 1.0),                         # a game's score for the user: 1, 0.5, 0
    "material": (-1000.0, 1000.0),               # a tactical idea's material at stake in pawns (timeline): a sanity bound
}


class RealOutOfRange(ValueError):
    """A REAL value outside its range, refused before it was stored (or read)."""


def is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def ok(kind: str, x: object) -> bool:
    """True when *x* is a finite number inside *kind*'s range (None is not a value: callers decide what None means)."""
    lo, hi = RANGES[kind]
    return is_number(x) and lo <= x <= hi  # type: ignore[operator]


def describe(x: object, kind: str = "accuracy") -> str:
    """What *x* is, in words a report keeps (no number of five digits or more)."""
    if x is None:
        return "no value"
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return "not a number (" + type(x).__name__ + ")"
    if math.isnan(x):
        return "not a number (NaN)"
    if math.isinf(x):
        return "infinite"
    lo, hi = RANGES[kind]
    whole = "a whole number" if float(x).is_integer() else "a number with a fraction"
    if x < lo:
        return whole + " below the range"
    if x > hi:
        size = ("over a million" if x >= 1e6 else "over a thousand" if x >= 1e3 else "just over the range")
        return whole + ", " + size
    return "in range"


def low_word(x: float) -> int:
    """The low 32 bits of *x* as an IEEE double, read as an unsigned integer (67.3 gives 0x33333333)."""
    return struct.unpack("<Q", struct.pack("<d", float(x)))[0] & 0xFFFFFFFF


def high_word(x: float) -> int:
    return struct.unpack("<Q", struct.pack("<d", float(x)))[0] >> 32


def relation(bad: object, computed: object) -> str:
    """How a caught value *bad* relates to the value the core computed for the same place (the run's summary)."""
    if not is_number(computed):
        return "the computed value is " + describe(computed)
    if not ok("accuracy", computed):
        return "the computed value is out of range too (" + describe(computed) + ")"
    if not is_number(bad):
        return "the computed value is in range"
    if bad == computed:
        return "equal to the computed value"
    if bad in (low_word(computed), low_word(computed) - (1 << 32)):
        return "the computed value's low 32 bits read as an integer"
    if bad in (high_word(computed), high_word(computed) - (1 << 32)):
        return "the computed value's high 32 bits read as an integer"
    return "another value than the computed one"


def check(kind: str, x: object, what: str, *, allow_none: bool = True) -> None:
    """Raise RealOutOfRange when *x* is not a value *kind* allows (None passes when *allow_none*)."""
    if x is None and allow_none:
        return
    if not ok(kind, x):
        raise RealOutOfRange(f"{what} out of range, refused before it was stored: {describe(x, kind)}")


def summary_accuracy(summary: object, side: str) -> object:
    """The accuracy the run's summary (payload_json) holds for *side*, or None."""
    if isinstance(summary, dict):
        s = summary.get(side)
        if isinstance(s, dict):
            return s.get("accuracy")
    return None


def guard_accuracies(summary: dict, white: object, black: object) -> tuple[float | None, float | None, dict]:
    """The write guard: (white, black, summary) to store. A side whose accuracy (the column's, or the summary's) is not a value
    in 0-100 is stored as None, and the summary keeps why under "accuracyFault" {side: reason}; the summary's own accuracy for
    that side becomes None too. A summary with nothing wrong is returned as it is."""
    out: dict[str, float | None] = {"white": white, "black": black}  # type: ignore[dict-item]
    faults: dict[str, str] = {}
    for side in ("white", "black"):
        v = out[side]
        s = summary_accuracy(summary, side)
        if v is not None and not ok("accuracy", v):
            faults[side] = f"refused when stored: {describe(v)}; {relation(v, s)}"
            out[side] = None
        elif s is not None and not ok("accuracy", s):
            faults[side] = f"refused when stored: the summary's is {describe(s)}"
            out[side] = None
    if not faults:
        return out["white"], out["black"], summary
    fixed = dict(summary) if isinstance(summary, dict) else {}
    for side in faults:
        if isinstance(fixed.get(side), dict):
            fixed[side] = {**fixed[side], "accuracy": None}
    fixed["accuracyFault"] = {**(fixed.get("accuracyFault") or {}), **faults}
    return out["white"], out["black"], fixed


def read_fault(stored: object, summary: object, side: str) -> str | None:
    """The read guard for one side: None when *stored* may be shown (a value in 0-100, or None with no fault recorded), else the
    reason. A fault recorded by the write guard is reported again (the screen shows "–" and asks for the report)."""
    if stored is not None and not ok("accuracy", stored):
        return f"caught when read back: {describe(stored)}; {relation(stored, summary_accuracy(summary, side))}"
    if isinstance(summary, dict):
        f = (summary.get("accuracyFault") or {}).get(side) if isinstance(summary.get("accuracyFault"), dict) else None
        if f:
            return str(f)
    return None

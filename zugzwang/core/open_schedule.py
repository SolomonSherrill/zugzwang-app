"""OPEN-2 B (DESIGN.md "OPEN-2: Learn, Test, Review and the schedule", ruling 22c): the opening trainer's review
schedule, version 1. Pure: every function takes the day it is (`today`), so the rule is tested on dates with a fixed clock.

One schedule per line (ECO + name) and colour. The ladder of intervals is `LADDER` (1, 3, 7, 14, 30, 60, 120 days); a
new line stands below its first step. A clean Test or Review run (no wrong move, no hint) on or after the due date moves
one step up; a clean run before the due date leaves the step, interval and due date as they are (it is logged, and counted
in `clean_runs`). A miss (a wrong move or a hint) sends the line back to the
first step, due tomorrow. Learn starts a new line at the first step, due tomorrow, and never lengthens an interval or
moves a due date later. A line is Learned while its interval is at least `LEARNED_DAYS`, and Due on or after its date.

Version 2 (TRAINER-2 E1, owner 2026-12-01, "i agree with b"; HINT-HARD): a run with a hint and no wrong move is **hard**:
on or after the due date the step and interval stay and the line is due one interval from today (it does not grow, and it
is not sent back to tomorrow); before the due date it changes nothing (as an early clean run). Only a wrong move is a miss.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

SCHEDULE_VERSION = 2          # 2 (TRAINER-2 E1, owner 2026-12-01): a hint alone is "hard", not a miss
LADDER: tuple[int, ...] = (1, 3, 7, 14, 30, 60, 120)
LEARNED_DAYS = 14
MODES = ("learn", "test", "review")


@dataclass(frozen=True)
class Schedule:
    """One line and colour's place on the ladder. `step` indexes `LADDER`; `state` is the stored level, 'learning' or
    'learned' (Due is read against today: `shown_state`)."""
    step: int
    interval_days: int
    due_on: date
    state: str
    lapses: int = 0
    clean_runs: int = 0


def _state_for(interval_days: int) -> str:
    return "learned" if interval_days >= LEARNED_DAYS else "learning"


def _at_step(step: int, today: date, lapses: int, clean_runs: int) -> Schedule:
    days = LADDER[step]
    return Schedule(step=step, interval_days=days, due_on=today + timedelta(days=days), state=_state_for(days),
                    lapses=lapses, clean_runs=clean_runs)


def is_clean(errors: int, hints: int) -> bool:
    """A run with no wrong move and no hint."""
    return errors == 0 and hints == 0


def is_hard(errors: int, hints: int) -> bool:
    """Version 2: a run with a hint and no wrong move."""
    return errors == 0 and hints > 0


def result_of(mode: str, errors: int, hints: int) -> str:
    """The run log's result: 'learned' (Learn), 'clean', 'hard' (hints only) or 'miss' (a wrong move)."""
    if mode == "learn":
        return "learned"
    return "clean" if is_clean(errors, hints) else "hard" if is_hard(errors, hints) else "miss"


def run_accuracy(moves: int, errors: int, hints: int) -> float | None:
    """A run's own accuracy: (moves - wrong moves - hints) / moves over every move the user played, never below 0; None
    with no move. (Ruling 18's best_accuracy counts the moves past the line start only.)"""
    if moves <= 0:
        return None
    return max(0.0, (moves - errors - hints) / moves)


def after_test(s: Schedule | None, today: date, *, errors: int, hints: int) -> Schedule:
    """The schedule after a Test or Review run that reached its end."""
    if errors > 0:                                  # a miss: back to the first step, due tomorrow
        return _at_step(0, today, (s.lapses if s else 0) + 1, s.clean_runs if s else 0)
    if hints > 0:                                   # hard (version 2): the interval stays, from today
        if s is None:
            return _at_step(0, today, 0, 0)
        if s.due_on > today:
            return s
        return _at_step(s.step, today, s.lapses, s.clean_runs)
    if s is None:
        return _at_step(0, today, 0, 1)
    if s.due_on > today:                           # early: counted, the step stays
        return replace(s, clean_runs=s.clean_runs + 1)     # the interval and due date stay
    return _at_step(min(s.step + 1, len(LADDER) - 1), today, s.lapses, s.clean_runs + 1)


def after_learn(s: Schedule | None, today: date) -> Schedule:
    """The schedule after a Learn (its second pass ended): a new line Learning, due tomorrow; a scheduled line keeps its
    step and interval, its due date the earlier of its own and tomorrow."""
    tomorrow = today + timedelta(days=1)
    if s is None:
        return Schedule(step=0, interval_days=LADDER[0], due_on=tomorrow, state=_state_for(LADDER[0]))
    return replace(s, due_on=min(s.due_on, tomorrow))


def after_run(s: Schedule | None, today: date, mode: str, *, errors: int, hints: int) -> Schedule:
    if mode not in MODES:
        raise ValueError(f"unknown trainer mode: {mode!r}")
    if mode == "learn":
        return after_learn(s, today)
    return after_test(s, today, errors=errors, hints=hints)


def shown_state(s: Schedule | None, today: date) -> str:
    """'new', 'due', 'learning' or 'learned', as the lobby shows it."""
    if s is None:
        return "new"
    if s.due_on <= today:
        return "due"
    return s.state


def mapped(progress_rows: list[dict], today: date, *, mastered) -> list[tuple[tuple[str, str, str], Schedule]]:
    """Migration v29: today's records into the schedule. `progress_rows` are `opening_trainer_progress` rows (eco,
    name, color, ...); `mastered(row)` is ruling 18's test as built. Mastered rows become Learned at the 14-day step,
    their first reviews spread over the next seven days in (eco, name, color) order; every other row is Learning at the
    first step, due today."""
    out: list[tuple[tuple[str, str, str], Schedule]] = []
    rows = sorted(progress_rows, key=lambda r: (r["eco"], r["name"], r["color"]))
    i = 0
    step14 = LADDER.index(LEARNED_DAYS)
    for r in rows:
        key = (r["eco"], r["name"], r["color"])
        if mastered(r):
            due = today + timedelta(days=1 + (i % 7))
            i += 1
            out.append((key, Schedule(step=step14, interval_days=LEARNED_DAYS, due_on=due, state="learned")))
        else:
            out.append((key, Schedule(step=0, interval_days=LADDER[0], due_on=today, state="learning")))
    return out

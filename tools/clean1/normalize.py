"""CLEAN-1 B: what the comparison leaves out, and why (tools/clean1/dump.py's summary and tools/clean1/compare.py).

Measured on two dumps of one commit (review/scratch/clean1/README.md, "Noise"): everything else matched. Each entry
here is a value the app makes from the moment or the machine's speed, not from the data:

- the temp folder's path (a new one each run), written <TMP>;
- in replies, by method: coach_overview's windowStart (now minus a year), practice_session's session (its start, now),
  repertoire's and openings_explore's addedAt (when the dump's own repertoire call saved the trained opening, now);
- in events: explorer_games_ready's seconds (how long the index took), and every *_progress event (how many arrive
  before a reply depends on the machine's speed);
- in the database: timeline_runs.computed_at and repertoire.added_at (now).
"""
from __future__ import annotations

import json
import re

TMP_RE = re.compile(r"(?:/private)?/var/folders/[^\"\s]*?/T/clean1-[A-Za-z0-9_]+")
REPLY_KEYS = {"coach_overview": {"windowStart"}, "practice_session": {"session"}, "repertoire": {"addedAt"},
              "openings_explore": {"addedAt"}}
EVENT_KEYS = {"explorer_games_ready": {"seconds"}}
VOLATILE_COLUMNS = {("timeline_runs", "computed_at"), ("repertoire", "added_at")}
VOLATILE = "<volatile>"


def _blank(obj, keys):
    if isinstance(obj, dict):
        return {k: (VOLATILE if k in keys else _blank(v, keys)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_blank(v, keys) for v in obj]
    return obj


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def record(rec: dict) -> tuple[str, list[str]]:
    """(the reply, the events) of one dump record as compared."""
    meth = rec["k"].split("|", 1)[0]
    r = TMP_RE.sub("<TMP>", rec["r"])
    if meth in REPLY_KEYS and r:
        r = canon(_blank(json.loads(r), REPLY_KEYS[meth]))
    evs = []
    for e in rec.get("ev", []):
        e = TMP_RE.sub("<TMP>", e)
        name, data = json.loads(e)
        if name.endswith("_progress"):
            continue
        if name in EVENT_KEYS:
            data = _blank(data, EVENT_KEYS[name])
        evs.append(canon([name, data]))
    return r, evs

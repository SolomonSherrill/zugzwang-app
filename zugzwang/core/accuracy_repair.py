"""ACC-FIX C3 (WEB.md "ACC-FIX", AF7; owner's go 2026-12-13): stored reviews whose accuracy is not a value in 0-100 are worked out again
from their stored moves, at the start (the website's `_boot`) and after a library comes in.

A run is repaired when a stored accuracy column is not a number in 0-100 (core/real_guard.py), when its summary's accuracy for a side
is not, or when its summary records a fault the write guard caught (`accuracyFault`). Its accuracies and summary are computed again
by `labelling.summary` over the run's stored plies (their stored labels and scores: no engine, nothing deleted, no label changed),
written through the write guard, and read back. A library with nothing to repair is not written at all; a second pass finds nothing
(idempotent). What it repaired is recorded in the summary (`accuracyRepaired`: {side: what was there}) and returned.
"""
from __future__ import annotations

import json
import logging

from zugzwang.core import labelling, real_guard

logger = logging.getLogger("zugzwang.core.accuracy_repair")

# the candidates, found in SQLite (a library of thousands of runs is not parsed in Python): a column that is not a number in 0-100,
# a summary whose accuracy is not, or a summary carrying the write guard's fault
_FIND = """
    SELECT id, white_accuracy, black_accuracy, payload_json FROM analysis_runs
    WHERE completed_at IS NOT NULL AND (
        (white_accuracy IS NOT NULL AND (typeof(white_accuracy) NOT IN ('real', 'integer')
                                         OR white_accuracy < 0 OR white_accuracy > 100))
     OR (black_accuracy IS NOT NULL AND (typeof(black_accuracy) NOT IN ('real', 'integer')
                                         OR black_accuracy < 0 OR black_accuracy > 100))
     OR instr(COALESCE(payload_json, ''), 'accuracyFault') > 0
     OR (json_valid(payload_json) AND (
            (json_type(payload_json, '$.white.accuracy') IS NOT NULL
             AND json_type(payload_json, '$.white.accuracy') <> 'null'
             AND (json_type(payload_json, '$.white.accuracy') NOT IN ('real', 'integer')
                  OR json_extract(payload_json, '$.white.accuracy') < 0
                  OR json_extract(payload_json, '$.white.accuracy') > 100))
         OR (json_type(payload_json, '$.black.accuracy') IS NOT NULL
             AND json_type(payload_json, '$.black.accuracy') <> 'null'
             AND (json_type(payload_json, '$.black.accuracy') NOT IN ('real', 'integer')
                  OR json_extract(payload_json, '$.black.accuracy') < 0
                  OR json_extract(payload_json, '$.black.accuracy') > 100))))
    )
    ORDER BY id
"""


def find(db) -> list[int]:
    """The ids of the complete runs to repair."""
    return [r[0] for r in db._conn.execute(_FIND).fetchall()]


def stored_faults(db) -> list[dict]:
    """The runs `find` names, each {"run": id, "why": text}: what the Games list and Home hand the page (they show a dash for such a
    run's accuracy, and the page asks for the report once per run). Words a report keeps (core/real_guard.describe)."""
    out = []
    for run_id in find(db):
        row = db._conn.execute("SELECT white_accuracy, black_accuracy, payload_json FROM analysis_runs WHERE id=?",
                               (run_id,)).fetchone()
        try:
            summary = json.loads(row[2] or "{}")
        except ValueError:
            summary = {}
        why = []
        for i, side in enumerate(("white", "black")):
            w = real_guard.read_fault(row[i], summary, side)
            s = real_guard.summary_accuracy(summary, side)
            if not w and s is not None and not real_guard.ok("accuracy", s):
                w = "the summary's accuracy caught when read back: " + real_guard.describe(s)
            if w:
                why.append(side + " " + w)
        out.append({"run": run_id, "why": "; ".join(why) or "caught when read back"})
    return out


def repair(db) -> dict:
    """Repair every run `find` names. Returns {"repaired": [run ids], "failed": [{"run": id, "why": text}]}; a run whose
    recomputed value is still not one (or does not read back) is left with NULL and its fault, and named in "failed"."""
    out: dict = {"repaired": [], "failed": []}
    for run_id in find(db):
        row = db._conn.execute("SELECT white_accuracy, black_accuracy, payload_json FROM analysis_runs WHERE id=?",
                               (run_id,)).fetchone()
        try:
            old = json.loads(row[2] or "{}")
        except ValueError:
            old = {}
        if not isinstance(old, dict):
            old = {}
        plies = db.load_move_analyses(run_id)
        if not plies:
            out["failed"].append({"run": run_id, "why": "the run has no stored moves"})
            continue
        new = labelling.summary(plies)
        # what was there, in words a report keeps (its relation to the value computed now says which step bent it)
        was = {side: real_guard.describe(row[i]) + "; " + real_guard.relation(row[i], new[side]["accuracy"])
               for i, side in enumerate(("white", "black"))
               if row[i] is not None and not real_guard.ok("accuracy", row[i])}
        for side, why in (old.get("accuracyFault") or {}).items() if isinstance(old.get("accuracyFault"), dict) else ():
            was.setdefault(side, str(why))
        for side in ("white", "black"):      # the summary's own value, when only it was bad (checker round 2)
            s = real_guard.summary_accuracy(old, side)
            if s is not None and not real_guard.ok("accuracy", s):
                was.setdefault(side, "the summary's: " + real_guard.describe(s) + "; " + real_guard.relation(s, new[side]["accuracy"]))
        summary = {k: v for k, v in old.items() if k not in ("white", "black", "accuracyFault")}
        summary.update(new)
        if was:
            summary["accuracyRepaired"] = {**(old.get("accuracyRepaired") or {}), **was}
        wa, ba = new["white"]["accuracy"], new["black"]["accuracy"]
        db.update_analysis_summary(run_id, summary, white_accuracy=wa, black_accuracy=ba)
        back = db._conn.execute("SELECT white_accuracy, black_accuracy FROM analysis_runs WHERE id=?", (run_id,)).fetchone()
        if (back[0], back[1]) == (wa, ba) and all(v is None or real_guard.ok("accuracy", v) for v in back):
            out["repaired"].append(run_id)
        else:
            out["failed"].append({"run": run_id, "why": "recomputed: white " + real_guard.describe(back[0])
                                  + ", black " + real_guard.describe(back[1])})
    if out["repaired"] or out["failed"]:
        logger.warning("accuracy repair: %d runs repaired, %d not: %s", len(out["repaired"]), len(out["failed"]),
                       out["failed"])
    return out

"""ANALYSIS-2 E (BRILLIANT.md "ANALYSIS-2 E — BR-H ships"): BR-H on as classifier version 14; the brilliant backfill runs
BR-H's capture searches for a candidate with none stored (or one missing), stores them (`declined_json`) with the verification
and relabels; a run whose candidate lacks them is not stamped complete."""
from __future__ import annotations

import json

import chess
import chess.engine

from tests.test_brilliant_backfill import Engine, _store, db  # noqa: F401  (the fixture)
from zugzwang import config as C
from zugzwang.core import brilliant_backfill as BB
from zugzwang.core import labelling
from zugzwang.core.classification import CLASSIFIER_VERSION


def test_version_14_turns_br_h_on():
    assert CLASSIFIER_VERSION == 16 and C.BRILLIANT_DECLINED is True        # 14 turned BR-H on; 15 (SHIP-1 B) and 16 (BRIL-6) keep it on


CAPS = ["x1", "x2"]


def _declined_stand_in(ma, after=None, *, rating=None, verify=None, declined=None, deep=None):
    """BR-H's stand-in: ply 0 a candidate whose two captures must both be searched and lose; then BR-F's verification."""
    if ma.ply != 0 or declined is None or verify is None:
        return None
    got = declined(ma, CAPS)
    if not got or any(c not in got for c in CAPS) or any(got[c][0] < 0 for c in CAPS):
        return None
    v = verify(ma)
    return "declined" if v is not None and v[0] is not None and v[0] >= 0 else None


def test_the_backfill_searches_stores_relabels_and_stamps(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(labelling, "brilliant_path", _declined_stand_in)
    searched = []
    monkeypatch.setattr(BB, "declined_search", lambda e, f, u, caps: searched.append(list(caps)) or {c: [300, None, []] for c in caps})
    _, run = _store(db)
    assert BB.stamp_if_complete(db, run) is False                # the candidate lacks its capture searches
    plies, final, ratings = BB.load_run(db, run)
    res = BB.compute_run(plies, final, ratings, run, Engine(lambda board: chess.engine.Cp(-50)))
    assert searched == [CAPS] and res.declined == {0: {c: [300, None, []] for c in CAPS}}
    assert res.verify == {0: (50, None)} and res.brilliants == [0]
    BB.apply(db._conn, res)
    row = {m.ply: m for m in db.load_move_analyses(run)}[0]
    assert row.classification == "brilliant" and json.loads(row.declined_json) == {c: [300, None, []] for c in CAPS}
    assert db._conn.execute("SELECT brilliant_backfill FROM analysis_runs WHERE id=?", (run,)).fetchone()[0] \
        == BB.backfill_key()


def test_a_stored_result_missing_a_capture_asks_for_it_and_is_not_complete(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(labelling, "brilliant_path", _declined_stand_in)
    _, run = _store(db)
    # the analysis loop stored only one capture (the other's search failed)
    db._conn.execute("UPDATE move_analyses SET declined_json=? WHERE run_id=? AND ply=0",
                     (json.dumps({"x1": [300, None, []]}), run))
    db._conn.commit()
    assert BB.stamp_if_complete(db, run) is False
    searched = []
    monkeypatch.setattr(BB, "declined_search", lambda e, f, u, caps: searched.append(list(caps)) or {c: [300, None, []] for c in caps})
    plies, final, ratings = BB.load_run(db, run)
    res = BB.compute_run(plies, final, ratings, run, Engine(lambda board: chess.engine.Cp(-50)))
    assert searched == [["x2"]]                                   # only the missing capture
    assert res.declined[0] == {"x1": [300, None, []], "x2": [300, None, []]} and res.brilliants == [0]

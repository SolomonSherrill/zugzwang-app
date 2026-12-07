"""FIX-2 B (EVAL.md "FIX-2"; owner, 2026-12-06: "if a move is a mistake, we shouldn't be praising it"): the "what the move does"
line is not given on a move labelled mistake, miss or blunder, in Review's answer (`rpc_explain_move`'s `effects_line`) and on
Analysis's labels (the label worker's `line`); every other label keeps it; a mistake's card keeps its own sentence."""
from __future__ import annotations

import chess
import pytest

from tests.test_move_effects import db, stored  # noqa: F401  (fixtures)
from zugzwang.core import label_runner as LR
from zugzwang.core.move_effects import line as L

HIDDEN = ["mistake", "miss", "blunder"]
KEPT = ["brilliant", "great", "best", "excellent", "good", "inaccuracy"]


def _label(srv, gid, cls: str) -> None:
    """Relabel ply 3 (2...Nc6, "defends your pawn and develops your knight" as stored) as *cls*."""
    srv._db._conn.execute(
        "UPDATE move_analyses SET classification = ? WHERE ply = 3 AND run_id = (SELECT MAX(id) FROM analysis_runs)", (cls,))
    srv._db._conn.commit()


def test_the_hidden_labels_are_mistake_miss_and_blunder():
    assert L.HIDDEN_LABELS == frozenset(HIDDEN)
    from zugzwang.core.patterns import SERIOUS
    from zugzwang.core.review_extras import ERROR_CLASSES
    assert set(SERIOUS) == set(ERROR_CLASSES) == L.HIDDEN_LABELS      # the labels the app ranks together
    assert all(not L.shown_for(c) for c in HIDDEN) and all(L.shown_for(c) for c in KEPT + ["book", None])


@pytest.mark.parametrize("cls", HIDDEN + KEPT)
def test_review_answer_per_label(stored, cls):  # noqa: F811
    srv, gid = stored
    _label(srv, gid, cls)
    got = srv.rpc_explain_move(gid, 3)["effects_line"]
    assert got == (None if cls in HIDDEN else "defends your pawn and develops your knight")


@pytest.mark.parametrize("cls", HIDDEN)
def test_a_bad_moves_card_keeps_its_own_sentence(stored, monkeypatch, cls):  # noqa: F811
    srv, gid = stored
    _label(srv, gid, cls)
    hidden = srv.rpc_explain_move(gid, 3)
    monkeypatch.setattr(L, "HIDDEN_LABELS", frozenset())
    shown = srv.rpc_explain_move(gid, 3)
    assert hidden["effects_line"] is None and shown["effects_line"]
    for k in ("card", "claims", "sentences", "descriptions", "findings"):
        assert hidden[k] == shown[k], k


@pytest.mark.parametrize("cls", HIDDEN + KEPT)
def test_analysis_label_per_label(monkeypatch, cls):
    from tests.test_move_labels import E3, _e3_runner, _until
    runner, events, _ = _e3_runner(monkeypatch, "analysis")
    try:
        _until(lambda: events and events[-1]["done"])
        j = LR.Job(key="fix2", screen="analysis", start_fen=chess.STARTING_FEN, moves=E3, from_index=0, rows=[],
                   book_open=False, ratings=None)
        la = type("La", (), {"label": cls, "checking": False})()
        want = None if cls in HIDDEN else "defends your pawn and develops your knight"
        assert runner._effects_line(j, 3, la) == want
        checking = type("La", (), {"label": cls, "checking": True})()
        j.effects.clear()
        assert runner._effects_line(j, 3, checking) is None              # never before the final label
    finally:
        runner.shutdown()

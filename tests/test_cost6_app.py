"""COST-6 E (EXPLANATIONS.md "COST-6", Z9): which build shows which of the cost's sets. A packaged build and the website show a middlegame mistake's sentence
(M5) and nothing else; a dev build shows COST-3's too. And the website's runner: M5's searches stepped on the site's engine. No Stockfish."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import chess
import pytest

from tests.test_cost5_app import GUARD, SENTENCE, by_ply, search
from tests.test_web1_engine import FakeBridge, FakeUci, web  # noqa: F401 — the fixture
from tests.test_web1_runners import _events, _run
from zugzwang import config as C
from zugzwang.core import review_extras as RE
from zugzwang.core.cost import item as IT
from zugzwang.web.engine import FULL_SHA256

_REPO = Path(__file__).resolve().parents[1]
M5_ONLY = frozenset({"M5"})
EVERY = ["L", "M", "M5"]


@pytest.mark.parametrize("how, sets", [("", EVERY), ("sys.frozen = True", EVERY), ("sys.platform = 'emscripten'", EVERY)])
def test_what_each_build_shows(how, sets):
    """The dev run; a packaged build; the website (Pyodide's platform): every set in each (SHIP-2 C)."""
    code = f"import sys, json\n{how}\nimport zugzwang.config as C\nprint(json.dumps([sorted(C.COST_SETS), C.COST_ENABLED, C.COST_M, C.COST_L]))"
    out = subprocess.run([sys.executable, "-c", code], cwd=_REPO, capture_output=True, text=True)
    assert json.loads(out.stdout) == [sets, True, True, True], out.stderr


def test_one_switch_per_set():
    assert IT.SETS == C.COST_SETS == frozenset({"M", "L", "M5"})
    assert IT.COST4_SETS == frozenset()                                   # good moves and missed chances: off everywhere (UX-2 D)
    src = (_REPO / "zugzwang/config.py").read_text()
    assert "COST_M5 = COST_M = COST_L = True" in src


@pytest.mark.parametrize("phase, label, sets", [
    ("middlegame", "blunder", ["M5"]), ("middlegame", "inaccuracy", None), ("opening", "blunder", None), ("endgame", "mistake", None)])
def test_with_m5_alone_only_a_middlegame_mistake_is_made(monkeypatch, phase, label, sets):
    monkeypatch.setattr(IT, "SETS", M5_ONLY)
    monkeypatch.setattr(RE, "phase_of_plies", lambda fens: [phase] * len(fens))
    it = IT.read_item(by_ply(label), 0, None, "white", None)
    assert (it and it["sets"]) == sets
    if it is not None:
        assert it["lines"] == {} and not IT.needs_end(it) and not IT.needs_stable(it)    # none of COST-3's reads
        s = IT.say(IT.fill(it, None, None, search))
        assert s["sentence"] == SENTENCE and s["line"] is None


@pytest.mark.parametrize("sets, label, phase, asked", [
    (M5_ONLY, "blunder", "middlegame", True), (M5_ONLY, "inaccuracy", "middlegame", False), (M5_ONLY, "blunder", "opening", False),
    (frozenset({"L", "M", "M5"}), "inaccuracy", "opening", True), (frozenset({"L", "M", "M5"}), "best", "middlegame", False)])
def test_analysis_searches_only_for_a_move_that_can_have_a_text(monkeypatch, sets, label, phase, asked):
    monkeypatch.setattr(IT, "SETS", sets)
    assert IT.line_asked(label, phase) is asked


def test_analysis_in_a_packaged_build(monkeypatch):
    monkeypatch.setattr(IT, "SETS", M5_ONLY)
    before = [{"cp": 300, "mate": None, "uci": ["c3d4", "c5e6"]}]
    after = [{"cp": 300, "mate": None, "uci": ["c5d3", "b4b3", "d3e1"]}]
    b = chess.Board(GUARD)
    assert IT.line_item(b.fen(), "c3b4", "blunder", before, after, "middlegame")["sets"] == ["M5"]
    assert IT.line_item(b.fen(), "c3b4", "blunder", before, after, "endgame") is None
    assert IT.line_item(b.fen(), "c3b4", "inaccuracy", before, after, "middlegame") is None


def _site(web):  # noqa: F811
    srv = web.build()
    fake = FakeUci()
    srv.attach_engine(fake.run, FakeBridge(fake, slow=2), "full", "worker", FULL_SHA256)
    srv.take_output()
    return srv, fake


def test_the_website_makes_it_on_its_own_engine_between_reviews(web, monkeypatch):  # noqa: F811
    """No thread: a task that holds the site's engine while its searches run, so a review's searches are never among them."""
    from tests.test_web1_engine import _game
    srv, fake = _site(web)
    runner = srv._cost_runner()
    texts = {"sentence": "It allows this.", "line": None, "lineBody": None, "form": None, "marks": {"red": [], "yellow": None, "check": []}}

    def answer(job):
        runner.test_search(chess.Board())
        runner.test_search(chess.Board(), chess.Move.from_uci("e2e4"))
        return texts
    monkeypatch.setattr(runner, "answer", answer)
    runner.submit({"key": "k1", "item": {}, "cache": ("c1",)})
    srv.step()
    srv.step()
    assert srv._engine_held is True and runner._thread is None
    srv.rpc_analyze_game(_game(srv))
    _run(srv)
    gos = [c for c in fake.commands if c.startswith("go ")]
    cost = [i for i, c in enumerate(gos) if "movetime" in c]
    review = [i for i, c in enumerate(gos) if "movetime" not in c]
    assert len(cost) == 2 and review and max(cost) < min(review)
    got = next(e for e in _events(srv) if e.get("event") == "move_cost")["data"]
    assert got["key"] == "k1" and got["sentence"] == "It allows this."
    assert srv._engine_held is False and runner.known(("c1",)) == texts


def test_an_engine_that_fails_on_the_website_leaves_nothing_held(web, monkeypatch):  # noqa: F811
    srv, _fake = _site(web)

    def broken():
        raise RuntimeError("no engine")
    monkeypatch.setattr(srv, "lite", broken)
    srv._cost_runner().submit({"key": "k1", "item": {}, "cache": ("c1",)})
    for _ in range(4):
        srv.step()
    assert srv._engine_held is False
    assert next(e for e in _events(srv) if e.get("event") == "move_cost")["data"]["error"] == "no engine"

"""CHAIN-1 (EXPLANATIONS.md "CHAIN-1"): the tactic that takes two or three moves. Positions with their searches recorded (tests/data/chain1_cases.json, written by
tools/chain1/cases.py), so nothing here needs an engine; and the switch, on in every build since SHIP-3."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import chess
import pytest

from zugzwang import config as C
from zugzwang.core.chain import app as CH
from zugzwang.core.chain import item as IT

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "sidecar"))
from features.cost import CostMixin, CostRunner  # noqa: E402
CASES = json.loads((_REPO / "tests" / "data" / "chain1_cases.json").read_text(encoding="utf-8"))
SAID = [c for c in CASES if c["says"]]


def searches(case):
    def many(board, n):
        return case["searches"][f"{board.fen()}|{n}"]

    def test(board, move=None):
        return case["searches"][f"{board.fen()}|{move.uci() if move else ''}|test"]
    return many, test


@pytest.mark.parametrize("case", CASES, ids=[c["what"] for c in CASES])
def test_what_each_position_says(case):
    out = IT.judge(case["item"], *searches(case))
    assert (out.get("sentence"), out.get("silent")) == (case["says"], case["silent"])
    assert (out.get("span"), out.get("kind"), json.loads(json.dumps(out.get("marks")))) == (case["span"], case["kind"], case["marks"])


@pytest.mark.parametrize("start, says", [
    ("r2qnrk1/ppp2ppp", "9...Qf6 lets White trap your queen: 10.Bg5 Qg6 11.Nh4."),
    ("r1b1k2r/pp1p1ppp", "13...Ne5 walks into a pin on your king: 14.f4 attacks the knight and it can't move.")])
def test_the_prompts_two_chains_in_its_own_words(monkeypatch, start, says):
    case, = [c for c in CASES if c["item"]["fen"].startswith(start)]
    monkeypatch.setattr(IT, "OFF", frozenset())
    assert IT.judge(case["item"], *searches(case))["sentence"] == says == case["without_off"]


def test_the_kinds_the_last_round_turned_off():
    """H11: a kind that missed a bar in the last round it had an item in says nothing, and no second sentence speaks in its place."""
    assert IT.OFF == {("near", "guard"), ("near", "discovered"), ("chain", "guard"), ("chain", "mate threat"), ("chain", "trap"), ("chain", "lure")}
    assert not {(c["span"], c["kind"]) for c in SAID} & IT.OFF
    off = [c for c in CASES if (c["silent"] or "").startswith("off: ")]
    assert sorted(c["silent"] for c in off) == ["off: chain trap"] * 2 + ["off: near discovered"] and all(c["without_off"] for c in off)


@pytest.mark.parametrize("case", CASES, ids=[c["what"] for c in CASES])
def test_what_it_would_say_with_no_kind_off(monkeypatch, case):
    monkeypatch.setattr(IT, "OFF", frozenset())
    assert IT.judge(case["item"], *searches(case)).get("sentence") == case["without_off"]


@pytest.mark.parametrize("case", SAID, ids=[c["what"] for c in SAID])
def test_every_move_printed_is_legal_where_it_stands(case):
    """Each move named with its number is played on the board of the stored line (or of the proof's own line) at that number."""
    import re
    it = case["item"]
    lines = [[it["uci"], *it["after"]], it["pv"], *([it["uci"], *it["after"][:k], *s["pv"]] for k in range(3) for q in case["searches"].values() for s in (q if isinstance(q, list) else [q]))]
    legal = set()
    for line in lines:
        b = chess.Board(it["fen"])
        for u in line:
            m = chess.Move.from_uci(u)
            if m not in b.legal_moves:
                break
            legal.add((b.fullmove_number, b.turn, b.san(m)))
            b.push(m)
    for no, dots, san in re.findall(r"(\d+)(\.\.\.|\.)([A-Za-z][\w=+#-]*)", case["says"]):
        assert (int(no), dots == ".", san) in legal, (no, dots, san)


def _moves(case):
    """The stored moves the app reads: his move, with the line after it in the reply's own pv."""
    it = case["item"]
    b = chess.Board(it["fen"])
    after = b.copy()
    after.push_uci(it["uci"])
    mine = SimpleNamespace(is_book=False, fen_before=it["fen"], played_uci=it["uci"], best_uci=it["best"], pv_uci=" ".join(it["pv"]), classification="mistake",
                           score_before_cp=it["sb"][0], score_before_mate=it["sb"][1], score_after_cp=it["sa"][0], score_after_mate=it["sa"][1])
    nxt = SimpleNamespace(is_book=False, fen_before=after.fen(), played_uci=it["after"][0], best_uci=it["after"][0], pv_uci=" ".join(it["after"]), classification="best",
                          score_before_cp=it["sa"][0], score_before_mate=it["sa"][1], score_after_cp=None, score_after_mate=None)
    return {4: mine, 5: nxt}, "white" if b.turn else "black"


def test_on_in_every_build():
    for how in ("", "sys.frozen = True", "sys.platform = 'emscripten'"):
        out = subprocess.run([sys.executable, "-c", f"import sys\n{how}\nimport zugzwang.config as C\nprint(C.CHAIN)"], cwd=_REPO, capture_output=True, text=True)
        assert out.stdout.strip() == "True", out.stderr


def test_what_the_app_reads(monkeypatch):
    by_ply, side = _moves(SAID[0])
    other = "black" if side == "white" else "white"
    monkeypatch.setattr(C, "CHAIN", False)
    assert CH.read(by_ply, 4, None, side, None) is None                         # the switch off
    monkeypatch.setattr(C, "CHAIN", True)
    assert CH.read(by_ply, 4, None, side, None)["uci"] == SAID[0]["item"]["uci"]
    assert CH.read(by_ply, 4, None, side, "a card") is None                     # a card speaks
    assert CH.read(by_ply, 4, None, other, None) is None                        # not his move
    by_ply[4].classification = "inaccuracy"
    assert CH.read(by_ply, 4, None, side, None) is None


def _runner(monkeypatch, cost):
    r, asked = CostRunner.__new__(CostRunner), []
    many, test = searches(SAID[0])
    monkeypatch.setattr(r, "_cost_texts", lambda job: cost, raising=False)
    monkeypatch.setattr(r, "many_search", lambda b, n: asked.append(b.fen()) or many(b, n), raising=False)
    monkeypatch.setattr(r, "test_search", test, raising=False)
    return r, asked


@pytest.mark.parametrize("cost", [{"sentence": "the cost's", "line": None}, {"sentence": None, "line": "the cost's line"}])
def test_never_two_sentences_the_cost_comes_first(monkeypatch, cost):
    r, asked = _runner(monkeypatch, cost)
    assert r.answer({"item": {}, "chain": SAID[0]["item"]}) == cost and asked == []


@pytest.mark.parametrize("item", [{}, None])
def test_the_chain_speaks_where_the_cost_is_silent(monkeypatch, item):
    r, asked = _runner(monkeypatch, {"sentence": None, "line": None})
    out = r.answer({"item": item, "chain": SAID[0]["item"]})
    assert out["sentence"] == SAID[0]["says"] and out["line"] is None and out["marks"] == SAID[0]["marks"] and asked


def test_a_silent_move_with_nothing_to_prove_asks_no_engine():
    kept = []
    host = CostMixin()
    host._cost = SimpleNamespace(keep=lambda cache, texts: kept.append(texts), submit=lambda job: pytest.fail("no search is asked for"))
    assert host._cost_answer("k", ("c",), None) == {"key": "k", "none": True} and kept == [{"none": True}]

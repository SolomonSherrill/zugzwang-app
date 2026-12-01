"""OPEN-3 C: the owner's review page and the tool that applies its results (DESIGN.md "OPEN-3"), on a sample."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from zugzwang.core import opening_descriptions as od

ROOT = Path(__file__).resolve().parents[1]


def _tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "open3" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


apply_review = _tool("apply_review")
review_page = _tool("review_page")


def _entry(fam: str, rev: int) -> dict:
    text = f"The {fam} is a chess opening."
    return {"family": fam, "title": fam, "url": "https://en.wikipedia.org/wiki/X", "revision": rev,
            "revisionUrl": f"https://en.wikipedia.org/w/index.php?title=X&oldid={rev}", "revisionTime": "2026-11-01T00:00:00Z",
            "redirectedFrom": None, "section": None, "why": "its own article", "taken": "2026-12-01", "licence": "CC BY-SA 4.0",
            "trimmed": True, "sentences": 1, "original": text, "text": text, "adapted": False, "approved": False, "review": None}


@pytest.fixture
def sample() -> dict:
    return {"version": 1, "taken": "2026-12-01", "families": 5,
            "entries": {f: _entry(f, 100 + i) for i, f in enumerate(["Alpha Gambit", "Beta Defense", "Gamma Game", "Delta Attack"])},
            "none": {"Epsilon System": "no English Wikipedia article"}}


def _results(**items) -> dict:
    return {"kind": "open3-review", "version": 1, "bundleTaken": "2026-12-01", "results": items}


def test_approve_edit_reject_on_a_sample(sample, tmp_path):
    res = _results(**{"Alpha Gambit": {"verdict": "approve", "revision": 100},
                      "Beta Defense": {"verdict": "edit", "revision": 101, "text": "  A defence,\n edited by hand.  "},
                      "Gamma Game": {"verdict": "reject", "revision": 102}})
    out, counts = apply_review.apply(sample, res, "2026-12-02")
    assert counts == {"approve": 1, "edit": 1, "reject": 1}
    a, b, g, d = (out["entries"][f] for f in ["Alpha Gambit", "Beta Defense", "Gamma Game", "Delta Attack"])
    assert a["approved"] and not a["adapted"] and a["text"] == a["original"]
    assert b["approved"] and b["adapted"] and b["text"] == "A defence, edited by hand."
    assert not g["approved"]
    assert d == sample["entries"]["Delta Attack"]  # not named: untouched
    assert a["review"] == {"verdict": "approve", "date": "2026-12-02"}
    assert sample["entries"]["Alpha Gambit"]["approved"] is False  # the input is not changed
    # what the app then shows: the approved one from Wikipedia, the edited one adapted, nothing for the others
    p = tmp_path / "descriptions.json"
    p.write_text(json.dumps(out))
    shown = od.approved(p)
    assert set(shown) == {"Alpha Gambit", "Beta Defense"}
    assert shown["Alpha Gambit"]["credit"] == "From Wikipedia"
    assert shown["Beta Defense"]["credit"] == "Adapted from Wikipedia"


def test_an_edit_left_as_it_was_is_not_adapted(sample):
    res = _results(**{"Alpha Gambit": {"verdict": "edit", "revision": 100, "text": "The Alpha Gambit is a chess opening."}})
    out, _ = apply_review.apply(sample, res, "2026-12-02")
    assert out["entries"]["Alpha Gambit"]["approved"] and not out["entries"]["Alpha Gambit"]["adapted"]


@pytest.mark.parametrize("items,why", [
    ({"Zeta Opening": {"verdict": "approve", "revision": 1}}, "no such family"),
    ({"Epsilon System": {"verdict": "approve", "revision": 1}}, "has no description"),
    ({"Alpha Gambit": {"verdict": "approve", "revision": 999}}, "not the bundle's"),
    ({"Alpha Gambit": {"verdict": "maybe", "revision": 100}}, "unknown verdict"),
    ({"Alpha Gambit": {"verdict": "edit", "revision": 100, "text": "  "}}, "no text"),
])
def test_problems_stop_it(sample, items, why):
    with pytest.raises(apply_review.ReviewError, match=why):
        apply_review.apply(sample, _results(**items), "2026-12-02")


def test_not_a_review_is_refused(sample):
    with pytest.raises(apply_review.ReviewError):
        apply_review.apply(sample, {"results": {}}, "2026-12-02")


def test_the_command_writes_nothing_on_a_problem(sample, tmp_path):
    b = tmp_path / "descriptions.json"
    b.write_text(json.dumps(sample))
    before = b.read_text()
    r = tmp_path / "r.json"
    r.write_text(json.dumps(_results(**{"Alpha Gambit": {"verdict": "approve", "revision": 100},
                                        "Beta Defense": {"verdict": "approve", "revision": 7}})))
    p = subprocess.run([sys.executable, str(ROOT / "tools/open3/apply_review.py"), str(r), "--bundle", str(b)],
                       capture_output=True, text=True)
    assert p.returncode == 1 and "nothing written" in p.stderr
    assert b.read_text() == before
    r.write_text(json.dumps(_results(**{"Alpha Gambit": {"verdict": "approve", "revision": 100}})))
    p = subprocess.run([sys.executable, str(ROOT / "tools/open3/apply_review.py"), str(r), "--bundle", str(b), "--date", "2026-12-02"],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert json.loads(b.read_text())["entries"]["Alpha Gambit"]["approved"] is True


def test_the_page_has_a_card_per_entry_and_lists_the_rest(sample):
    html = review_page.page(sample)
    for f, e in sample["entries"].items():
        assert f'data-family="{f}"' in html
        assert f'data-revision="{e["revision"]}"' in html
        assert e["revisionUrl"].replace("&", "&amp;") in html
    assert "Epsilon System" in html and "no English Wikipedia article" in html
    for word in ("Approve", "Edit", "Reject", "Copy results", "0 of 4 reviewed"):
        assert word in html
    assert '"kind": "open3-review"' in html

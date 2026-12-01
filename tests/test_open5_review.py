"""OPEN-5 E: the review page for the lead paragraphs and the 44's new entries, and apply_review.py on its results (DESIGN.md
"OPEN-5"), on a sample."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _tool(path: str):
    spec = importlib.util.spec_from_file_location(Path(path).stem + "_t5", ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


apply_review = _tool("tools/open3/apply_review.py")
review_page = _tool("tools/open5/review_page.py")
URL = "https://en.wikipedia.org/w/index.php?title=X&oldid={}"


def _entry(fam: str, rev: int, para: str | None = None) -> dict:
    text = f"The {fam} is a chess opening."
    e = {"family": fam, "title": fam, "url": "https://en.wikipedia.org/wiki/X", "revision": rev, "revisionUrl": URL.format(rev),
         "revisionTime": "2026-11-01T00:00:00Z", "redirectedFrom": None, "section": None, "why": "its own article",
         "taken": "2026-12-01", "licence": "CC BY-SA 4.0", "trimmed": True, "sentences": 1, "original": text, "text": text,
         "adapted": False, "approved": True, "review": {"verdict": "approve", "date": "2026-12-01"}}
    p = para if para is not None else text + " It has a longer paragraph."
    e["paragraph"] = {"text": p, "original": p, "revision": rev, "revisionUrl": URL.format(rev), "revisionTime": "2026-11-01T00:00:00Z",
                      "taken": "2026-12-01", "trimmed": True, "adapted": False, "approved": False, "review": None}
    return e


def _borrowed(fam: str, kind: str, rev: int) -> dict:
    text = "The Parent Gambit is a chess opening. White gives a pawn."
    return {"family": fam, "kind": kind, "title": "Parent Gambit", "url": "https://en.wikipedia.org/wiki/Parent_Gambit",
            "revision": rev, "revisionUrl": URL.format(rev), "revisionTime": "2026-11-01T00:00:00Z", "redirectedFrom": None,
            "section": "Accepted: 2...exf4" if kind == "section" else None, "sectionAnchor": "Accepted:_2...exf4" if kind == "section" else None,
            "parent": "Parent Gambit" if kind == "parent" else None, "label": "From Wikipedia's article on the Parent Gambit",
            "why": "x", "taken": "2026-12-01", "licence": "CC BY-SA 4.0", "trimmed": True, "sentences": None, "original": text,
            "text": text, "adapted": False, "approved": False, "review": None}


@pytest.fixture
def sample() -> dict:
    return {"version": 2, "taken": "2026-12-01", "paragraphsTaken": "2026-12-01", "families": 6,
            "entries": {"Alpha Gambit": _entry("Alpha Gambit", 100), "Beta Defense": _entry("Beta Defense", 101),
                        "Gamma Game": _entry("Gamma Game", 102, para="The Gamma Game is a chess opening."),
                        "Parent Gambit Accepted": _borrowed("Parent Gambit Accepted", "parent", 103),
                        "Parent Gambit Declined": _borrowed("Parent Gambit Declined", "section", 104)},
            "none": {"Epsilon System": "no English Wikipedia article"}}


def _results(**items) -> dict:
    return {"kind": "open5-review", "version": 1, "bundleTaken": "2026-12-01", "results": items}


def test_paragraphs_and_borrowed_entries_applied(sample):
    res = _results(**{"Alpha Gambit": {"part": "paragraph", "verdict": "approve", "revision": 100},
                      "Beta Defense": {"part": "paragraph", "verdict": "edit", "revision": 101, "text": " A defence,\n by hand. "},
                      "Gamma Game": {"part": "paragraph", "verdict": "reject", "revision": 102},
                      "Parent Gambit Accepted": {"part": "entry", "verdict": "approve", "revision": 103},
                      "Parent Gambit Declined": {"part": "entry", "verdict": "edit", "revision": 104, "text": "Black declines."}})
    out, counts = apply_review.apply(sample, res, "2026-12-03")
    assert counts == {"approve": 2, "edit": 2, "reject": 1}
    E = out["entries"]
    a, b, g = E["Alpha Gambit"], E["Beta Defense"], E["Gamma Game"]
    assert a["paragraph"]["approved"] and not a["paragraph"]["adapted"] and a["paragraph"]["review"] == {"verdict": "approve", "date": "2026-12-03"}
    assert b["paragraph"]["text"] == "A defence, by hand." and b["paragraph"]["adapted"] and b["paragraph"]["approved"]
    assert not g["paragraph"]["approved"]
    # the short texts are untouched
    for x in (a, b, g):
        assert x["approved"] is True and x["review"] == {"verdict": "approve", "date": "2026-12-01"}
    assert E["Parent Gambit Accepted"]["approved"] and not E["Parent Gambit Accepted"]["adapted"]
    assert E["Parent Gambit Declined"]["approved"] and E["Parent Gambit Declined"]["adapted"]
    # what the app then shows is the loader's (tests/test_open5_descriptions.py, OPEN-5 D); the tool's summary counts it the same way
    # (checker E, round 1): 3 short texts or paragraphs and the 2 borrowed entries shown, the edited paragraph and entry adapted
    assert apply_review.summary(out) == (5, 2, 2)


@pytest.mark.parametrize("item,why", [
    ({"part": "paragraph", "verdict": "approve", "revision": 999}, "revision"),
    ({"part": "lead", "verdict": "approve", "revision": 100}, "unknown part"),
    ({"part": "paragraph", "verdict": "maybe", "revision": 100}, "unknown verdict"),
    ({"part": "paragraph", "verdict": "edit", "revision": 100, "text": "  "}, "no text"),
])
def test_a_bad_item_stops_it_with_nothing_written(sample, item, why):
    with pytest.raises(apply_review.ReviewError, match=why):
        apply_review.apply(sample, _results(**{"Alpha Gambit": item}), "2026-12-03")


def test_a_borrowed_entry_has_no_paragraph_part_and_a_family_without_text_is_refused(sample):
    with pytest.raises(apply_review.ReviewError, match="no paragraph"):
        apply_review.apply(sample, _results(**{"Parent Gambit Accepted": {"part": "paragraph", "verdict": "approve", "revision": 103}}), "d")
    with pytest.raises(apply_review.ReviewError, match="no such family"):
        apply_review.apply(sample, _results(**{"Epsilon System": {"part": "entry", "verdict": "approve", "revision": 1}}), "d")


def test_open3_results_still_apply_to_the_short_texts(sample):
    res = {"kind": "open3-review", "version": 1, "results": {"Alpha Gambit": {"verdict": "reject", "revision": 100}}}
    out, _ = apply_review.apply(sample, res, "2026-12-03")
    assert out["entries"]["Alpha Gambit"]["approved"] is False and out["entries"]["Alpha Gambit"]["paragraph"]["approved"] is False


def test_the_page_lists_every_paragraph_and_new_entry(sample):
    html = review_page.page(sample)
    assert html.count('data-part="paragraph"') == 3 and html.count('data-part="entry"') == 2
    assert "0 of 5 reviewed" in html and '"kind": "open5-review"' in html
    assert "<mark> It has a longer paragraph.</mark>" in html          # the words the paragraph adds
    assert "The same text as the approved short text" in html          # Gamma Game's paragraph is its short text
    assert "From Wikipedia&#x27;s article on the Parent Gambit" in html and "Epsilon System" in html


def test_the_page_from_the_shipped_bundle():
    import zugzwang.config as C
    bundle = json.loads(C.OPENING_DESCRIPTIONS.read_text(encoding="utf-8"))
    html = review_page.page(bundle)
    assert html.count('data-part="paragraph"') == 79 and html.count('data-part="entry"') == 16

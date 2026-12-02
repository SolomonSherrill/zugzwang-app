"""OPEN-5 C (DESIGN.md "OPEN-5"): the lead paragraphs and the 44's borrowed texts in the descriptions' bundle, unapproved until
the owner reviewed them; OPEN-6 B (DESIGN.md "OPEN-6"): his approval of all 95 as fetched, no edits, 2026-12-01, applied."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from zugzwang import config as C
from zugzwang.core import opening_descriptions as od

ROOT = Path(__file__).resolve().parents[1]


def _tool():
    spec = importlib.util.spec_from_file_location("open5_fetch", ROOT / "tools" / "open5" / "fetch_paragraphs.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


T = _tool()


def _bundle() -> dict:
    return json.loads(C.OPENING_DESCRIPTIONS.read_text(encoding="utf-8"))


def test_every_short_text_has_its_paragraph_from_the_same_revision_approved():
    entries = [e for e in _bundle()["entries"].values() if e.get("sentences")]
    assert len(entries) == 79
    for e in entries:
        p = e["paragraph"]
        assert p["revision"] == e["revision"] and p["revisionUrl"] == e["revisionUrl"], e["family"]
        # OPEN-6 B: approved as fetched, no edits (owner, 2026-12-01)
        assert p["approved"] is True and p["adapted"] is False, e["family"]
        assert p["review"] == {"verdict": "approve", "date": "2026-12-01"}, e["family"]
        assert p["text"] == p["original"] and p["trimmed"] is True
        # the paragraph holds the approved short text whole, from its start
        assert p["original"].startswith(e["original"]), e["family"]
        assert p["original"][-1] in ".!?\"\u201d)", e["family"]


def test_the_44_parents_and_sections_approved_the_rest_none():
    b = _bundle()
    parents = {f: e for f, e in b["entries"].items() if e.get("kind") == "parent"}
    sections = {f: e for f, e in b["entries"].items() if e.get("kind") == "section"}
    assert len(parents) == 11 and len(sections) == 5 and len(b["none"]) == 28
    for f, e in parents.items():
        pe = b["entries"][e["parent"]]
        assert f == f"{e['parent']} Accepted" or f == f"{e['parent']} Declined"
        assert e["original"] == pe["paragraph"]["original"] and e["revision"] == pe["revision"]
        assert e["label"] == f"From Wikipedia's article on {T.the(pe['title'])}"
    for f, e in sections.items():
        assert e["section"] and e["sectionAnchor"] and e["label"].startswith("From Wikipedia's article on ")
    for e in list(parents.values()) + list(sections.values()):
        assert e["sentences"] is None and "paragraph" not in e
        # OPEN-6 B: approved as fetched, no edits (owner, 2026-12-01)
        assert e["approved"] is True and e["adapted"] is False and e["text"] == e["original"], e["family"]
        assert e["review"] == {"verdict": "approve", "date": "2026-12-01"}, e["family"]
    assert b["entries"]["Danish Gambit Accepted"]["label"] == "From Wikipedia's article on the Danish Gambit"


def test_after_the_owners_review_every_entry_shows_its_paragraph():
    """OPEN-6 B: the loader shows all 95: the 79 as their lead paragraph, the 16 borrowed texts with their labels; the 28
    families without an entry show nothing."""
    got = od.approved(C.OPENING_DESCRIPTIONS)
    b = _bundle()
    assert set(got) == set(b["entries"]) and len(got) == 95
    for f, s in got.items():
        e = b["entries"][f]
        if e.get("sentences"):
            assert s["text"] == e["paragraph"]["original"] and s["what"] == "paragraph" and s["credit"] == "From Wikipedia"
        else:
            assert s["text"] == e["original"] and s["borrowed"] in ("parent", "section") and s["credit"] == e["label"]
    assert not set(got) & set(b["none"])


def test_label_takes_the_but_not_before_a_persons_name():
    assert T.the("Danish Gambit") == "the Danish Gambit"
    assert T.the("King's Gambit") == "the King's Gambit"
    assert T.the("Alekhine's Defence") == "Alekhine's Defence"


def test_paragraphs_join_a_move_list_into_its_paragraph():
    F = T.F
    text = "The X is an opening that begins with the moves:\n\x011. e4 e5\nWhite plays on. It works.\nA second paragraph."
    assert F.paragraphs(text) == ["The X is an opening that begins with the moves: 1. e4 e5.", "White plays on. It works.",
                                  "A second paragraph."]
    # sentences() is unchanged: the paragraphs' sentences in order
    assert F.sentences(text) == ["The X is an opening that begins with the moves: 1. e4 e5.", "White plays on.", "It works.",
                                 "A second paragraph."]


# -- the loader (OPEN-5 D): which text shows, and its credit --

def _e(fam: str, **kw) -> dict:
    url = "https://en.wikipedia.org/w/index.php?title=X&oldid=5"
    e = {"family": fam, "title": "X", "revisionUrl": url, "original": "Short.", "text": "Short.", "approved": True,
         "adapted": False, "sentences": 1,
         "paragraph": {"text": "Short. And more.", "original": "Short. And more.", "revisionUrl": url, "approved": False,
                       "adapted": False}}
    e.update(kw)
    return e


_n = [0]


def _loaded(tmp_path: Path, entries: dict) -> dict:
    _n[0] += 1
    p = tmp_path / f"d{_n[0]}.json"  # a fresh file each time: nothing rests on the cache noticing a rewrite
    p.write_text(json.dumps({"version": 2, "entries": entries, "none": {}}), encoding="utf-8")
    return od.approved(p)


def test_the_approved_short_text_shows_until_the_paragraph_is_approved(tmp_path):
    got = _loaded(tmp_path, {"A": _e("A")})["A"]
    assert (got["text"], got["what"], got["credit"], got["borrowed"]) == ("Short.", "short", "From Wikipedia", None)


def test_an_approved_paragraph_shows_in_its_place(tmp_path):
    e = _e("A")
    e["paragraph"]["approved"] = True
    got = _loaded(tmp_path, {"A": e})["A"]
    assert (got["text"], got["what"], got["credit"]) == ("Short. And more.", "paragraph", "From Wikipedia")
    e["paragraph"].update(text="Edited.", adapted=True)
    got = _loaded(tmp_path, {"A": e})["A"]
    assert (got["text"], got["credit"], got["adapted"]) == ("Edited.", "Adapted from Wikipedia", True)
    # an approved paragraph shows even where the short text was rejected
    e["approved"] = False
    assert _loaded(tmp_path, {"A": e})["A"]["text"] == "Edited."


def test_a_borrowed_entry_is_credited_to_its_article(tmp_path):
    lab = "From Wikipedia's article on the Danish Gambit"
    par = _e("DA", kind="parent", label=lab, sentences=None, approved=False)
    del par["paragraph"]
    assert _loaded(tmp_path, {"DA": par}) == {}          # not approved: nothing
    par["approved"] = True
    got = _loaded(tmp_path, {"DA": par})["DA"]
    assert (got["credit"], got["borrowed"], got["what"]) == (lab, "parent", "paragraph")
    par.update(adapted=True, text="Edited.")
    assert _loaded(tmp_path, {"DA": par})["DA"]["credit"] == "Adapted from Wikipedia's article on the Danish Gambit"
    sec = _e("VG", kind="section", label="From Wikipedia's article on the Vienna Game", sentences=None,
             sectionAnchor="Vienna Gambit: 2...Nc6 3.f4 exf4")
    del sec["paragraph"]
    got = _loaded(tmp_path, {"VG": sec})["VG"]
    assert got["url"].endswith("&oldid=5#Vienna_Gambit:_2...Nc6_3.f4_exf4") and got["borrowed"] == "section"

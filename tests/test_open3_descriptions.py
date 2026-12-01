"""OPEN-3 (DESIGN.md "OPEN-3"): the opening descriptions' bundle, its fetch tool's rules, and the loader that shows only
approved entries."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from zugzwang import config as C
from zugzwang.core import opening_descriptions as od
from zugzwang.core.openings import build_family_index

ROOT = Path(__file__).resolve().parents[1]


def _tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "open3" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


fetch = _tool("fetch_descriptions")


def _bundle() -> dict:
    return json.loads(C.OPENING_DESCRIPTIONS.read_text(encoding="utf-8"))


# -- the bundle --

def test_bundle_covers_every_family_once():
    b = _bundle()
    fams = {f.name for f in build_family_index(None, C.OPENINGS_ECO_DIR)}
    assert b["families"] == len(fams)
    assert set(b["entries"]) | set(b["none"]) == fams
    assert not set(b["entries"]) & set(b["none"])
    assert all(why for why in b["none"].values())


def test_bundle_entries_are_credited_to_a_revision():
    for fam, e in _bundle()["entries"].items():
        assert e["family"] == fam
        assert e["licence"] == "CC BY-SA 4.0"
        assert e["trimmed"] is True
        assert isinstance(e["revision"], int) and e["revision"] > 0
        assert e["revisionUrl"].startswith("https://en.wikipedia.org/w/index.php?title=")
        assert e["revisionUrl"].endswith(f"&oldid={e['revision']}")
        assert e["url"].startswith("https://en.wikipedia.org/wiki/")
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["taken"])
        assert e["text"].strip() and e["original"].strip()
        # an entry is adapted exactly when its text is not the trimmed original
        assert e["adapted"] == (e["text"] != e["original"])
        assert e["approved"] in (True, False)


def test_fetched_text_is_trimmed():
    for e in _bundle()["entries"].values():
        assert not re.search(r"\[\d+\]|\[citation needed\]|pronounc|pronunc|IPA|\(\s*\)", e["original"]), e["family"]
        assert e["original"][-1] in ".!?\"\u201d)", e["family"]


# -- the loader: only approved entries leave it --

def _write(tmp_path: Path, entries: dict) -> Path:
    p = tmp_path / "descriptions.json"
    p.write_text(json.dumps({"version": 1, "entries": entries, "none": {}}), encoding="utf-8")
    return p


def _entry(fam: str, **kw) -> dict:
    base = {"family": fam, "title": fam, "text": f"The {fam} is a chess opening.", "original": f"The {fam} is a chess opening.",
            "revision": 1, "revisionUrl": f"https://en.wikipedia.org/w/index.php?title=X&oldid=1", "adapted": False,
            "approved": False}
    return {**base, **kw}


def test_unapproved_entries_show_nothing(tmp_path):
    p = _write(tmp_path, {"A": _entry("A"), "B": _entry("B", approved=None), "C": _entry("C", approved="true")})
    assert od.approved(p) == {}


def test_approved_entry_shows_with_its_credit(tmp_path):
    p = _write(tmp_path, {"A": _entry("A", approved=True), "B": _entry("B")})
    got = od.approved(p)
    assert list(got) == ["A"]
    assert got["A"]["credit"] == "From Wikipedia"
    assert got["A"]["url"].endswith("oldid=1")
    assert got["A"]["text"] == "The A is a chess opening."


def test_edited_entry_is_adapted(tmp_path):
    p = _write(tmp_path, {"A": _entry("A", approved=True, adapted=True, text="An opening, edited.")})
    got = od.approved(p)["A"]
    assert got["credit"] == "Adapted from Wikipedia"
    assert got["text"] == "An opening, edited."


def test_approved_entry_without_a_revision_link_is_not_shown(tmp_path):
    p = _write(tmp_path, {"A": _entry("A", approved=True, revisionUrl="https://en.wikipedia.org/wiki/X")})
    assert od.approved(p) == {}


def test_missing_bundle_shows_nothing(tmp_path):
    assert od.approved(tmp_path / "none.json") == {}


# -- the sidecar: approved entries only, and the family the board is at or inside --

def _server():
    import importlib
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "sidecar"))
    sidecar = importlib.import_module("main")
    return object.__new__(sidecar.Server)


def test_rpc_sends_approved_entries_only(monkeypatch, tmp_path):
    p = _write(tmp_path, {"A": _entry("A", approved=True), "B": _entry("B")})
    monkeypatch.setattr(C, "OPENING_DESCRIPTIONS", p)
    out = _server().rpc_opening_descriptions()
    assert list(out["entries"]) == ["A"] and out["licence"] == "CC BY-SA 4.0"


def test_rpc_family_at_walks_back_to_the_last_named_position():
    import chess
    from zugzwang.core.openings import OpeningsBook
    s = _server()
    s._openings = OpeningsBook(None)
    b = chess.Board()
    fens = [b.fen()]
    for san in ["e4", "d5", "exd5", "Qxd5", "Nc3"]:
        b.push_san(san)
        fens.append(b.fen())
    # the board's position first, then each one before it
    got = s.rpc_opening_family_at(list(reversed(fens)))["opening"]
    assert got is not None and got["family"] == "Scandinavian Defense"
    assert s.rpc_opening_family_at([chess.Board().fen()])["opening"] is None


# -- the fetch tool's rules --

def test_sentences_never_split_at_a_move_number():
    s = fetch.sentences("The Scotch Game begins with the moves: 1. e4 e5 2. Nf3 Nc6 3. d4. White strikes early.")
    assert s == ["The Scotch Game begins with the moves: 1. e4 e5 2. Nf3 Nc6 3. d4.", "White strikes early."]


def test_sentences_end_a_move_list_and_join_lower_case():
    text = "It begins with the moves:\n\x011. e4 c6\nBlack prepares ...d5."
    assert fetch.sentences(text) == ["It begins with the moves: 1. e4 c6.", "Black prepares ...d5."]
    text = "A common sequence is:\n\x011. d4 Nf6 2. c4 e6 3. g3\nalthough others transpose."
    assert fetch.sentences(text) == ["A common sequence is: 1. d4 Nf6 2. c4 e6 3. g3 although others transpose."]


def test_trim_drops_pronunciations_codes_and_citations():
    t, dropped = fetch.trim("The Pirc Defence (PEERTS) is an opening (ECO B07)[1] played (Dutch pronunciation: ) often.")
    assert t == "The Pirc Defence is an opening played often."
    assert len(dropped) == 3
    t, _ = fetch.trim("The Ruy Lopez (also called the Spanish Game) is an opening.")
    assert t == "The Ruy Lopez (also called the Spanish Game) is an opening."
    # an abbreviation, a word, and words holding "ipa" or "lit." are descriptions, kept
    for keep in ("(QGA)", "(QID)", "(c-pawn)", "(GMs)", "(IM)", "(principal line)", "(a split.)"):
        t, dropped = fetch.trim(f"An opening {keep} here.")
        assert keep in t and not dropped, keep


def test_take_keeps_two_sentences_only_when_short():
    assert fetch.take("A short one. Another short one. A third.")[1] == 2
    assert fetch.take("A short one. " + "Long " * 80 + "end.")[1] == 1


@pytest.mark.parametrize("family,r,lead,ok", [
    ("Slav Defense", {"title": "Slav Defense"}, "", True),
    ("Sodium Attack", {"title": "Durkin Opening", "redirectedFrom": "Sodium Attack"}, "also known as the Sodium Attack", True),
    ("Borg Defense", {"title": "King's Pawn Game", "redirectedFrom": "Borg Defense"}, "any opening starting 1.e4", False),
    ("Czech Defense", {"title": "Pirc Defence", "fragment": "Czech Defence"}, "the Czech Defense is a line", False),
    ("King's Gambit Accepted", {"title": "King's Gambit", "fragment": "King's Gambit Accepted"}, "If Black accepts", False),
    ("Three Knights Opening", {"title": "Three Knights Game"}, "", True),
])
def test_same_subject(family, r, lead, ok):
    assert (fetch.same_subject(family, r, lead) is not None) == ok


def test_the_owners_approval_of_2026_12_01_is_applied():
    """OPEN-5 B (DESIGN.md "OPEN-5"): the owner approved all 79 short texts as fetched, no edits, on 2026-12-01; each shows,
    credited "From Wikipedia", with its revision link."""
    b = _bundle()
    entries = [e for e in b["entries"].values() if e.get("sentences")]  # the short texts OPEN-3 fetched
    assert len(entries) == 79
    for e in entries:
        assert e["approved"] is True and e["adapted"] is False and e["text"] == e["original"], e["family"]
        assert e["review"] == {"verdict": "approve", "date": "2026-12-01"}, e["family"]
    got = od.approved(C.OPENING_DESCRIPTIONS)
    assert len(got) >= 79
    assert all(got[e["family"]]["credit"] == "From Wikipedia" for e in entries)

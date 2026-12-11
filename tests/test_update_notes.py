"""UPDATE-1 U16: the update's offer shows what is new: latest.json's notes are packaging/whats_new.md's bullets, one per line."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("make_latest_json", ROOT / "packaging" / "make_latest_json.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def test_the_notes_are_whats_new_bullets_one_per_line():
    text = "<!-- a comment\n- not this -->\n- First thing. More.\n\n- Second thing.\nnot a bullet\n"
    assert M.whats_new_lines(text) == "First thing. More.\nSecond thing."


def test_the_shipped_whats_new_gives_notes():
    notes = M._default_notes()
    assert notes and "<!--" not in notes and not notes.startswith("- ")

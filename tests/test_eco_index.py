"""POLISH-1 D: the ECO index (zugzwang/assets/openings/eco/index.json) is what tools/eco_index.py writes from the TSVs,
and the table read through it is the table the replay builds, entry for entry."""
import json
import subprocess
import sys
from pathlib import Path

import zugzwang.config as C
from zugzwang.core import openings

ROOT = Path(__file__).resolve().parents[1]


def test_the_committed_index_is_current():
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "eco_index.py"), "--check"], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


def test_the_index_gives_the_replay_s_table():
    openings._ECO_MEMO.clear()
    fast_map, fast_entries = openings._load_eco(C.OPENINGS_ECO_DIR)
    slow_map, slow_entries = openings._load_eco(C.OPENINGS_ECO_DIR, use_index=False)
    assert len(slow_map) > 3000 and len(slow_entries) > 3000
    assert fast_map == slow_map
    assert fast_entries == slow_entries


def test_a_stale_index_is_not_used(tmp_path):
    for p in C.OPENINGS_ECO_DIR.glob("*.tsv"):
        (tmp_path / p.name).write_bytes(p.read_bytes())
    idx = json.loads((C.OPENINGS_ECO_DIR / openings.ECO_INDEX_NAME).read_text())
    # an index for other TSVs, with every position wrong: ignored, the rows replayed
    idx["sha256"] = "0" * 64
    idx["files"] = {k: ["8/8/8/8/8/8/8/8 w - - 0 1"] * len(v) for k, v in idx["files"].items()}
    (tmp_path / openings.ECO_INDEX_NAME).write_text(json.dumps(idx))
    openings._ECO_MEMO.clear()
    got, _ = openings._load_eco(tmp_path)
    want, _ = openings._load_eco(C.OPENINGS_ECO_DIR, use_index=False)
    assert got == want


def test_one_parse_per_process():
    openings._ECO_MEMO.clear()
    a = openings.OpeningsBook(book_path=Path("/nonexistent"))
    assert len(openings._ECO_MEMO) == 1
    b = openings.OpeningsBook(book_path=Path("/nonexistent"))
    assert a.entries() == b.entries() and a.entries() is not b.entries()


def test_a_windows_checkout_gives_the_same_key(tmp_path):
    """OPEN-5 G: git's autocrlf writes the TSVs with CRLF on Windows; the index's key reads them as LF."""
    import shutil
    from zugzwang import config as C
    from zugzwang.core.openings import eco_digest
    lf = tmp_path / "lf"
    crlf = tmp_path / "crlf"
    shutil.copytree(C.OPENINGS_ECO_DIR, lf)
    shutil.copytree(C.OPENINGS_ECO_DIR, crlf)
    for p in crlf.glob("*.tsv"):
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert eco_digest(lf) == eco_digest(crlf) == eco_digest(C.OPENINGS_ECO_DIR)

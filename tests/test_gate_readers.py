"""OPEN-6 F (DESIGN.md "OPEN-6" F2): the light gate runs the tests that read a changed document. tools/gate.sh's readers()
names the test files that read a path: by its path or file name in quotes, by a folder above it that a test lists (OPEN-5's
miss: test_public_scan.py lists review/ with (ROOT / "review").glob("**/*.md"), so a new report broke main's suite while
its branch got the light gate), or, for a top-level file, by a pattern a test globs. Run on a small tree, with bash."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

GATE = Path(__file__).resolve().parents[1] / "tools" / "gate.sh"
# tools/gate.sh is the Mac's gate (bash and git); on Windows "bash" is WSL's or Git's, without the POSIX PATH it is given here
# (0.1.0-beta.23's Windows CI failed here: OPEN-6 H)
pytestmark = pytest.mark.skipif(sys.platform == "win32" or not GATE.exists() or shutil.which("bash") is None,
                                reason="tools/gate.sh runs on the Mac; no tools/gate.sh, no bash, or Windows")

SCRIPT = r'''
ROOT=$1; shift
eval "$(for f in test_files readers is_doc; do awk -v f="$f() {" 'index($0, f) == 1, /^}/' "$GATE"; done)"
for p in "$@"; do printf '%s:' "$p"; readers "$p" | tr '
' ' '; is_doc "$p" && echo " doc" || echo " app"; done
'''


def readers(root: Path, *paths: str) -> dict[str, tuple[list[str], bool]]:
    out = subprocess.run(["bash", "-c", SCRIPT, "x", str(root), *paths], capture_output=True, text=True, check=True,
                         env={"GATE": str(GATE), "PATH": "/usr/bin:/bin:/usr/local/bin"}).stdout
    got = {}
    for line in out.splitlines():
        p, rest = line.split(":", 1)
        *files, kind = rest.split()
        got[p] = (files, kind == "doc")
    return got


def test_the_readers_of_a_document_by_path_name_folder_and_pattern(tmp_path):
    t = tmp_path / "tests"
    t.mkdir()
    (tmp_path / "README.md").write_text("on disk: an unquoted *.md would expand to this name\n")
    (t / "test_scan.py").write_text('docs = list(ROOT.glob("*.md")) + list((ROOT / "review").glob("**/*.md"))\n')
    (t / "test_plan.py").write_text('text = (ROOT / "review" / "FIXPLAN.md").read_text()\n')
    (t / "test_other.py").write_text('# cites review/reports/OPEN-5.md and DESIGN.md in a comment only\nx = "review"\n')
    d = tmp_path / "desktop" / "src" / "lib"
    d.mkdir(parents=True)
    (d / "a.test.ts").write_text("const doc = readFileSync(resolve(repo, 'review/ui/notes.md'))\nconst screen = 'review'\n")
    got = readers(tmp_path, "review/reports/NEW.md", "review/FIXPLAN.md", "DESIGN.md", "review/ui/notes.md",
                  "design/logo/README.md", "zugzwang/core/x.py", "README.md")
    # a new report: read by the test that lists review/ (the miss), not by a test that only says "review"
    assert got["review/reports/NEW.md"] == (["tests/test_scan.py"], True)
    assert got["review/FIXPLAN.md"] == (["tests/test_plan.py", "tests/test_scan.py"], True)
    # a top-level document: the test that globs "*.md" at the top; a comment citing it is no read
    # DESIGN.md is not on disk (a deleted document): the pattern still matches it (checker F: "*.md" must stay a pattern)
    assert got["DESIGN.md"] == (["tests/test_scan.py"], True)
    assert got["README.md"] == (["tests/test_scan.py"], True)
    assert got["review/ui/notes.md"] == (["desktop/src/lib/a.test.ts", "tests/test_scan.py"], True)
    assert got["design/logo/README.md"] == ([], True)
    assert got["zugzwang/core/x.py"][1] is False

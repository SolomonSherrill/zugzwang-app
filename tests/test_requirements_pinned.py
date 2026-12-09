"""LEVEL-1 D4 (FIXPLAN LV1-PINS): every Python requirement pinned, to the version the gates run.

FIX-2 (2026-12-06): python-chess 2.0.0 came out the day of a release, the Windows build installed it from `chess>=`, and it broke
the sidecar (2.0.0 drops `chess.STATUS_EMPTY`). Every line of every requirements file must name one version: `name==version`
(an environment marker allowed), or a wheel by URL with its sha256. And where the package is installed here, the installed
version is the pinned one, so the gate fails when the venv and the files drift apart.
"""
from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted(ROOT.glob("requirements*.txt"))
PINNED = re.compile(r"^([A-Za-z0-9_.\-\[\]]+)==([A-Za-z0-9_.+\-]+)\s*(;.*)?$")
URL = re.compile(r"^([A-Za-z0-9_.\-]+)\s*@\s*https://\S+/[A-Za-z0-9_]+-([0-9][A-Za-z0-9_.]*)-\S+\.whl#sha256=[0-9a-f]{64}\s*(;.*)?$")


def requirement_lines() -> list[tuple[str, str]]:
    out = []
    for f in FILES:
        for line in f.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                out.append((f.name, s))
    return out


def test_there_are_requirements_files():
    assert {f.name for f in FILES} >= {"requirements.txt", "requirements-dev.txt"}


@pytest.mark.parametrize("where,line", requirement_lines())
def test_every_requirement_is_pinned(where, line):
    assert PINNED.match(line) or URL.match(line), f"{where}: not pinned to one version: {line!r}"


def _installed(name: str) -> str | None:
    try:
        return metadata.version(name.split("[")[0])
    except metadata.PackageNotFoundError:
        return None


@pytest.mark.parametrize("where,line", requirement_lines())
def test_the_pin_is_what_this_venv_runs(where, line):
    m = PINNED.match(line) or URL.match(line)
    if not m:
        pytest.skip("not pinned (the test above fails)")
    name, version, marker = m.group(1), m.group(2), m.group(3)
    if marker:
        from packaging.markers import Marker
        if not Marker(marker.lstrip(";").strip()).evaluate():
            pytest.skip(f"for another platform: {marker}")
    got = _installed(name)
    if got is None:
        pytest.skip(f"{name} is not installed here")
    assert got == version, f"{where}: {name} pinned to {version}, this venv runs {got}"

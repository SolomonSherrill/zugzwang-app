"""WEB-1c C6 (WEB.md V10): the gate's render check. tools/web1c/render_verdict.mjs judges the render sweeps (tools/web1c/render.mjs) at
the views asked: sideways scroll, overlapping text, cut text, targets under 44 px and anything under the bottom bar fail, as do a sweep
error, a missing sweep and a sweep with no shot; other views are not judged. ACC-FIX C5: a graph or move strip clipped in the phone Review fails too, and at the phone heights (WxH
views, B4's) a shot is judged on sideways, overlapping, under the bar and clipped, its cut and small counts printed. tools/gate.sh runs it alone after vitest. The libraries
it imports are made up (renamed public games and the 1852 Evergreen game: tools/web1c/library.py), never anyone's own."""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERDICT = ROOT / "tools" / "web1c" / "render_verdict.mjs"
LIBS = ROOT / "review" / "scratch" / "web1c" / "libraries"
need_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def _shot(state="home", view="390", engine="chromium", **counts):
    base = {"overlaps": 0, "cut": 0, "small": 0, "underBar": 0, "clipped": 0}
    base.update(counts)
    return {"state": state, "view": view, "engine": engine, "pageOverflowX": counts.pop("ovx", 0), "contentOverflowX": 0,
            "counts": base, "overlaps": [], "cut": [], "small": [{"name": "x", "wh": [30, 30]}] if base["small"] else [], "underBar": [],
            "clipped": [{"name": ".scrub", "box": [0, 0, 300, 64], "visibleH": 40}] if base["clipped"] else []}


def _verdict(tmp_path, *sweeps, views="360,390"):
    files = []
    for i, s in enumerate(sweeps):
        f = tmp_path / f"r{i}.json"
        if s is not None:
            f.write_text(json.dumps(s))
        files.append(str(f))
    r = subprocess.run(["node", str(VERDICT), "--views", views, *files], capture_output=True, text=True)
    return r.returncode, r.stdout


@need_node
def test_clean_sweeps_pass_and_the_summary_counts_them(tmp_path):
    rc, out = _verdict(tmp_path, {"shots": [_shot(), _shot(view="360"), _shot(view="768", small=40)], "errors": []},
                       {"shots": [_shot(engine="webkit")], "errors": []})
    assert rc == 0, out
    first = out.splitlines()[0]
    assert first.startswith("3 shots (chromium 2, webkit 1), 1 screens at 360 and 390: ")
    assert ("sideways 0, overlapping 0, cut 0, small 0, under the bar 0, clipped 0; at the phone heights, not judged: cut 0, small 0; "
            "0 sweep errors") in first


@need_node
@pytest.mark.parametrize("bad", [{"ovx": 12}, {"overlaps": 1}, {"cut": 2}, {"small": 1}, {"underBar": 1}, {"clipped": 1}])
def test_each_of_the_six_checks_fails_at_a_phone_view(tmp_path, bad):
    rc, out = _verdict(tmp_path, {"shots": [_shot(), _shot(state="games", view="360", **bad)], "errors": []})
    assert rc == 1
    assert any(l.startswith("FAIL chromium games 360: ") for l in out.splitlines()), out


@need_node
@pytest.mark.parametrize("bad", [{"ovx": 12}, {"overlaps": 1}, {"underBar": 1}, {"clipped": 1}])
def test_acc_fix_c5_the_phone_heights_are_judged_on_sideways_overlap_the_bar_and_clipped(tmp_path, bad):
    rc, out = _verdict(tmp_path, {"shots": [_shot(), _shot(state="review-h-move", view="375x553", **bad)], "errors": []})
    assert rc == 1
    assert any(l.startswith("FAIL chromium review-h-move 375x553: ") for l in out.splitlines()), out


@need_node
def test_acc_fix_c5_cut_and_small_at_the_phone_heights_are_printed_not_judged(tmp_path):
    rc, out = _verdict(tmp_path, {"shots": [_shot(), _shot(state="review-h-move", view="375x553", cut=2, small=3)], "errors": []})
    assert rc == 0, out
    assert "at the phone heights, not judged: cut 2, small 3" in out.splitlines()[0]


def test_acc_fix_c5_the_sweep_holds_b4s_heights_and_the_clipped_check():
    render = (ROOT / "tools" / "web1c" / "render.mjs").read_text()
    for wh in ("320x460", "360x640", "390x664", "390x844", "412x915", "430x932", "640x360", "844x390"):
        assert f"'{wh}'" in render, wh
    assert "review-heights" in render and "clipped" in render


@need_node
def test_a_sweep_error_a_missing_sweep_or_no_shot_fails(tmp_path):
    assert _verdict(tmp_path, {"shots": [_shot()], "errors": ["home: timeout"]})[0] == 1
    assert _verdict(tmp_path, {"shots": [_shot()], "errors": []}, None)[0] == 1
    assert _verdict(tmp_path, {"shots": [_shot(view="768")], "errors": []})[0] == 1


def test_the_gate_runs_it_alone_after_vitest_unless_no_site_source_changed():
    gate = (ROOT / "tools" / "gate.sh").read_text()
    assert 'ALL="python smoke vitest check cargo scan rpcmap server e2e play render reads"' in gate
    assert 'ALL_LAST="vitest reads render"' in gate
    assert "grep -E '^(desktop/|zugzwang/|sidecar/|tools/web|tools/realfix/|review/scratch/web1c/libraries/)'" in gate
    # REAL-FIX C4: the decimals test page runs on the same build, its failures fail render
    assert "node tools/realfix/phone_check.mjs --root desktop/web/public" in gate
    assert "--views 360,390" in gate and "render_verdict.mjs --views 360,390" in gate


@pytest.mark.skipif(not LIBS.exists(), reason="review/ is not in the public tree")
def test_the_libraries_are_made_up():
    for name in ("library.db", "library-noreviews.db"):
        c = sqlite3.connect(f"file:{LIBS / name}?mode=ro", uri=True)
        rows = c.execute("select pgn, external_id from games").fetchall()
        c.close()
        assert len(rows) == 7, name
        for pgn, ext in rows:
            assert ext is None and "lichess.org" not in pgn and "chess.com" not in pgn.lower()
            players = set(re.findall(r'\[(?:White|Black) "([^"]*)"\]', pgn))
            assert players <= {"Avery", "Blake", "bob", "alice"}, players

"""ANALYSIS-2 B7 (ANALYSIS-1 gap 5): "Your games" is indexed in the background after a sync or an analysis, so the explorer's
panel opens at once (it says so while one is built)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _main():
    spec = importlib.util.spec_from_file_location("sidecar_main_b7", ROOT / "sidecar" / "main.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["sidecar_main_b7"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_a_sync_indexes_your_games_in_the_background(tmp_path, monkeypatch):
    m = _main()
    s = object.__new__(m.Server)
    s._db_path = tmp_path / "z.db"
    started = []
    monkeypatch.setattr(m.Server, "_explorer_games_start", lambda self: started.append(True))
    monkeypatch.setattr(m.Server, "_start_coach_refill", lambda self: None)
    monkeypatch.setattr(m.Server, "_start_brilliant_backfill", lambda self: None)
    s._after_sync()
    assert started == [True]


def test_no_database_no_index(monkeypatch):
    m = _main()
    s = object.__new__(m.Server)
    s._db_path = None
    started = []
    monkeypatch.setattr(m.Server, "_explorer_games_start", lambda self: started.append(True))
    s._explorer_games_refresh()
    assert started == []

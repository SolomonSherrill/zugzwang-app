"""COACH-3 C: Maia on in every build; where it cannot run; which model plays; the fallbacks to Stockfish."""
from __future__ import annotations

import platform
import sys

import pytest

from zugzwang import maia
from zugzwang.maia import choice, models


def test_the_switch_is_on_in_every_build(monkeypatch):
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    assert maia.ENABLED is True and maia.enabled() is True
    monkeypatch.setenv("ZUGZWANG_MAIA", "0")              # the off path is still reachable for its test
    assert maia.enabled() is False


def _mac(monkeypatch, machine: str, version: str):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform, "machine", lambda: machine)
    monkeypatch.setattr(platform, "mac_ver", lambda: (version, ("", "", ""), machine))


@pytest.mark.parametrize("machine,version,ok", [
    ("arm64", "13.6.1", False), ("arm64", "11.7", False), ("arm64", "14.0", True), ("arm64", "15.2", True),
    ("x86_64", "11.7", True), ("x86_64", "13.6", True),
])
def test_apple_silicon_before_macos_14_cannot_run_maia(monkeypatch, machine, version, ok):
    _mac(monkeypatch, machine, version)
    av = maia.availability()
    assert av["available"] is ok
    assert (av["reason"] is None) is ok
    if not ok:
        assert "macOS 14" in av["reason"]


def test_windows_runs_maia(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert maia.availability() == {"available": True, "reason": None}


def _installed(monkeypatch, ids):
    monkeypatch.setattr(models, "installed", lambda m: m.id in ids)


def test_which_model_plays(monkeypatch):
    _installed(monkeypatch, set())
    assert models.playing_id() is None
    _installed(monkeypatch, {"23m"})
    assert models.playing_id() == "23m"
    _installed(monkeypatch, {"79m"})
    assert models.playing_id() == "79m"
    _installed(monkeypatch, {"23m", "79m"})
    assert models.playing_id() == "79m"                # the larger, downloaded on purpose


def test_fallback_no_model(monkeypatch):
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    _installed(monkeypatch, set())
    c = choice.choose()
    assert c == {"engine": "stockfish", "model": None, "reason": choice.NOT_DOWNLOADED}


def test_fallback_failed_or_refused_download(monkeypatch):
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    _installed(monkeypatch, set())
    c = choice.choose(last_error="HTTP Error 404: Not Found")
    assert c["engine"] == "stockfish" and c["reason"].endswith("HTTP Error 404: Not Found")
    c = choice.choose(last_error="download cancelled")
    assert c["engine"] == "stockfish" and "download cancelled" in c["reason"]


def test_fallback_macos_13_on_apple_silicon_even_with_a_model(monkeypatch):
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    _mac(monkeypatch, "arm64", "13.6")
    _installed(monkeypatch, {"23m"})
    c = choice.choose()
    assert c["engine"] == "stockfish" and "macOS 14" in c["reason"]


def test_maia_when_installed(monkeypatch):
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    _installed(monkeypatch, {"23m"})
    assert choice.choose() == {"engine": "maia", "model": "23m", "reason": None}


def test_sidecar_status_and_download_on_macos_13_arm64(monkeypatch):
    import sidecar.main as sm
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    _mac(monkeypatch, "arm64", "13.6")
    s = object.__new__(sm.Server)
    st = s.rpc_maia_status()
    assert st["enabled"] is True and st["available"] is False and "macOS 14" in st["reason"]
    with pytest.raises(RuntimeError, match="macOS 14"):
        s.rpc_maia_download("23m")


def test_sidecar_status_says_which_model_plays(monkeypatch):
    import sidecar.main as sm
    monkeypatch.delenv("ZUGZWANG_MAIA", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    _installed(monkeypatch, {"23m", "79m"})
    s = object.__new__(sm.Server)
    st = s.rpc_maia_status()
    assert st["available"] is True and st["plays"] == "79m"

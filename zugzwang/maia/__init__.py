"""Maia-3 in Zugzwang (MAIA-1B, MAIA.md; on since COACH-3): a humanlike move model.

Maia-3 (CSSLab, University of Toronto; https://github.com/CSSLab/maia3) predicts the move a player of a given rating would
play. Zugzwang runs its forward pass in numpy (`net.py`) on weights converted to `.npz` (`tools/maia1/export.py`), loaded
without pickle; no PyTorch and no ONNX Runtime. `net.py` and `encode.py` are ports of Maia-3's code and are AGPL-3.0
(their headers); the rest of this package is Zugzwang's (GPL-3.0-or-later).

**The switch** (`enabled()`) is on in every build since COACH-3 (Spar and Play's Humanlike opponent use it). The environment
can still turn it off (`ZUGZWANG_MAIA=0`: a test of the off path); with it off, the sidecar's `maia_*` methods answer that
Maia is off and import nothing else from this package, and numpy is never imported.

**Where it runs** (`availability()`, COACH-3 C; MAIA-1B decided item 4, the owner's ruling "Before OPEN-6"): on a Mac with
Apple silicon numpy's wheel needs macOS 14 (Accelerate), so before 14 Maia is unavailable there and Spar and Humanlike
play Stockfish instead; Intel Macs and Windows run it on every version the app supports.

No telemetry: nothing about Maia's use is sent anywhere. Maia never runs on the Friends server (the AGPL's network clause).
"""
from __future__ import annotations

import os
import platform
import sys

#: COACH-3 C: on in every build.
ENABLED = True

#: Apple silicon needs this macOS (numpy's Accelerate wheel, MAIA-1B decided item 4).
MACOS_ARM64_MIN = (14, 0)


def enabled() -> bool:
    v = os.environ.get("ZUGZWANG_MAIA")
    if v == "0":
        return False
    return ENABLED or v == "1"


def _macos_version() -> tuple[int, ...] | None:
    if sys.platform != "darwin":
        return None
    ver = platform.mac_ver()[0]
    try:
        return tuple(int(p) for p in ver.split(".")) if ver else None
    except ValueError:
        return None


def availability() -> dict:
    """{"available": bool, "reason": str | None}: whether Maia can run on this machine (the switch aside)."""
    if sys.platform == "darwin" and platform.machine() == "arm64":
        v = _macos_version()
        if v is not None and v[:2] < MACOS_ARM64_MIN:
            return {"available": False,
                    "reason": "The humanlike model needs macOS 14 or later on a Mac with Apple silicon."}
    return {"available": True, "reason": None}

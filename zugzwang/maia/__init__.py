"""Maia-3 in Zugzwang (MAIA-1B, MAIA.md): a humanlike move model, behind a switch, off.

Maia-3 (CSSLab, University of Toronto; https://github.com/CSSLab/maia3) predicts the move a player of a given rating would
play. Zugzwang runs its forward pass in numpy (`net.py`) on weights converted to `.npz` (`tools/maia1/export.py`), loaded
without pickle; no PyTorch and no ONNX Runtime. `net.py` and `encode.py` are ports of Maia-3's code and are AGPL-3.0
(their headers); the rest of this package is Zugzwang's (GPL-3.0-or-later).

**The switch** (`enabled()`) is off: nothing in the app uses Maia yet (COACH-3 will). With it off, the sidecar's `maia_*`
methods answer that Maia is off and import nothing else from this package, and numpy is never imported. It is on only when
`ENABLED` is set here or the environment has `ZUGZWANG_MAIA=1` (the tests, the CI's frozen check, the tools).

No telemetry: nothing about Maia's use is sent anywhere. Maia never runs on the Friends server (the AGPL's network clause).
"""
from __future__ import annotations

import os

#: MAIA-1B D: off until a feature uses Maia (COACH-3).
ENABLED = False


def enabled() -> bool:
    return ENABLED or os.environ.get("ZUGZWANG_MAIA") == "1"

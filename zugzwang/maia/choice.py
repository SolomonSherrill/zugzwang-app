"""COACH-3 C: who plays when the user asked for Maia (Spar's coach, Play's Humanlike): Maia, or Stockfish and why.

The spec's fallbacks (COACH.md "COACH-3: the spec"): Maia not downloaded, its download refused or failed, or an Apple-silicon
Mac before macOS 14 → Stockfish with controlled randomness, said on screen with the reason given here. Reads only the
switch, the machine and the installed files: numpy is not imported.
"""
from __future__ import annotations

from zugzwang import maia
from zugzwang.maia import models

NOT_DOWNLOADED = "The humanlike model is not downloaded."


def choose(last_error: str | None = None) -> dict:
    """{"engine": "maia" | "stockfish", "model": id | None, "reason": str | None}. *last_error*: why the last download
    stopped (failed, or cancelled: refused), said with the fallback."""
    if not maia.enabled():
        return {"engine": "stockfish", "model": None, "reason": "The humanlike model is off in this build."}
    av = maia.availability()
    if not av["available"]:
        return {"engine": "stockfish", "model": None, "reason": av["reason"]}
    pid = models.playing_id()
    if pid is None:
        why = NOT_DOWNLOADED if not last_error else f"The humanlike model could not be downloaded: {last_error}"
        return {"engine": "stockfish", "model": None, "reason": why}
    return {"engine": "maia", "model": pid, "reason": None}

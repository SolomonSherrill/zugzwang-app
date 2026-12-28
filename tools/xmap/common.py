"""EXPLAIN-MAP's shared paths, strata and settings (EXPLANATIONS.md "EXPLAIN-MAP", E1-E9). Big files under .work/xmap/ only."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = Path(os.environ.get("XMAP_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "xmap"
COPY = MAIN / ".work" / "xp" / "copy.db"                 # E1: the four runs' shared copy; never written
COPY_JSON = MAIN / ".work" / "xp" / "copy.json"
LICHESS = MAIN / ".work" / "why0" / "lichess_analysed.jsonl"   # E1: WHY-0's sample
STORED_WHY = MAIN / ".work" / "whynow2" / "items.jsonl"        # E5: WHY-NOW-2's stored searches
STORED_COST = MAIN / ".work" / "cost4" / "items4.jsonl"        # E4: COST-4's stored searches
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
SCRATCH = ROOT / "review" / "scratch" / "xmap"
SAID = DATA / "said.jsonl"             # one row a move, before why-now's searches
TACTIC = DATA / "tactic2.jsonl"        # E8 as changed once (tactic.py)
ADJACENT = DATA / "adjacent_why.jsonl"  # E11: adjacent.py
CHECKED_RULES = ("hangs_piece", "ignored_threat")     # E11: explain_text.CAPTURE_CLAIM_KINDS, the only rules next_ply_contradicts tests
SEARCHED = DATA / "whynow_searched.jsonl"
BASELINE = SCRATCH / "baseline.jsonl"
SEED = 20261225
N_BOOT = 1000
PHASES = ("opening", "middlegame", "endgame")
ERRORS = ("blunder", "mistake", "miss", "inaccuracy")
LABELS = ("blunder", "mistake", "miss", "inaccuracy", "good", "excellent", "best", "great", "brilliant", "book")
#: E3: the card's sentence sources that are families, and the lines that give no reason
SENTENCE = ("rules", "engine_line", "only_move", "avoids_mate", "good_mates", "good_wins", "good_parries", "good_setup", "allowed_by", "why_now")
NO_REASON = ("effects", "compared")


def as_packaged() -> dict:
    """E2 (a): config.py read as a packaged build reads it (sys.frozen set while it is first imported), the switches' values."""
    if "zugzwang.config" in sys.modules and not sys.modules["zugzwang.config"].FROZEN:
        raise RuntimeError("zugzwang.config was imported before as_packaged()")
    os.environ.setdefault("ZUGZWANG_DATA_DIR", str(DATA / "home"))
    os.environ.setdefault("ZUGZWANG_DB", str(DATA / "home" / "none.db"))
    if "zugzwang.config" not in sys.modules:
        sys.frozen = True
        try:
            import zugzwang.config  # noqa: F401
        finally:
            del sys.frozen
    from zugzwang import config as C
    from zugzwang.core import card, explain, explain_ideas, timeline
    from zugzwang.core.brilliant_backfill import only_move_sentence  # noqa: F401
    from zugzwang.core.cost import item
    from zugzwang.core.move_effects import line
    return {"FROZEN": C.FROZEN, "COST_ENABLED": C.COST_ENABLED, "WHY_NOW_SETS": sorted(C.WHY_NOW_SETS),
            "COST4_SETS": sorted(item.COST4_SETS), "M_PHASES": sorted(item.M_PHASES), "EXPLAIN_IDEAS": card.EXPLAIN_IDEAS,
            "EXPLAIN_SETUP": card.EXPLAIN_SETUP, "POS_PLANS": card.POS_PLANS, "RULE_VERSION": explain.RULE_VERSION,
            "ENABLED_RULES": sorted(explain_ideas.ENABLED_RULES), "TIMELINE_VERSION": timeline.TIMELINE_VERSION,
            "effects SHOWN_PHASES": sorted(line.SHOWN_PHASES), "effects HIDDEN_LABELS": sorted(line.HIDDEN_LABELS),
            "K3B_SPLIT": explain.K3B_SPLIT, "K3B_SILENCE": explain.K3B_SILENCE, "K3B_REFRAME": explain.K3B_REFRAME}


def half(key: str) -> int:
    """E9: coach.half_of: 0 = half A, 1 = half B."""
    return hashlib.sha1(("coach-focus:" + key).encode()).digest()[0] & 1


def order(what: str, key: str, ply: int) -> str:
    return hashlib.sha1(f"xmap-{what}:{key}:{ply}".encode()).hexdigest()


def speed_of(tc: str | None) -> str:
    """E7: base + 40 x increment under 180 s bullet, 480 blitz, 1500 rapid, else classical; "none" without a clock."""
    try:
        base, _, inc = str(tc or "").partition("+")
        s = int(base) + 40 * int(inc or 0)
    except ValueError:
        return "none"
    return "bullet" if s < 180 else "blitz" if s < 480 else "rapid" if s < 1500 else "classical"


def band(r: int | None) -> str | None:
    if r is None:
        return None
    return "under 1000" if r < 1000 else "1000-1399" if r < 1400 else "1400-1799" if r < 1800 else "1800-2199" if r < 2200 else "2200 and over"


def text_hash(texts: list[str]) -> str | None:
    return hashlib.sha1("\n".join(texts).encode()).hexdigest()[:16] if texts else None


def rows(path: Path):
    with open(path) as f:
        for s in f:
            yield json.loads(s)


def tactic() -> dict:
    """E8: (corpus, key, ply) -> why the move is tactical, [] = quiet, by the changed definition."""
    return {(x["corpus"], x["key"], x["ply"]): x["why"] for x in rows(TACTIC)}


def load_avg() -> str:
    return "(" + ", ".join(f"{x:.2f}" for x in os.getloadavg()) + ")"

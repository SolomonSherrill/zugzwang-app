"""COST-6's shared paths and settings (EXPLANATIONS.md "COST-6", Z1, Z2, Z10). Data files under .work/xp/COST-6/ only."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cost5 import common as C5  # noqa: E402
from tools.cost5.common import half, load_avg, now, rows, wilson  # noqa: E402,F401

MAIN = Path.home() / "zugzwang"
DATA = MAIN / ".work" / "xp" / "COST-6"
COPY = MAIN / ".work" / "xp" / "copy.db"                          # Z1: read only
FIXED = MAIN / ".work" / "why0" / "lichess_analysed.jsonl"        # Z1 (a): coverage only
MONTH = "2026-10"                                                 # Z1 (b)
DUMP = DATA / "dl" / "oct.part.zst"
FRESH = DATA / "fresh_2026-10.jsonl"                              # every game kept from the part read
LOOK = DATA / "look.jsonl"                                        # Z2: the depth-10 looks
ANALYSED = DATA / "lichess_oct_analysed.jsonl"                    # the chosen games, analysed whole at depth 14
SCRATCH = ROOT / "review" / "scratch" / "cost6"
MARKS = DATA / "marks"
CACHE = DATA / "search_cache.jsonl"
PIDS = DATA / "pids.txt"
STOCKFISH = C5.STOCKFISH
WORKERS = 2
#: Z2: a set file with more pairs than this lists a measured population, shown to nobody
POPULATION = 1500


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def check_copy() -> None:
    """Z1: the shared copy is the one its record names."""
    want = json.loads((MAIN / ".work" / "xp" / "copy.json").read_text())["sha256"]
    h = hashlib.sha256()
    with open(COPY, "rb") as f:
        while chunk := f.read(1 << 24):
            h.update(chunk)
    if h.hexdigest() != want:
        sys.exit("the shared copy is not the one copy.json names")


_PAIR = re.compile(r"(?<![\w-])((?:friends:)?[A-Za-z0-9]{8,12}|\d{6,14})(?:[ \t,;:|/#]+)(?:ply[ =:]*)?(\d{1,3})(?!\d)")


def pairs_in(text: str) -> set[tuple[str, int]]:
    """Every (platform game id, ply) a set or marks file names, whatever its columns."""
    return {(k, int(p)) for k, p in _PAIR.findall(text) if any(ch.isdigit() for ch in k) or any(ch.isupper() for ch in k)}


def seen(verbose: bool = False) -> set[tuple[str, int]]:
    """Z2: what a marker, a checker or he was given in any earlier run, or in this one."""
    out: set[tuple[str, int]] = set()
    big = []
    for base in (MAIN / "review" / "scratch", MAIN / "review" / "reads", SCRATCH):
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.stat().st_size > 30_000_000:
                continue
            if not (p.name.endswith(".set.txt") or "marks" in p.name or "read" in p.name) or p.suffix in (".py", ".cjs", ".png", ".html"):
                continue
            got = pairs_in(p.read_text(errors="replace"))
            if len(got) > POPULATION:
                big.append(f"{p.relative_to(base)} ({len(got)})")
                continue
            out |= got
    if verbose:
        print(f"seen before: {len(out)} (game, ply) pairs; {len(big)} files list a measured population and do not exclude: " + ", ".join(big))
    return out

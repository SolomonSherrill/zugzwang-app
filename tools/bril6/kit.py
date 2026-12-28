"""BRIL-6 (BRILLIANT.md "BRIL-6"): shared helpers over tools/bril5's (its engine, its runs, its position cache). The cache of depth-22 searches starts
from BRIL-5's and grows in .work/xp/BRIL-6/deep.jsonl; every engine's process ID goes to .work/xp/BRIL-6/pids.txt."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bril5"))
import common as B5  # noqa: E402
import data as D5  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import classification as K  # noqa: E402
from zugzwang.core import labelling as L  # noqa: E402
from zugzwang.core.database import MoveAnalysis  # noqa: E402

ROOT, XP = B5.ROOT, B5.XP
WORK = XP / "BRIL-6"
OUT = ROOT / "review" / "scratch" / "bril6"
OLD = XP / "BRIL-5" / "cache"
B5.WORK = WORK                      # engines started here are recorded here
DEEP = WORK / "deep.jsonl"


def cache() -> dict[str, dict]:
    out = {}
    for p in (OLD / "deep.jsonl", DEEP):
        if p.exists():
            for ln in p.read_text().splitlines():
                r = json.loads(ln)
                out[r["fen"]] = r
    return out


def remember(r: dict) -> None:
    with DEEP.open("a") as f:
        f.write(json.dumps(r) + "\n")


def sample():
    """WEB-0's 200 Lichess games, analysed (BRIL-5's kept copy)."""
    pgns = {g["key"]: g for g in map(json.loads, (OLD / "lichess_samples.jsonl").read_text().splitlines())}
    for ln in (OLD / "lichess_full_d14.jsonl").read_text().splitlines():
        r = json.loads(ln)
        yield D5.Run(r["key"], 0, None, [MoveAnalysis(**p) for p in r["plies"]], r["final_lines"],
                     L.game_ratings("lichess", pgns[r["key"]]["pgn"]), None, r["depth"])


def switches(on: bool) -> None:
    K.CONFIRMED_BETTER = C.BRILLIANT_MATE_THREAT = C.BRILLIANT_EXCHANGE_ATTACK = on


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M")

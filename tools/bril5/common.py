"""BRIL-5 (BRILLIANT.md "BRIL-5"): shared helpers. Engines are the app's Stockfish 18 with the app's analysis settings (one thread),
each process ID appended to .work/xp/BRIL-5/pids.txt so the run stops only its own. Databases are opened read only and immutable."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402
import chess.engine  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core.analysis import _extract_score, configure_engine_for_analysis  # noqa: E402
from zugzwang.core.engine_locator import popen_engine  # noqa: E402

MAIN = Path(os.environ.get("BRIL5_MAIN", str(Path.home() / "zugzwang")))
XP = MAIN / ".work" / "xp"
WORK = XP / "BRIL-5"
COPY = XP / "copy.db"
OUT = ROOT / "review" / "scratch" / "bril5"
STOCKFISH = str(ROOT / "stockfish" / "stockfish-macos-m1-apple-silicon")
DEEP = OUT / "deep.jsonl"


def engine():
    e = popen_engine(STOCKFISH)
    configure_engine_for_analysis(e)
    try:
        pid = e.transport.get_pid()
    except Exception:          # noqa: BLE001
        pid = None
    with (WORK / "pids.txt").open("a") as f:
        f.write(f"{pid} {time.strftime('%Y-%m-%dT%H:%M:%S')} {' '.join(sys.argv[:2])}\n")
    return e


def connect(path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def order(prefix: str, *key) -> str:
    return hashlib.sha1((prefix + ":" + ":".join(str(k) for k in key)).encode()).hexdigest()


class Deep:
    """The depth-22 searches, by position (its FEN), from the side to move's view, cached in deep.jsonl with their seconds."""

    def __init__(self, path: Path = DEEP):
        self.path, self.cache = path, {}
        if path.exists():
            for ln in path.read_text().splitlines():
                r = json.loads(ln)
                self.cache[r["fen"]] = r
        self.asked: list[str] = []

    def __call__(self, fen: str):
        b = chess.Board(fen)
        if b.is_checkmate():
            return None, 0          # the side to move is mated: its opponent, whose move it was, reads this negated as mate delivered
        if b.is_game_over():
            return 0, None
        r = self.cache.get(fen)
        if r is None:
            self.asked.append(fen)
            return None
        return r["cp"], r["mate"]

    @property
    def seconds(self) -> float:
        return sum(r["s"] for r in self.cache.values())


def search(eng, fen: str) -> dict:
    b = chess.Board(fen)
    t = time.monotonic()
    info = eng.analyse(b, chess.engine.Limit(depth=C.BRILLIANT_VERIFY_DEPTH), multipv=1, game=object())
    top = info[0] if isinstance(info, list) else info
    cp, mate = _extract_score(top, b.turn)
    return {"fen": fen, "cp": cp, "mate": mate, "pv": [m.uci() for m in top.get("pv", [])][:16],
            "s": round(time.monotonic() - t, 3)}

"""QUIET-1's shared paths, engine and cache (EXPLANATIONS.md "QUIET-1", Q1-Q4). Writes under .work/xp/QUIET-1/ and the run's scratch only."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.concepts0.common import load_avg, rate, wilson  # noqa: E402,F401
from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.coach import half_of  # noqa: E402

MAIN = Path(os.environ.get("QUIET1_MAIN", str(Path.home() / "zugzwang")))
DATA = MAIN / ".work" / "xp" / "QUIET-1"
COPY = MAIN / ".work" / "xp" / "copy.db"
SCRATCH = ROOT / "review" / "scratch" / "quiet1"
CACHE = SCRATCH / "search_cache.jsonl"# Q4: every search, keyed by (FEN, only, without); gitignored (over 1 MB)
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
MONTH = "2026-11"
DEPTH, HASH_MB, SECONDS, WORKERS = 14, 16, 20.0, 2
LOST = 0.05                                       # Q2: the least points lost
BANDS = ((0.05, 0.10), (0.10, 0.20), (0.20, 1.01))
PHASES = ("opening", "middlegame", "endgame")

#: Q3 as applied (2026-12-26, decided for the owner): a .set.txt over this many lines is a population a tool measured (whole corpora: 51,516
#: lines the largest), not a set a marker, checker or read was shown; taken literally they leave 54 of 789 of his half-B pairs
POPULATION = 400

_cache: dict[str, dict] = {}
_engine = None
_new: list[dict] = []


def sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def half(key: str) -> int:
    return half_of(key)


def band(y: float) -> str:
    return next(f"{a:.2f}-{b:.2f}" if b < 1 else f"{a:.2f}-" for a, b in BANDS if a <= y < b)


def rows(p):
    with open(p) as f:
        for line in f:
            if line.endswith("\n"):
                yield json.loads(line)


def load_cache() -> None:
    if CACHE.exists() and not _cache:
        for r in rows(CACHE):
            _cache[r["k"]] = r["v"]


def init() -> None:
    """One worker: its engine (its process ID recorded) and the cache as it stood at the start."""
    global _engine
    import chess.engine
    os.nice(5)
    load_cache()
    _engine = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
    _engine.configure({"Threads": 1, "Hash": HASH_MB})
    with open(PIDS, "a") as f:
        f.write(f"{time.strftime('%F %T')} worker {os.getpid()} stockfish {_engine.transport.get_pid()}\n")


def search(b: chess.Board, only: chess.Move | None = None, without: chess.Move | None = None) -> dict:
    """{cp, mate, pv} from the side to move, depth 14; *only* one move, or every legal move but *without*."""
    import chess.engine
    k = f"{b.fen()}|{only.uci() if only else ''}|{'-' + without.uci() if without else ''}"
    if k in _cache:
        return _cache[k]
    if _engine is None:
        raise LookupError("not in the cache: " + k)
    root = [only] if only else [m for m in b.legal_moves if m != without] if without else None
    if root == []:
        v = {"cp": None, "mate": None, "pv": []}
    else:
        t0 = time.time()
        info = _engine.analyse(b, chess.engine.Limit(depth=DEPTH, time=SECONDS), game=object(), root_moves=root)
        s = info["score"].relative
        v = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])], "s": round(time.time() - t0, 4)}
    _cache[k] = v
    _new.append({"k": k, "v": v})
    return v


def drain() -> list[dict]:
    out = list(_new)
    _new.clear()
    return out


def wp(v: dict) -> float:
    """The win probability of the side to move from a search's score."""
    return win_prob(v["cp"], v["mate"])


def san(b: chess.Board, u: str | chess.Move) -> str:
    m = chess.Move.from_uci(u) if isinstance(u, str) else u
    return f"{b.fullmove_number}{'.' if b.turn else '...'} {b.san(m)}"


def seen_before() -> tuple[set[tuple[str, int]], set[str]]:
    """Q3: every (game, ply) in an earlier run's set or marks file, and CONCEPTS-0's games. A game is any token that looks like a
    platform id (9 to 12 digits, or 8 letters and digits), its ply the next integer below 600 on the line."""
    items, games = set(), set()
    for p in sorted((ROOT / "review" / "scratch").rglob("*")):
        if not p.is_file() or "quiet1" in p.parts or not (p.name.endswith(".set.txt") or p.name.startswith("marks") or "marks" in p.parts or "read" in p.name):
            continue
        if p.suffix not in (".txt", ".tsv", ".md", ".jsonl", ".json", ".out", ".csv"):
            continue
        text = p.read_text(errors="replace").splitlines()
        if p.name.endswith(".set.txt") and len(text) > POPULATION:
            continue
        for line in text:
            for m in re.finditer(r"(?<![0-9A-Za-z])(\d{9,12}|[0-9A-Za-z]{8})(?![0-9A-Za-z])", line):
                if m.group(1).isalpha() and (m.group(1).islower() or m.group(1).istitle()):
                    continue
                if "concepts0" in p.parts:
                    games.add(m.group(1))
                    continue
                for n in re.findall(r"(?<![\d.])(\d{1,3})(?![\d.])", line[m.end():])[:3]:
                    items.add((m.group(1), int(n)))
    return items, games

"""CAUSE-0's shared paths, engine and cache (EXPLANATIONS.md "CAUSE-0", U1-U2). Writes under .work/xp/CAUSE-0/ and the run's scratch only."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.concepts0.common import load_avg, rate, sha, wilson  # noqa: E402,F401
from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.coach import half_of  # noqa: E402,F401

MAIN = Path(os.environ.get("CAUSE0_MAIN", str(Path.home() / "zugzwang")))
XP = MAIN / ".work" / "xp"
DATA = XP / "CAUSE-0"
SCRATCH = ROOT / "review" / "scratch" / "cause0"
CACHE = DATA / "search_cache.jsonl"
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
PIDS = DATA / "pids.txt"
DEPTH, CONFIRM, HASH_MB, SECONDS, WORKERS = 16, 20, 16, 60.0, 2
NO_GAP = 0.05                                       # U2: an item whose own gap at depth 16 is under this has no cause to find

_cache: dict[str, dict] = {}
_engine = None
_new: list[dict] = []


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


def search(b: chess.Board, only: chess.Move | None = None, without=(), depth: int = DEPTH) -> dict:
    """{cp, mate, pv} from the side to move; *only* one move, or every legal move but those in *without*."""
    import chess.engine
    k = f"{b.fen()}|{only.uci() if only else ''}|{','.join(sorted(m.uci() for m in without))}|{depth}"
    if k in _cache:
        return _cache[k]
    root = [only] if only else [m for m in b.legal_moves if m not in without] if without else None
    if root == [] or not any(b.legal_moves):
        v = {"cp": None, "mate": None, "pv": []}
    else:
        if _engine is None:
            raise LookupError("not in the cache: " + k)
        t0 = time.time()
        info = _engine.analyse(b.copy(stack=False), chess.engine.Limit(depth=depth, time=SECONDS), game=object(), root_moves=root)
        s = info["score"].relative
        v = {"cp": s.score(), "mate": s.mate(), "pv": [m.uci() for m in info.get("pv", [])], "s": round(time.time() - t0, 4)}
    _cache[k] = v
    _new.append({"k": k, "v": v})
    return v


def drain() -> list[dict]:
    out = list(_new)
    _new.clear()
    return out


def value(b: chess.Board, me: bool, **kw) -> float | None:
    """The win probability of *me* on b, by the search; the finished game's own result; None where no move is left to search."""
    if b.is_checkmate():
        return 0.0 if b.turn == me else 1.0
    if b.is_stalemate():
        return 0.5
    v = search(b, **kw)
    if not v["pv"]:
        return None
    w = win_prob(v["cp"], v["mate"])
    return w if b.turn == me else 1 - w


def san(b: chess.Board, u) -> str:
    m = chess.Move.from_uci(u) if isinstance(u, str) else u
    return f"{b.fullmove_number}{'.' if b.turn else '...'} {b.san(m)}"


def line_san(fen: str, ucis: list[str], n: int = 8) -> str:
    b, out = chess.Board(fen), []
    for i, u in enumerate(ucis[:n]):
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append((f"{b.fullmove_number}. " if b.turn else f"{b.fullmove_number}... " if i == 0 else "") + b.san(m))
        b.push(m)
    return " ".join(out)

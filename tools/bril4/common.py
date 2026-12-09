"""BRIL-4 (BRILLIANT.md "BRIL-4"): shared helpers. Runs only against a copy (ZUGZWANG_DB and ZUGZWANG_DATA_DIR set); every engine
it starts is one thread with the app's analysis settings, and its process ID is appended to .work/bril4/pids.txt so the run stops only
its own processes."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

assert os.environ.get("ZUGZWANG_DB") and os.environ.get("ZUGZWANG_DATA_DIR"), "point ZUGZWANG_DB/DATA_DIR at the copy"
assert not os.path.samefile(os.environ["ZUGZWANG_DB"], os.path.expanduser("~/.zugzwang/zugzwang.db")) \
    if os.path.exists(os.path.expanduser("~/.zugzwang/zugzwang.db")) else True, "never the live database"

import chess  # noqa: E402

from zugzwang.core.analysis import configure_engine_for_analysis  # noqa: E402
from zugzwang.core.engine_locator import popen_engine  # noqa: E402

PIDS = Path(os.environ.get("BRIL4_PIDS", str(Path(os.environ["ZUGZWANG_DATA_DIR"]).parent / "pids.txt")))
STOCKFISH = os.environ.get("BRIL4_STOCKFISH", str(ROOT / "stockfish" / "stockfish-macos-m1-apple-silicon"))


def engine():
    e = popen_engine(STOCKFISH)
    configure_engine_for_analysis(e)
    try:
        pid = e.transport.get_pid()
    except Exception:          # noqa: BLE001
        pid = None
    with PIDS.open("a") as f:
        f.write(f"{pid} {time.strftime('%Y-%m-%dT%H:%M:%S')} {' '.join(sys.argv[:2])}\n")
    return e


def load() -> str:
    return " ".join(f"{x:.2f}" for x in os.getloadavg())


def san_line(fen: str, ucis, n: int = 12) -> str:
    b = chess.Board(fen)
    out = []
    for u in list(ucis)[:n]:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        num = f"{b.fullmove_number}." if b.turn == chess.WHITE else (f"{b.fullmove_number}..." if not out else "")
        out.append(num + b.san(mv))
        b.push(mv)
    return " ".join(out)


def dumps(x) -> str:
    return json.dumps(x, separators=(",", ":"))

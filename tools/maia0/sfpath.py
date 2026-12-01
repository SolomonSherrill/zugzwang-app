"""MAIA-0: where Stockfish 18 is (the checkout's stockfish/, else the main checkout's; tools/get_stockfish.sh)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = Path.home() / "zugzwang"


def engine_path() -> str:
    for base in (ROOT, MAIN):
        for p in sorted((base / "stockfish").glob("**/stockfish*")):
            if p.is_file() and p.stat().st_mode & 0o111:
                return str(p)
    raise SystemExit("no Stockfish under stockfish/ (tools/get_stockfish.sh)")

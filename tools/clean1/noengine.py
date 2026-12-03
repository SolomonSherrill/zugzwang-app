#!/usr/bin/env python3
"""CLEAN-1 B: run a tree's sidecar with no engine, for the baseline dump (tools/clean1/dump.py).

    python tools/clean1/noengine.py <tree> [sidecar args...]

Starts <tree>/sidecar/main.py as `python sidecar/main.py` would (its folder first on sys.path, run as __main__),
after two changes made before any of the tree's code is imported: `engine_locator.find_stockfish` answers None (no
Stockfish anywhere, as on a machine without one), and every way python-chess opens an engine raises. So nothing the
dump compares can come from a search: it reads stored analysis and caches only (the run's rule, FIXPLAN CLEAN-1-RUN).
"""
import runpy
import sys
from pathlib import Path

tree = Path(sys.argv[1]).resolve()
main_py = tree / "sidecar" / "main.py"
sys.argv = [str(main_py)] + sys.argv[2:]
sys.path.insert(0, str(tree))
sys.path.insert(0, str(main_py.parent))

import chess.engine  # noqa: E402


def _refuse(*_a, **_k):
    raise RuntimeError("CLEAN-1 B: no engine in the baseline dump")


async def _refuse_async(*_a, **_k):
    _refuse()


chess.engine.SimpleEngine.popen_uci = classmethod(lambda cls, *a, **k: _refuse())
chess.engine.SimpleEngine.popen = classmethod(lambda cls, *a, **k: _refuse())
chess.engine.popen_uci = _refuse_async
chess.engine.popen_engine = _refuse_async

from zugzwang.core import engine_locator  # noqa: E402

engine_locator.find_stockfish = lambda: None

runpy.run_path(str(main_py), run_name="__main__")

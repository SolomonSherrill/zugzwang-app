"""EVAL-0 F: what the 39 concepts and the tapered sum cost per board, for the report's "what could ship" (run on one core:
OMP_NUM_THREADS=1, nice 5). Reads the first 2,000 positions of the study's Lichess population and the main fit."""
import json
import os
import pickle
import time

import chess
import numpy as np

from tools.eval0 import common as C
from tools.eval0 import concepts as K

rows = [json.loads(l) for _, l in zip(range(2000), open(C.DATA / "population_lichess.jsonl"))]
boards = [chess.Board(r["fen"]) for r in rows]
t = time.perf_counter()
X = np.array([K.vector(b) for b in boards], dtype=np.float64)
dt = time.perf_counter() - t
tapered = pickle.load(open(C.DATA / "models" / "main.pkl", "rb"))["models"]["tapered"]
t2 = time.perf_counter()
for i in range(len(X)):
    tapered.contrib(X[i:i + 1])
dt2 = time.perf_counter() - t2
print(f"# EVAL-0 F (2026-12-03): the concepts' cost. K.vector on {len(boards)} boards (population_lichess.jsonl's first "
      f"{len(boards)}): {dt:.2f}s, {1000 * dt / len(boards):.2f} ms a board; the tapered sum's contributions, one board at a "
      f"time: {1000 * dt2 / len(boards):.3f} ms a board. One core, nice 5; load {tuple(round(x, 2) for x in os.getloadavg())}")

"""EVAL-0: the arrays the models and the diagnosis read (candidates, population, Stockfish 18 labels)."""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from tools.eval0 import common as C
from tools.eval0 import concepts as K


@dataclass
class Data:
    rows: list
    X: np.ndarray
    y: np.ndarray            # the label's WP (White)
    half: np.ndarray
    src: np.ndarray          # "game" / "db"
    group: np.ndarray        # group ids as ints
    status: np.ndarray       # ok (population) / check / winning_capture / unstable / decided
    bphase: np.ndarray
    a: float
    y18: np.ndarray          # Stockfish 18's WP where measured, else nan
    in18: np.ndarray         # in a Stockfish 18 slice


def load() -> Data:
    rows = [json.loads(line) for line in open(C.DATA / "cand.jsonl")]
    X = np.load(C.DATA / "cand_X.npy")
    pop = json.load(open(C.DATA / "pop.json"))
    gid = {}
    group = np.array([gid.setdefault(r["group"], len(gid)) for r in rows])
    y18 = np.full(len(rows), np.nan)
    idx = {r["key"]: i for i, r in enumerate(rows)}
    p18 = C.DATA / "sf18.jsonl"
    if p18.exists():
        for line in open(p18):
            s = json.loads(line)
            y18[idx[s["key"]]] = C.wp_white(s["cp18"], s["mate18"])
    return Data(rows=rows, X=X, y=np.array([r["wp"] for r in rows]), half=np.array([r["half"] for r in rows]),
                src=np.array([r["src"] for r in rows]), group=group, status=np.array(pop["status"]),
                bphase=np.array([r["bphase"] for r in rows]), a=pop["a"], y18=y18, in18=~np.isnan(y18))


MATERIAL = [K.INPUTS.index(f"{n}_{s}") for n in ("pawns", "knights", "bishops", "rooks", "queens") for s in ("w", "b")]
STM = K.INPUTS.index("stm")
PHASE = K.INPUTS.index("phase")
CONCEPT_COLS = list(range(78))

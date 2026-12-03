"""EFFECTS-1 F: what an effects line in Review would cost, measured on one core (one process). No engine.

    python tools/effects1/cost.py > review/scratch/effects1/cost.out    # run alone, on one core

For 2,000 half-B moves (seed "effects1-cost:"), the line computed from scratch as an app would: the concepts of the board before, after the
move, at the stored line's end (and with the captured piece off, for a capture), EVAL-0's tapered contributions, the candidate effects,
the fixes F1-F22 and C's rule (worth_rule.json). Timed per move with time.perf_counter in this one process; the line checked against the
stored pipeline's (worth_effects.pkl through worth.line).
"""
from __future__ import annotations

import collections
import json
import os
import pickle
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import numpy as np  # noqa: E402

from tools.effects1 import common as E  # noqa: E402
from tools.effects1 import fixes as X  # noqa: E402
from tools.effects1 import worth as W  # noqa: E402

N = 2000


class OneMove(X.Effects):
    """One move's effects from scratch (no stored arrays)."""

    def __init__(self, model, it, card, prev_capture_on):
        b = chess.Board(it["fen"])
        y = chess.Move.from_uci(it["uci"])
        vec0, facts = X._move_boards(it)
        a = b.copy(stack=False)
        a.push(y)
        e = X.end_board(a, it["stored_after"])
        Xb = np.array([X.K.vector(b), X.K.vector(a), X.K.vector(e)] + ([vec0] if vec0 is not None else []), dtype=np.float64)
        C = model.contrib(Xb) / X.PAWN_UNIT
        sign = 1.0 if b.turn == chess.WHITE else -1.0
        self.sign = np.array([sign])
        self.items = [it]
        self.facts = [facts]
        self.d = {"card": [card], "keys": [(it["key"], it["ply"], it["form"])], "prev_capture_on": [prev_capture_on]}
        self._by = {}
        for tag, row in (("P", 0), ("P0", 3 if vec0 is not None else 0)):
            base_x = Xb[row]
            ds = (C[1] - C[row]) * sign
            dl = (C[2] - C[row]) * sign
            raw = Xb[1, :78] - base_x[:78]
            raw_end = Xb[2, :78] - base_x[:78]
            j = np.flatnonzero((np.abs(ds) >= E.TAU) & (raw != 0))
            self.d[tag] = {"i": np.zeros(len(j), np.int32), "j": j.astype(np.int16), "ds": ds[j], "dl": dl[j], "raw": raw[j],
                           "raw_end": raw_end[j]}
            self._by[tag] = collections.defaultdict(list, {0: list(range(len(j)))})
        self.index = {self.d["keys"][0]: 0}
        self._boards = {}


def main():
    model = X.load_model()
    rule = tuple(json.load(open(E.DATA / "worth_rule.json"))["rule"])
    d = pickle.load(open(E.DATA / "worth_effects.pkl", "rb"))
    ef = X.Effects()
    B = [n for n in range(len(d["i"])) if d["half"][n] == 1]
    B.sort(key=lambda n: E.sha("effects1-cost:" + ":".join(map(str, d["keys"][n]))))
    times, same, said = [], 0, 0
    for n in B[:N]:
        i = d["i"][n]
        it = ef.items[i]
        card, prev = ef.d["card"][i], ef.d["prev_capture_on"][i]
        t0 = time.perf_counter()
        one = OneMove(model, it, card, prev)
        effs = [e for e in one.effects(0, X.C_ALL) if e["lasting"]]
        feats, mv = W._features((it, effs, one.facts[0], prev))
        named = W.line(feats, rule, mv, card is not None)
        text = W.say(it["san"], named) if named else None
        times.append(time.perf_counter() - t0)
        stored = W.line(d["effects"][n], rule, d["move"][n], d["card"][n])
        want = W.say(it["san"], stored) if stored else None
        same += text == want
        said += text is not None
    t = np.array(times) * 1000
    print(f"# EFFECTS-1 F (2026-12-03): an effects line from scratch, {len(t)} half-B moves, one process (one core)")
    print(f"per move: mean {t.mean():.1f} ms, median {np.median(t):.1f} ms, 95th percentile {np.percentile(t, 95):.1f} ms, "
          f"max {t.max():.1f} ms; a 40-move game (80 plies) at the mean: {t.mean() * 80 / 1000:.2f} s")
    print(f"the same line as the stored pipeline on {same} of {len(t)} moves; a line said on {said}")
    print(f"load {E.load_avg()}")


if __name__ == "__main__":
    main()

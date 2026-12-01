"""MAIA-0 E: does Maia's first-move probability predict the puzzle's rating better than simple baselines? (MAIA.md "Puzzles")

    .work/maia0/venv/bin/python tools/maia0/p_report.py <puzzles.jsonl> <pmaia.jsonl> <out.md>

Half A fits three least-squares regressions of the rating: the baselines (themes present in at least 1% of half A,
one-hot; Stockfish's finding depth; forcing; material given up; the solution's length; the number of legal moves; the
eval gap at depth 14, missing set to half A's median), each size's Maia features (logit of the probability at 1000, 1500,
2000; the solving rating), and both. Half B: Spearman's rho of each single feature and each model's prediction with the
rating, each model's R^2, and the differences (Maia - baselines, both - baselines) with 95% intervals from 2,000 bootstrap
resamples of half B's puzzles.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import SEED  # noqa: E402


def lg(p):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def ols(X, y):
    X1 = np.column_stack([np.ones(len(X)), X])
    w, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return w


def pred(w, X):
    return np.column_stack([np.ones(len(X)), X]) @ w


def r2(yhat, y):
    return 1 - ((y - yhat) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def rho(a, b):
    return float(spearmanr(a, b).statistic)


def main() -> int:
    P = [json.loads(ln) for ln in open(sys.argv[1])]
    Mx = {m["id"]: m for m in map(json.loads, open(sys.argv[2]))}
    out = sys.argv[3]
    for p in P:
        p.update(Mx[p["id"]])
    y = np.array([p["rating"] for p in P], float)
    half = np.array([p["half"] for p in P])
    A, B = half == 0, half == 1
    tc = Counter(t for p, a in zip(P, A) if a for t in p["themes"])
    themes = sorted(t for t, n in tc.items() if n >= 0.01 * A.sum())
    gap = np.array([np.nan if p["gap14"] is None else p["gap14"] for p in P], float)
    gap = np.where(np.isnan(gap), np.nanmedian(gap[A]), gap)
    single = {
        "Stockfish finding depth": np.array([p["find_depth"] for p in P], float),
        "forcing (check or capture)": np.array([p["forcing"] for p in P], float),
        "quiet": np.array([p["quiet"] for p in P], float),
        "material given up": np.array([p["given_up"] for p in P], float),
        "solution length": np.array([p["length"] for p in P], float),
        "legal moves": np.array([p["nlegal"] for p in P], float),
        "eval gap (depth 14)": gap,
    }
    Xb = np.column_stack([single[k] for k in single if k != "quiet"] +
                         [np.array([t in p["themes"] for p in P], float) for t in themes])
    maiaX = {}
    for s in ("5m", "23m", "79m"):
        for e in (1000, 1500, 2000):
            single[f"Maia {s} p at {e}"] = np.array([p[f"p_{s}_{e}"] for p in P], float)
        single[f"Maia {s} solving rating"] = np.array([p[f"solve_{s}"] for p in P], float)
        maiaX[s] = np.column_stack([lg([p[f"p_{s}_{e}"] for p in P]) for e in (1000, 1500, 2000)] +
                                   [np.array([p[f"solve_{s}"] for p in P], float)])
    models = {"baselines": Xb}
    for s in maiaX:
        models[f"Maia {s}"] = maiaX[s]
        models[f"baselines + Maia {s}"] = np.column_stack([Xb, maiaX[s]])
    preds = {k: pred(ols(X[A], y[A]), X) for k, X in models.items()}
    yB = y[B]
    rng = np.random.default_rng(SEED)
    reps = [rng.integers(0, B.sum(), B.sum()) for _ in range(2000)]

    def ci(v):
        v = np.sort(np.asarray(v))
        return v[int(0.025 * (len(v) - 1))], v[int(math.ceil(0.975 * (len(v) - 1)))]
    L = [f"# MAIA-0 E: puzzles ({int(A.sum()):,} in half A for fits, {int(B.sum()):,} in half B reported); "
         f"themes in the baselines: {len(themes)}", "",
         "| single feature (half B) | Spearman rho with the rating | 95% interval |", "|---|---|---|"]
    for k, v in single.items():
        lo, hi = ci([rho(v[B][r], yB[r]) for r in reps[:500]])
        L.append(f"| {k} | {rho(v[B], yB):+.3f} | {lo:+.3f} to {hi:+.3f} |")
    L += ["", "| model (fitted on A, half B) | rho | 95% interval | R^2 | 95% interval |", "|---|---|---|---|---|"]
    boot = {}
    for k, pr in preds.items():
        pb = pr[B]
        boot[k] = ([rho(pb[r], yB[r]) for r in reps], [r2(pb[r], yB[r]) for r in reps])
        (rl, rh), (ql, qh) = ci(boot[k][0]), ci(boot[k][1])
        L.append(f"| {k} | {rho(pb, yB):+.3f} | {rl:+.3f} to {rh:+.3f} | {r2(pb, yB):.3f} | {ql:.3f} to {qh:.3f} |")
    L += ["", "| comparison (half B) | rho difference | 95% interval | R^2 difference | 95% interval |", "|---|---|---|---|---|"]
    for s in ("5m", "23m", "79m"):
        for k in (f"Maia {s}", f"baselines + Maia {s}"):
            dr = np.array(boot[k][0]) - np.array(boot["baselines"][0])
            dq = np.array(boot[k][1]) - np.array(boot["baselines"][1])
            (rl, rh), (ql, qh) = ci(dr), ci(dq)
            L.append(f"| {k} - baselines | {rho(preds[k][B], yB) - rho(preds['baselines'][B], yB):+.3f} | {rl:+.3f} to {rh:+.3f} | "
                     f"{r2(preds[k][B], yB) - r2(preds['baselines'][B], yB):+.3f} | {ql:+.3f} to {qh:+.3f} |")
    Path(out).write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

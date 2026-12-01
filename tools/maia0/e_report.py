"""MAIA-0 E: does Maia's probability of the winning move predict whether the player found it? (MAIA.md "Measures").

    .work/maia0/venv/bin/python tools/maia0/e_report.py <decisions.jsonl> <maia.jsonl> <out.md>

Half A fits (the logistic regressions, and each single predictor's direction); half B is reported. AUC per predictor;
Maia's AUC minus each baseline's with a 95% game-bootstrap interval (2,000 resamples of half B's games, the same
resample for both); calibration of Maia's raw probability against the found rate (10 equal-count bins of half B, ECE,
observed minus predicted per bin with intervals); by band and speed where a cell has at least 200 decisions.
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import rankdata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import SEED, auc as auc_ref, band200, equal_count_edges  # noqa: E402

SIZES = ["5m", "23m", "79m", "23m@1500"]


def auc(s, y):
    s, y = np.asarray(s, float), np.asarray(y, int)
    npos = y.sum()
    nneg = len(y) - npos
    if npos == 0 or nneg == 0:
        return float("nan")
    r = rankdata(s)
    return float((r[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def logit_fit(X, y, iters=50, ridge=1e-6):
    X = np.column_stack([np.ones(len(X)), X])
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None]) + ridge * np.eye(X.shape[1])
        g = X.T @ (y - p)
        step = np.linalg.solve(H, g)
        w += step
        if np.abs(step).max() < 1e-9:
            break
    return w


def logit_pred(w, X):
    X = np.column_stack([np.ones(len(X)), X])
    return 1 / (1 + np.exp(-X @ w))


def lg(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def main() -> int:
    dpath, mpath, out = sys.argv[1], sys.argv[2], sys.argv[3]
    D = [json.loads(ln) for ln in open(dpath)]
    Mx = {(m["k"], m["ply"]): m for m in map(json.loads, open(mpath))}
    for d in D:
        d.update(Mx[(d["k"], d["ply"])])
    clk = np.array([d["clk"] if d["clk"] is not None else np.nan for d in D], float)
    med = np.nanmedian(clk)
    base = {
        "eval gap": np.array([d["gap"] for d in D], float),
        "forcing rank": -np.log([d["frank"] for d in D]),
        "mover's rating": np.array([d["r"] for d in D], float),
        "mover's clock": np.log1p(np.where(np.isnan(clk), med, clk)),
    }
    maia = {f"Maia {s} p": np.array([d["p_" + s] for d in D], float) for s in SIZES}
    maia_rank = {f"Maia {s} rank": -np.log([d["rank_" + s] for d in D]) for s in SIZES}
    y = np.array([d["found"] for d in D], int)
    half = np.array([d["half"] for d in D], int)
    A, B = half == 0, half == 1
    games = np.array([d["k"] for d in D])
    # half A: directions of single predictors, and the regressions
    scores = {}
    for name, v in {**base, **maia, **maia_rank}.items():
        sgn = 1.0 if auc(v[A], y[A]) >= 0.5 else -1.0
        scores[name] = sgn * v
    Xb = np.column_stack([base["eval gap"], base["forcing rank"], [d["forcing"] for d in D],
                          base["mover's rating"] / 1000, base["mover's clock"]]).astype(float)
    mu, sd = Xb[A].mean(0), Xb[A].std(0) + 1e-12
    Xb = (Xb - mu) / sd
    wb = logit_fit(Xb[A], y[A])
    scores["baselines' regression (fitted on A)"] = logit_pred(wb, Xb)
    for s in SIZES:
        Xm = np.column_stack([Xb, lg(maia[f"Maia {s} p"])])
        wm = logit_fit(Xm[A], y[A])
        scores[f"baselines + Maia {s} (fitted on A)"] = logit_pred(wm, Xm)
    # check the numpy AUC against the tested one
    v = scores["Maia 23m p"][B]
    assert abs(auc(v, y[B]) - auc_ref(list(v), list(y[B]))) < 1e-9
    # bootstrap over half-B games
    gB = games[B]
    uniq, inv = np.unique(gB, return_inverse=True)
    members = [np.where(inv == i)[0] for i in range(len(uniq))]
    rng = np.random.default_rng(SEED)
    reps = [np.concatenate([members[j] for j in rng.integers(0, len(uniq), len(uniq))]) for _ in range(2000)]
    yB = y[B]

    def ci(vals):
        vals = np.sort(np.asarray(vals))
        vals = vals[~np.isnan(vals)]
        return vals[int(0.025 * (len(vals) - 1))], vals[int(math.ceil(0.975 * (len(vals) - 1)))]
    sB = {k: v[B] for k, v in scores.items()}
    boot_auc = {k: [auc(v[r], yB[r]) for r in reps] for k, v in sB.items()}
    L = [f"# MAIA-0 E: game decisions ({int(A.sum()):,} in half A for fits, {int(B.sum()):,} in half B reported; "
         f"found rate in B {yB.mean():.1%})", "",
         "| predictor (half B) | AUC | 95% interval |", "|---|---|---|"]
    for k in sB:
        lo, hi = ci(boot_auc[k])
        L.append(f"| {k} | {auc(sB[k], yB):.3f} | {lo:.3f} to {hi:.3f} |")
    L += ["", "## Maia's AUC minus each baseline's (same resamples)", "",
          "| Maia | baseline | difference | 95% interval |", "|---|---|---|---|"]
    for s in ["Maia 5m p", "Maia 23m p", "Maia 79m p"]:
        for bname in list(base) + ["baselines' regression (fitted on A)"]:
            diffs = np.array(boot_auc[s]) - np.array(boot_auc[bname])
            lo, hi = ci(diffs)
            L.append(f"| {s} | {bname} | {auc(sB[s], yB) - auc(sB[bname], yB):+.3f} | {lo:+.3f} to {hi:+.3f} |")
    for s in ["Maia 5m p", "Maia 23m p", "Maia 79m p"]:
        tag = s.split()[1]
        k = f"baselines + Maia {tag} (fitted on A)"
        diffs = np.array(boot_auc[k]) - np.array(boot_auc["baselines' regression (fitted on A)"])
        lo, hi = ci(diffs)
        L.append(f"| {k} | baselines' regression | {auc(sB[k], yB) - auc(sB['baselines' + chr(39) + ' regression (fitted on A)'], yB):+.3f} | {lo:+.3f} to {hi:+.3f} |")
    # calibration of raw probability (half B)
    for s in ["Maia 5m p", "Maia 23m p", "Maia 79m p"]:
        p = maia[s][B]
        edges = equal_count_edges(list(p), 10)
        idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, len(edges) - 2)

        def ece_of(rr):
            e, n = 0.0, len(rr)
            for b in range(len(edges) - 1):
                m = idx[rr] == b
                if m.any():
                    e += m.sum() / n * abs(p[rr][m].mean() - yB[rr][m].mean())
            return e
        allr = np.arange(len(p))
        e0 = ece_of(allr)
        elo, ehi = ci([ece_of(r) for r in reps[:1000]])
        L += ["", f"## Calibration of {s} (half B): ECE {e0:.3f} (95% {elo:.3f} to {ehi:.3f})", "",
              "| bin | n | mean predicted | found rate | observed - predicted | 95% interval |", "|---|---|---|---|---|---|"]
        for b in range(len(edges) - 1):
            m = idx == b
            if not m.any():
                continue
            d0 = yB[m].mean() - p[m].mean()
            bs = []
            for r in reps[:1000]:
                mm = idx[r] == b
                if mm.any():
                    bs.append(yB[r][mm].mean() - p[r][mm].mean())
            lo, hi = ci(bs)
            L.append(f"| {edges[b]:.3f} to {edges[b + 1]:.3f} | {int(m.sum())} | {p[m].mean():.3f} | {yB[m].mean():.3f} | "
                     f"{d0:+.3f} | {lo:+.3f} to {hi:+.3f} |")
    # by band and speed
    L += ["", "## By band and speed (half B, cells with at least 200 decisions)", "",
          "| cell | n | found rate | AUC Maia 23M p | AUC baselines' regression |", "|---|---|---|---|---|"]
    cells = defaultdict(list)
    DB = [d for d in D if d["half"] == 1]
    for i, d in enumerate(DB):
        cells["band " + band200(d["r"])].append(i)
        cells["speed " + d["speed"]].append(i)
    for c in sorted(cells):
        ix = np.array(cells[c])
        if len(ix) < 200:
            continue
        L.append(f"| {c} | {len(ix)} | {yB[ix].mean():.1%} | {auc(sB['Maia 23m p'][ix], yB[ix]):.3f} | "
                 f"{auc(sB[chr(98) + 'aselines' + chr(39) + ' regression (fitted on A)'][ix], yB[ix]):.3f} |")
    Path(out).write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

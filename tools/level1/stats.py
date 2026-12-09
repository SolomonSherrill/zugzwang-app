"""LEVEL-1 B: the statistics the plan fixes (COACH.md "LEVEL-1", P1): Wilson intervals, game-clustered bootstrap (seed 20261208,
1,000 resamples), AUC (Mann-Whitney) and ECE over equal-count bins, each with weights so one sort serves every resample."""
from __future__ import annotations

import math

import numpy as np

SEED = 20261208
N_BOOT = 1000
Z = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + Z * Z / n
    c = p + Z * Z / (2 * n)
    r = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)


def boot_weights(groups: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED) -> np.ndarray:
    """(n_boot, n_rows) weights: each resample draws the games with replacement; a row weighs its game's count."""
    uniq, inv = np.unique(groups, return_inverse=True)
    rng = np.random.default_rng(seed)
    g = len(uniq)
    counts = np.stack([np.bincount(rng.integers(0, g, g), minlength=g) for _ in range(n_boot)])
    return counts[:, inv].astype(np.float64)


def auc_w(scores: np.ndarray, labels: np.ndarray, w: np.ndarray | None = None) -> np.ndarray | float:
    """AUC of *scores* for labels 1 against 0 (ties half), for one weight vector or a matrix of them (rows)."""
    order = np.argsort(scores, kind="stable")
    s, y = scores[order], labels[order].astype(bool)
    W = np.ones((1, len(s))) if w is None else np.atleast_2d(w)[:, order]
    # ties: group equal scores
    _, start = np.unique(s, return_index=True)
    grp = np.searchsorted(start, np.arange(len(s)), side="right") - 1
    neg = W * (~y)
    pos = W * y
    neg_g = np.zeros((W.shape[0], len(start)))
    np.add.at(neg_g.T, grp, neg.T)
    pos_g = np.zeros((W.shape[0], len(start)))
    np.add.at(pos_g.T, grp, pos.T)
    neg_below = np.cumsum(neg_g, axis=1) - neg_g
    num = (pos_g * (neg_below + 0.5 * neg_g)).sum(axis=1)
    den = pos_g.sum(axis=1) * neg_g.sum(axis=1)
    out = num / den
    return float(out[0]) if w is None or np.ndim(w) == 1 else out


def bins_equal(p: np.ndarray, k: int = 10) -> np.ndarray:
    """Edges of *k* equal-count bins over *p* (the first edge 0, the last 1)."""
    q = np.quantile(p, np.linspace(0, 1, k + 1))
    q[0], q[-1] = 0.0, 1.0 + 1e-12
    return q


def ece_w(p: np.ndarray, y: np.ndarray, edges: np.ndarray, W: np.ndarray | None = None) -> np.ndarray | float:
    b = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, len(edges) - 2)
    WW = np.ones((1, len(p))) if W is None else np.atleast_2d(W)
    tot = WW.sum(axis=1)
    e = np.zeros(WW.shape[0])
    for i in range(len(edges) - 1):
        m = b == i
        n = WW[:, m].sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            pm = (WW[:, m] * p[m]).sum(axis=1) / n
            ym = (WW[:, m] * y[m]).sum(axis=1) / n
        e += np.where(n > 0, n / tot * np.abs(pm - ym), 0.0)
    return float(e[0]) if W is None else e


def ci(a: np.ndarray) -> tuple[float, float]:
    a = a[np.isfinite(a)]
    return (float(np.quantile(a, 0.025)), float(np.quantile(a, 0.975)))

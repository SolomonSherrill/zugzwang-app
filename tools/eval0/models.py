"""EVAL-0 C: the four evaluators (EVAL.md "C: the evaluator").

    python tools/eval0/models.py fit       # choices on half A's validation quarter, final fits, saved under .work/eval0/models/
    python tools/eval0/models.py judge     # the tables on half B (review/scratch/eval0/models.out)

Every model predicts WP (White) and is fitted by cross-entropy against the label's WP as a soft target.
"""
from __future__ import annotations

import os
import pickle
import sys
import time

import numpy as np
from scipy.optimize import minimize

from tools.eval0 import common as C
from tools.eval0 import concepts as K
from tools.eval0.data import CONCEPT_COLS, MATERIAL, PHASE, STM, load

OUT = C.DATA / "models"
FIT_MAX = 300_000
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1)
THREADS = 4


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -40, 40)))


# ---------------------------------------------------------------- the additive logistic models (1 and 2)

class Linear:
    """logit = b + Z w, Z the standardised design; soft-label cross-entropy with an L2 penalty lam/2 |w|^2 (mean loss)."""

    def __init__(self, kind: str, lam: float = 1e-6):
        self.kind, self.lam = kind, lam

    def design(self, X):
        if self.kind == "material":
            return np.column_stack([X[:, MATERIAL], X[:, STM]])
        p = X[:, PHASE:PHASE + 1]
        cc = X[:, CONCEPT_COLS]
        return np.column_stack([cc * p, cc * (1 - p), X[:, STM]])

    def fit(self, X, y):
        D = self.design(X).astype(np.float64)
        self.mu, self.sd = D.mean(0), D.std(0)
        self.sd[self.sd == 0] = 1
        Z = (D - self.mu) / self.sd
        n, k = Z.shape

        def f(th):
            b, w = th[0], th[1:]
            q = sigmoid(b + Z @ w)
            eps = 1e-12
            loss = -np.mean(y * np.log(q + eps) + (1 - y) * np.log(1 - q + eps)) + self.lam / 2 * w @ w
            g = q - y
            return loss, np.concatenate([[g.mean()], Z.T @ g / n + self.lam * w])

        res = minimize(f, np.zeros(k + 1), jac=True, method="L-BFGS-B", options={"maxiter": 2000})
        self.b, self.w = res.x[0], res.x[1:]
        self.converged = bool(res.success)
        return self

    def logit(self, X):
        return self.b + ((self.design(X) - self.mu) / self.sd) @ self.w

    def predict(self, X):
        return sigmoid(self.logit(X))

    def contrib(self, X):
        """Per input column of X (the 78 concept-side inputs, or the 10 material ones), its term in the logit, centred at
        the fit set's mean."""
        Z = (self.design(X) - self.mu) / self.sd * self.w
        out = np.zeros((X.shape[0], 80))
        if self.kind == "material":
            for j, col in enumerate(MATERIAL):
                out[:, col] = Z[:, j]
            out[:, STM] = Z[:, -1]
        else:
            out[:, :78] = Z[:, :78] + Z[:, 78:156]
            out[:, STM] = Z[:, -1]
        return out


# ---------------------------------------------------------------- EBM (3) and LightGBM (4)

class EBM:
    def __init__(self, seed=C.SEED):
        self.seed = seed

    def fit(self, X, y):
        from interpret.glassbox import ExplainableBoostingClassifier
        n = len(y)
        X2 = np.vstack([X, X])
        y2 = np.concatenate([np.ones(n), np.zeros(n)])
        w2 = np.concatenate([y, 1 - y])
        keep = w2 > 0
        self.m = ExplainableBoostingClassifier(feature_names=K.INPUTS, interactions=10, outer_bags=8, n_jobs=THREADS,
                                               random_state=self.seed)
        self.m.fit(X2[keep], y2[keep], sample_weight=w2[keep])
        return self

    def logit(self, X):
        return self.m.decision_function(X)

    def predict(self, X):
        return sigmoid(self.logit(X))

    def contrib(self, X):
        """Per input its main term (logit); the interactions summed apart as column 80 of a (n, 81) array."""
        T = self.m.eval_terms(X)
        out = np.zeros((X.shape[0], 81))
        for t, feats in enumerate(self.m.term_features_):
            if len(feats) == 1:
                out[:, feats[0]] += T[:, t]
            else:
                out[:, 80] += T[:, t]
        return out


class GBM:
    """The black box: scikit-learn's histogram gradient boosting (log loss), soft targets by duplicated weighted rows as for
    the EBM. LightGBM, the plan's choice, needs a system OpenMP library this Mac does not have (report, "Decided")."""

    def __init__(self, leaves=31, trees=None, seed=C.SEED):
        self.leaves, self.trees, self.seed = leaves, trees, seed

    def _model(self, max_iter, early):
        from sklearn.ensemble import HistGradientBoostingClassifier
        return HistGradientBoostingClassifier(learning_rate=0.05, max_leaf_nodes=self.leaves, min_samples_leaf=100,
                                              max_iter=max_iter, early_stopping=early, validation_fraction=0.1 if early else None,
                                              n_iter_no_change=50, random_state=self.seed)

    @staticmethod
    def _double(X, y):
        n = len(y)
        X2 = np.vstack([X, X])
        y2 = np.concatenate([np.ones(n), np.zeros(n)])
        w2 = np.concatenate([y, 1 - y])
        keep = w2 > 0
        return X2[keep], y2[keep], w2[keep]

    def fit(self, X, y, Xv=None, yv=None):
        X2, y2, w2 = self._double(X, y)
        if self.trees is None:
            self.m = self._model(3000, True).fit(X2, y2, sample_weight=w2)
            self.trees = int(self.m.n_iter_)
        else:
            self.m = self._model(self.trees, False).fit(X2, y2, sample_weight=w2)
        return self

    def predict(self, X):
        return self.m.predict_proba(X)[:, 1]


def r2(y, q):
    return 1 - np.sum((y - q) ** 2) / np.sum((y - y.mean()) ** 2)


# ---------------------------------------------------------------- fitting

def fit_sets(d):
    pa = np.where((d.half == 0) & (d.status == "ok"))[0]
    order = sorted(pa, key=lambda i: C.sha("eval0-fit:" + d.rows[i]["key"]))
    fit = np.array(order[:FIT_MAX])
    val = np.array([C.sha("eval0-val:" + str(d.rows[i]["group"]))[0] & 3 == 0 for i in fit])
    return fit, val


def fit_all(X, y, val, log, tag):
    """The choices on the validation quarter, then each chosen model refitted on all of X."""
    tr = ~val
    out, choice = {}, {}
    t = time.time()
    m1 = Linear("material").fit(X, y)
    out["material"] = m1
    log(f"[{tag}] 1 material only: fitted ({time.time() - t:.0f}s, converged {m1.converged})")
    best = None
    for lam in LAMBDAS:
        m = Linear("tapered", lam).fit(X[tr], y[tr])
        s = r2(y[val], m.predict(X[val]))
        log(f"[{tag}] 2 tapered, lambda {lam:g}: validation R2 {s:.4f} (converged {m.converged})")
        if best is None or s > best[0]:
            best = (s, lam)
    choice["lambda"] = best[1]
    choice["val_r2_tapered"] = best[0]
    t = time.time()
    out["tapered"] = Linear("tapered", best[1]).fit(X, y)
    log(f"[{tag}] 2 tapered: lambda {best[1]:g} chosen, refitted ({time.time() - t:.0f}s)")
    bestg = None
    for leaves in (31, 127):
        t = time.time()
        g = GBM(leaves).fit(X[tr], y[tr], X[val], y[val])
        s = r2(y[val], g.predict(X[val]))
        log(f"[{tag}] 4 GBM, {leaves} leaves: {g.trees} trees by early stopping (its own 10 %), validation R2 {s:.4f} ({time.time() - t:.0f}s)")
        if bestg is None or s > bestg[0]:
            bestg = (s, leaves, g.trees)
    choice["leaves"], choice["trees"] = bestg[1], bestg[2]
    t = time.time()
    out["gbm"] = GBM(bestg[1], bestg[2]).fit(X, y)
    log(f"[{tag}] 4 GBM: {bestg[1]} leaves, {bestg[2]} trees, refitted ({time.time() - t:.0f}s)")
    t = time.time()
    e = EBM().fit(X[tr], y[tr])
    choice["val_r2_ebm"] = r2(y[val], e.predict(X[val]))
    log(f"[{tag}] 3 EBM on three quarters: validation R2 {choice['val_r2_ebm']:.4f} ({time.time() - t:.0f}s)")
    t = time.time()
    out["ebm"] = EBM().fit(X, y)
    log(f"[{tag}] 3 EBM refitted on all ({time.time() - t:.0f}s); load {os.getloadavg()}")
    choice["effects_model"] = "ebm" if choice["val_r2_ebm"] > choice["val_r2_tapered"] else "tapered"
    log(f"[{tag}] the evaluator for E (the higher validation R2 of 2 and 3): {choice['effects_model']}")
    return out, choice


def cmd_fit():
    d = load()
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    fit, val = fit_sets(d)
    log(f"fit set: {len(fit)} half-A population positions (game {np.sum(d.src[fit] == 'game')}, db {np.sum(d.src[fit] == 'db')}); "
        f"validation quarter {val.sum()}; {THREADS} threads; load {os.getloadavg()}")
    models, choice = fit_all(d.X[fit].astype(np.float64), d.y[fit], val, log, "main")
    pickle.dump({"models": models, "choice": choice, "fit_keys": [d.rows[i]["key"] for i in fit]}, open(OUT / "main.pkl", "wb"))
    # the secondary fit: the half-A Stockfish 18 slice
    s18 = np.where((d.half == 0) & d.in18)[0]
    val18 = np.array([C.sha("eval0-val:" + str(d.rows[i]["group"]))[0] & 3 == 0 for i in s18])
    log(f"secondary fit set: {len(s18)} half-A positions with Stockfish 18 labels; validation quarter {val18.sum()}")
    m18, c18 = fit_all(d.X[s18].astype(np.float64), d.y18[s18], val18, log, "sf18")
    pickle.dump({"models": m18, "choice": c18}, open(OUT / "sf18.pkl", "wb"))
    # the learning curve for 4
    for n in (25_000, 100_000):
        sub = fit[:n]
        vs = val[:n]
        g = GBM(choice["leaves"]).fit(d.X[sub][~vs], d.y[sub][~vs], d.X[sub][vs], d.y[sub][vs])
        g2 = GBM(choice["leaves"], g.trees).fit(d.X[sub], d.y[sub])
        pickle.dump(g2, open(OUT / f"gbm_{n}.pkl", "wb"))
        log(f"learning curve: GBM on the first {n} of the fit set, {g.trees} trees")
    (C.SCRATCH / "models_fit.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    {"fit": cmd_fit}[sys.argv[1]]()

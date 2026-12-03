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
# 1e-6 and 1e-5 added after the first fit chose the grid's edge, 1e-4 (report, "Decided"; cmd_refit_tapered)
LAMBDAS = (1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1)
THREADS = 4
MAX_TREES = 6000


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

    def fit(self, X, y, groups):
        """Each outer bag holds out 15 % of the groups (games / pawn-structure groups) for interpret's early stopping, both
        duplicated rows of a position on the same side. Its default (rows split at random) left a position's twin and its
        game in the held-out rows: the Stockfish 18 slice's EBM reached validation R2 0.18 that way, 0.50 by groups
        (report, "Decided")."""
        from interpret.glassbox import ExplainableBoostingClassifier
        n = len(y)
        X2 = np.vstack([X, X])
        y2 = np.concatenate([np.ones(n), np.zeros(n)])
        w2 = np.concatenate([y, 1 - y])
        g2 = np.concatenate([groups, groups])
        keep = w2 > 0
        rng = np.random.default_rng(self.seed)
        ug = np.unique(groups)
        bags = []
        for _ in range(8):
            held = rng.choice(ug, int(round(0.15 * len(ug))), replace=False)
            bags.append(np.where(np.isin(g2[keep], held), -1, 1).astype(np.int8))
        self.m = ExplainableBoostingClassifier(feature_names=K.INPUTS, interactions=10, outer_bags=8, n_jobs=THREADS,
                                               random_state=self.seed)
        self.m.fit(X2[keep], y2[keep], sample_weight=w2[keep], bags=np.stack(bags).T)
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
        """trees None: up to MAX_TREES on X, the number of trees chosen by the soft cross-entropy on (Xv, yv), the
        validation quarter, over the staged predictions; then refitted with that many trees. sklearn's own early
        stopping (its own 10 %) stopped at 450 trees while the validation quarter's R2 still rose (0.544 at 450, 0.622
        at 3,000: review/scratch/eval0/gbm_curve.out), so it is not used (report, "Decided")."""
        X2, y2, w2 = self._double(X, y)
        if self.trees is None:
            m = self._model(MAX_TREES, False).fit(X2, y2, sample_weight=w2)
            best, self.curve = None, []
            for k, p in enumerate(m.staged_predict_proba(Xv), 1):
                q = np.clip(p[:, 1], 1e-12, 1 - 1e-12)
                ce = -np.mean(yv * np.log(q) + (1 - yv) * np.log(1 - q))
                if k % 250 == 0:
                    self.curve.append((k, ce, r2(yv, q)))
                if best is None or ce < best[0]:
                    best = (ce, k)
            self.trees = best[1]
            self.m = m if self.trees == MAX_TREES else self._model(self.trees, False).fit(X2, y2, sample_weight=w2)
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


def fit_all(X, y, val, log, tag, groups):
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
    out["gbm"], cg = fit_gbm(X, y, val, log, tag)
    choice.update(cg)
    out["ebm"], choice["val_r2_ebm"] = fit_ebm(X, y, val, groups, log, tag)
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
    models, choice = fit_all(d.X[fit].astype(np.float64), d.y[fit], val, log, "main", d.group[fit])
    pickle.dump({"models": models, "choice": choice, "fit_keys": [d.rows[i]["key"] for i in fit]}, open(OUT / "main.pkl", "wb"))
    # the secondary fit: the half-A Stockfish 18 slice
    s18 = np.where((d.half == 0) & d.in18)[0]
    val18 = np.array([C.sha("eval0-val:" + str(d.rows[i]["group"]))[0] & 3 == 0 for i in s18])
    log(f"secondary fit set: {len(s18)} half-A positions with Stockfish 18 labels; validation quarter {val18.sum()}")
    m18, c18 = fit_all(d.X[s18].astype(np.float64), d.y18[s18], val18, log, "sf18", d.group[s18])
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


def cmd_refit_tapered():
    """The tapered model's choice redone over LAMBDAS (widened after the first fit chose its edge), in main.pkl and
    sf18.pkl; the other models are kept. Its lines are appended to models_fit.out."""
    d = load()
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    fit, val = fit_sets(d)
    s18 = np.where((d.half == 0) & d.in18)[0]
    val18 = np.array([C.sha("eval0-val:" + str(d.rows[i]["group"]))[0] & 3 == 0 for i in s18])
    log(f"refit-tapered: lambda grid widened to {', '.join(f'{x:g}' for x in LAMBDAS)}; load {os.getloadavg()}")
    for name, idx, v, y in (("main", fit, val, d.y), ("sf18", s18, val18, d.y18)):
        X, yy = d.X[idx].astype(np.float64), y[idx]
        saved = pickle.load(open(OUT / f"{name}.pkl", "rb"))
        best = None
        for lam in LAMBDAS:
            m = Linear("tapered", lam).fit(X[~v], yy[~v])
            s = r2(yy[v], m.predict(X[v]))
            log(f"[{name}] 2 tapered, lambda {lam:g}: validation R2 {s:.4f} (converged {m.converged})")
            if best is None or s > best[0]:
                best = (s, lam)
        ch = saved["choice"]
        ch["lambda"], ch["val_r2_tapered"] = best[1], best[0]
        saved["models"]["tapered"] = Linear("tapered", best[1]).fit(X, yy)
        ch["effects_model"] = "ebm" if ch["val_r2_ebm"] > ch["val_r2_tapered"] else "tapered"
        log(f"[{name}] 2 tapered: lambda {best[1]:g} chosen, refitted; the evaluator for E: {ch['effects_model']}")
        pickle.dump(saved, open(OUT / f"{name}.pkl", "wb"))
    with open(C.SCRATCH / "models_fit.out", "a") as f:
        f.write("\n".join(lines) + "\n")


def fit_ebm(X, y, val, groups, log, tag):
    t = time.time()
    e = EBM().fit(X[~val], y[~val], groups[~val])
    s = r2(y[val], e.predict(X[val]))
    log(f"[{tag}] 3 EBM on three quarters (bags by group): validation R2 {s:.4f} ({time.time() - t:.0f}s); "
        f"best rounds per bag {e.m.best_iteration_.tolist()}")
    t = time.time()
    e = EBM().fit(X, y, groups)
    log(f"[{tag}] 3 EBM refitted on all ({time.time() - t:.0f}s); load {os.getloadavg()}")
    return e, s


def fit_gbm(X, y, val, log, tag):
    choice, best = {}, None
    for leaves in (31, 127):
        t = time.time()
        g = GBM(leaves).fit(X[~val], y[~val], X[val], y[val])
        s = r2(y[val], g.predict(X[val]))
        log(f"[{tag}] 4 GBM, {leaves} leaves: {g.trees} trees of at most {MAX_TREES} chosen on the validation quarter "
            f"(soft cross-entropy), validation R2 {s:.4f} ({time.time() - t:.0f}s); every 250 trees (trees, CE, R2): "
            + "; ".join(f"{k} {ce:.4f} {q:.4f}" for k, ce, q in g.curve))
        if best is None or s > best[0]:
            best = (s, leaves, g.trees)
    choice["leaves"], choice["trees"], choice["val_r2_gbm"] = best[1], best[2], best[0]
    t = time.time()
    g = GBM(best[1], best[2]).fit(X, y)
    log(f"[{tag}] 4 GBM: {best[1]} leaves, {best[2]} trees, refitted ({time.time() - t:.0f}s); load {os.getloadavg()}")
    return g, choice


def cmd_refit_gbm():
    """The black box redone (trees chosen on the validation quarter, not sklearn's early stopping), in main.pkl and
    sf18.pkl, and the learning curve's two fits; the other models kept. Lines appended to models_fit.out."""
    d = load()
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    fit, val = fit_sets(d)
    s18 = np.where((d.half == 0) & d.in18)[0]
    val18 = np.array([C.sha("eval0-val:" + str(d.rows[i]["group"]))[0] & 3 == 0 for i in s18])
    log(f"refit-gbm: {THREADS} threads; load {os.getloadavg()}")
    for name, idx, v, y in (("main", fit, val, d.y), ("sf18", s18, val18, d.y18)):
        saved = pickle.load(open(OUT / f"{name}.pkl", "rb"))
        g, ch = fit_gbm(d.X[idx].astype(np.float64), y[idx], v, log, name)
        saved["models"]["gbm"] = g
        saved["choice"].update(ch)
        pickle.dump(saved, open(OUT / f"{name}.pkl", "wb"))
        if name == "main":
            leaves = ch["leaves"]
    for n in (25_000, 100_000):
        sub, vs = fit[:n], val[:n]
        t = time.time()
        g = GBM(leaves).fit(d.X[sub][~vs], d.y[sub][~vs], d.X[sub][vs], d.y[sub][vs])
        g2 = GBM(leaves, g.trees).fit(d.X[sub], d.y[sub])
        pickle.dump(g2, open(OUT / f"gbm_{n}.pkl", "wb"))
        log(f"learning curve: GBM on the first {n} of the fit set, {g.trees} trees ({time.time() - t:.0f}s)")
    with open(C.SCRATCH / "models_fit.out", "a") as f:
        f.write("\n".join(lines) + "\n")


def cmd_refit_ebm():
    """The EBM redone with its bags by group (EBM.fit), in main.pkl and sf18.pkl, the evaluator for E chosen again; the
    other models kept. Lines appended to models_fit.out."""
    d = load()
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)

    fit, val = fit_sets(d)
    s18 = np.where((d.half == 0) & d.in18)[0]
    val18 = np.array([C.sha("eval0-val:" + str(d.rows[i]["group"]))[0] & 3 == 0 for i in s18])
    log(f"refit-ebm: bags by group; {THREADS} threads; load {os.getloadavg()}")
    for name, idx, v, y in (("sf18", s18, val18, d.y18), ("main", fit, val, d.y)):
        saved = pickle.load(open(OUT / f"{name}.pkl", "rb"))
        e, s = fit_ebm(d.X[idx].astype(np.float64), y[idx], v, d.group[idx], log, name)
        ch = saved["choice"]
        saved["models"]["ebm"], ch["val_r2_ebm"] = e, s
        ch["effects_model"] = "ebm" if ch["val_r2_ebm"] > ch["val_r2_tapered"] else "tapered"
        log(f"[{name}] the evaluator for E (the higher validation R2 of 2 and 3): {ch['effects_model']}")
        pickle.dump(saved, open(OUT / f"{name}.pkl", "wb"))
        with open(C.SCRATCH / "models_fit.out", "a") as f:
            f.write("\n".join(lines) + "\n")
        lines.clear()


if __name__ == "__main__":
    # through the module, so that pickles name tools.eval0.models.<class>, not __main__.<class> (judge and diagnose load them)
    from tools.eval0 import models as _self
    {"fit": _self.cmd_fit, "refit-tapered": _self.cmd_refit_tapered, "refit-gbm": _self.cmd_refit_gbm,
     "refit-ebm": _self.cmd_refit_ebm}[sys.argv[1]]()

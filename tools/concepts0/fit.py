"""CONCEPTS-0 B5 and C3: the twins, then the additive model of the gap between two quiet lines (EXPLANATIONS.md "CONCEPTS-0", R, F). No engine.

    <venv with numpy>/python tools/concepts0/fit.py twins              # review/scratch/concepts0/twins.out, kept.json (his half A)
    <venv with numpy>/python tools/concepts0/fit.py fit his|lichess    # .work/xp/CONCEPTS-0/model_<corpus>.pkl, fit_<corpus>.out

y = the win-probability gap (the first line less the second), d = each concept's net difference at the two horizons. No intercept: a model that reads
the same with the lines swapped. R2 is against a zero gap, for the same reason.
"""
from __future__ import annotations

import json
import pickle
import sys
import time

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import numpy as np  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402

LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0)
PHASES = ("opening", "middlegame", "endgame")
BANDS = ((0.05, 0.10), (0.10, 0.20), (0.20, 9))
TWIN = 0.7
THREADS = 3


def fen4(fen: str) -> str:
    return " ".join(fen.split(" ")[:4])


def load(corpus: str) -> list[dict]:
    rows = [json.loads(x) for x in open(C.DATA / f"pairs_{corpus}.jsonl")]
    if corpus == "lichess":
        seen = C.DATA / "eval0_fens.json"
        if not seen.exists():
            mine = {fen4(r["fen"]) for r in rows}
            hit = set()
            for line in open(C.MAIN / ".work" / "eval0" / "cand.jsonl"):
                f = fen4(json.loads(line)["fen"])
                if f in mine:
                    hit.add(f)
            seen.write_text(json.dumps(sorted(hit)))
        drop = set(json.loads(seen.read_text()))
        n = len(rows)
        rows = [r for r in rows if fen4(r["fen"]) not in drop]
        print(f"lichess: {n - len(rows)} of {n} pairs dropped, their position in EVAL-0's candidate set")
    return rows


def is_m(r: dict, corpus: str) -> bool:
    """An M item: the played move (his, in his games) lost 0.05 or more to the best."""
    return r["kind"] == "bp" and r["y"] >= 0.05 and (corpus == "lichess" or r["his"])


def is_g(r: dict, corpus: str) -> bool:
    """A G item: the best move was played and the second stored line is 0.05 or more worse."""
    return r["kind"] == "b2" and r["y"] >= 0.05 and r["played"] == r["a"][0] and (corpus == "lichess" or r["his"])


def twins() -> None:
    import chess
    rows = [r for r in load("his") if r["half"] == 0]
    X = np.array([r["d"] for r in rows])
    step = max(1, len(rows) // 20000)
    lev = []
    for r in rows[::step]:
        b = chess.Board(r["fen"])
        me = b.turn
        for u in r["a"]:
            b.push_uci(u)
        lev.append(D.net(b, me))
    L = np.array(lev)
    with np.errstate(invalid="ignore", divide="ignore"):
        cd, cl = np.nan_to_num(np.corrcoef(X.T)), np.nan_to_num(np.corrcoef(L.T))
    z = json.loads((C.SCRATCH / "matter.json").read_text())
    pairs = sorted(((max(abs(cd[i, j]), abs(cl[i, j])), i, j) for i in range(len(D.NAMES)) for j in range(i) if max(abs(cd[i, j]), abs(cl[i, j])) >= TWIN), reverse=True)
    dropped: dict[str, str] = {}
    out = [f"CONCEPTS-0 redundancy: his half A, {len(rows)} quiet pairs (differences at the horizon), {len(L)} horizon boards (levels); |r| >= {TWIN} on either"]
    for r, i, j in pairs:
        a, b = D.NAMES[min(i, j)], D.NAMES[max(i, j)]
        za, zb = abs(z[a]["zA"]), abs(z[b]["zA"])
        line = f"  {a} / {b}: r of differences {cd[i, j]:+.3f}, of levels {cl[i, j]:+.3f}; |z| half A {za:.2f} / {zb:.2f}"
        if a in dropped or b in dropped:
            out.append(line + ": already settled")
            continue
        keep, lose = (a, b) if za >= zb - 0.5 else (b, a)
        dropped[lose] = keep
        out.append(line + f": {keep} kept, {lose} dropped")
    kept = [n for n in D.NAMES if n not in dropped]
    never = [n for k, n in enumerate(D.NAMES) if X[:, k].std() == 0]
    out.append(f"kept {len(kept)} of {len(D.NAMES)}: {', '.join(kept)}")
    out.append(f"never differing between two quiet lines: {', '.join(never) or 'none'}")
    print("\n".join(out))
    (C.SCRATCH / "twins.out").write_text("\n".join(out) + "\n")
    (C.SCRATCH / "kept.json").write_text(json.dumps({"kept": kept, "dropped": dropped}, indent=1))


# ---------------------------------------------------------------- the models

def design(rows: list[dict], kept: list[str]) -> np.ndarray:
    ix = [D.NAMES.index(n) for n in kept]
    X = np.array([r["d"] for r in rows], dtype=float)[:, ix]
    p = np.array([r["taper"] for r in rows])[:, None]
    return np.column_stack([X * p, X * (1 - p), [r["stm"] for r in rows]])


class Tapered:
    def __init__(self, lam):
        self.lam = lam

    def fit(self, Z, y, groups=None):
        self.sd = Z.std(0)
        self.sd[self.sd == 0] = 1
        A = Z / self.sd
        self.w = np.linalg.solve(A.T @ A / len(y) + self.lam * np.eye(A.shape[1]), A.T @ y / len(y)) / self.sd
        return self

    def terms(self, Z):
        return Z * self.w


class Ebm:
    def fit(self, Z, y, groups):
        from interpret.glassbox import ExplainableBoostingRegressor
        Z2, y2, g2 = np.vstack([Z, -Z]), np.concatenate([y, -y]), np.concatenate([groups, groups])
        rng = np.random.default_rng(C.SEED)
        ug = np.unique(groups)
        bags = [np.where(np.isin(g2, rng.choice(ug, int(round(0.15 * len(ug))), replace=False)), -1, 1).astype(np.int8) for _ in range(8)]
        self.m = ExplainableBoostingRegressor(interactions=0, outer_bags=8, n_jobs=THREADS, random_state=C.SEED)
        self.m.fit(Z2, y2, bags=np.stack(bags).T)
        return self

    def terms(self, Z):
        return (self.m.eval_terms(Z) - self.m.eval_terms(-Z)) / 2


class Box:
    """The ceiling: gradient boosting on the same inputs, averaged over both orientations. Never a source of claims."""

    def fit(self, Z, y, groups):
        from sklearn.ensemble import HistGradientBoostingRegressor
        rng = np.random.default_rng(C.SEED)
        ug = np.unique(groups)
        held = np.isin(groups, rng.choice(ug, len(ug) // 5, replace=False))
        Z2, y2 = np.vstack([Z[~held], -Z[~held]]), np.concatenate([y[~held], -y[~held]])
        m = HistGradientBoostingRegressor(learning_rate=0.05, max_iter=1500, min_samples_leaf=50, early_stopping=False, random_state=C.SEED).fit(Z2, y2)
        sse = [np.sum((y[held] - (a - b) / 2) ** 2) for a, b in zip(m.staged_predict(Z[held]), m.staged_predict(-Z[held]))]
        self.trees = int(np.argmin(sse)) + 1
        self.m = HistGradientBoostingRegressor(learning_rate=0.05, max_iter=self.trees, min_samples_leaf=50, early_stopping=False, random_state=C.SEED).fit(
            np.vstack([Z, -Z]), np.concatenate([y, -y]))
        return self

    def predict(self, Z):
        return (self.m.predict(Z) - self.m.predict(-Z)) / 2


def per_concept(T: np.ndarray, k: int) -> np.ndarray:
    """The two tapered terms of each concept summed; the last column is the side to move."""
    return np.column_stack([T[:, :k] + T[:, k:2 * k], T[:, -1]])


def r2(y, q):
    return 1 - np.sum((y - q) ** 2) / np.sum(y ** 2)


def boot(y, q, g):
    g = np.unique(g, return_inverse=True)[1]
    a, b = np.bincount(g, (y - q) ** 2), np.bincount(g, y ** 2)
    rng = np.random.default_rng(C.SEED)
    v = []
    for _ in range(C.N_BOOT):
        w = np.bincount(rng.integers(0, len(a), len(a)), minlength=len(a))
        v.append(1 - w @ a / (w @ b))
    return np.percentile(v, [2.5, 97.5])


def fit(corpus: str) -> None:
    t0 = time.time()
    kept = json.loads((C.SCRATCH / "kept.json").read_text())["kept"]
    rows = load(corpus)
    k = len(kept)
    Z, y = design(rows, kept), np.array([r["y"] for r in rows])
    key, half = np.array([r["key"] for r in rows]), np.array([r["half"] for r in rows])
    val = np.array([C.digest("concepts0-val:" + s)[0] % 4 == 0 for s in key])
    tr, va, A, B = (half == 0) & ~val, (half == 0) & val, half == 0, half == 1
    out = [f"CONCEPTS-0 C3, the fit, {corpus}: {len(rows)} quiet pairs ({A.sum()} half A, {va.sum()} of them the validation quarter; {B.sum()} half B), {k} concepts; load {C.load_avg()}"]
    best = max((r2(y[va], Tapered(lam).fit(Z[tr], y[tr]).terms(Z[va]).sum(1)), -i, lam) for i, lam in enumerate(LAMBDAS))
    rv = {"tapered": best[0]}
    e = Ebm().fit(Z[tr], y[tr], key[tr])
    rv["ebm"] = r2(y[va], e.terms(Z[va]).sum(1))
    out.append(f"validation R2 (half A): tapered {best[0]:.4f} at lambda {best[2]:g}; EBM {rv['ebm']:.4f}")
    models = {"tapered": Tapered(best[2]).fit(Z[A], y[A]), "ebm": Ebm().fit(Z[A], y[A], key[A])}
    box = Box().fit(Z[A], y[A], key[A])
    choice = "ebm" if rv["ebm"] > rv["tapered"] + 0.005 else "tapered"
    out.append(f"claims use: {choice} (the higher validation R2; within 0.005 the tapered); the box's trees {box.trees}")
    q = {n: m.terms(Z).sum(1) for n, m in models.items()} | {"box": box.predict(Z)}
    m_ = np.array([is_m(r, corpus) for r in rows])
    g_ = np.array([is_g(r, corpus) for r in rows])
    ph = np.array([r["phase"] for r in rows])
    sets = [("all pairs", B), ("M items", B & m_)] + [(f"M, {p}", B & m_ & (ph == p)) for p in PHASES] + \
           [(f"M, points lost {lo:.2f}-{'' if hi > 1 else f'{hi:.2f}'}", B & m_ & (y >= lo) & (y < hi)) for lo, hi in BANDS] + [("G items", B & g_)] + \
           [("M, no capture on either line", B & m_ & np.array([r["nocap"] for r in rows]))]
    out.append("half B, R2 against a zero gap [95 %, 1,000 game bootstraps]; r = Pearson with the gap")
    for name, s in sets:
        if s.sum() < 30:
            out.append(f"  {name}: {s.sum()} pairs, too few")
            continue
        cells = []
        for n in ("tapered", "ebm", "box"):
            lo, hi = boot(y[s], q[n][s], key[s])
            cells.append(f"{n} {r2(y[s], q[n][s]):+.3f} [{lo:+.3f}, {hi:+.3f}] r {np.corrcoef(y[s], q[n][s])[0, 1]:+.3f}")
        out.append(f"  {name:32s} n {s.sum():6d}: " + "; ".join(cells))
    T = models["tapered"]
    sd = np.array([r["d"] for r in rows])[A][:, [D.NAMES.index(n) for n in kept]].std(0)
    out.append("tapered weights (win-probability points per SD of the concept's net difference, all pieces on / few pieces; + = good for the side with more); 'against' = the sign disagrees with the plain meaning")
    for j in np.argsort(-np.maximum(abs(T.w[:k] * sd), abs(T.w[k:2 * k] * sd))):
        n = kept[j]
        want = -1 if n in D.HARM else 1
        bad = [w for w, s in (("full", T.w[j]), ("few", T.w[k + j])) if np.sign(s) == -want]
        out.append(f"  {n:20s} {100 * T.w[j] * sd[j]:+6.2f} / {100 * T.w[k + j] * sd[j]:+6.2f}{'   against: ' + ', '.join(bad) if bad else ''}")
    out.append(f"{time.time() - t0:.0f} s")
    print("\n".join(out))
    (C.SCRATCH / f"fit_{corpus}.out").write_text("\n".join(out) + "\n")
    from tools.concepts0 import fit as _self
    for m in (*models.values(), box):
        m.__class__ = getattr(_self, type(m).__name__)
    pickle.dump({"kept": kept, "choice": choice, "models": models}, open(C.DATA / f"model_{corpus}.pkl", "wb"))
    # each M and G item's shares, for reason.py (which runs in the app's venv, without numpy)
    G = per_concept(models[choice].terms(Z), k)
    with open(C.DATA / f"shares_{corpus}.jsonl", "w") as f:
        for i in np.where(m_ | g_)[0]:
            f.write(json.dumps({**rows[i], "set": "M" if m_[i] else "G", "g": dict(zip(kept, np.round(G[i, :k], 5).tolist())), "g_stm": round(float(G[i, -1]), 5)}) + "\n")


if __name__ == "__main__":
    twins() if sys.argv[1] == "twins" else fit(sys.argv[2])

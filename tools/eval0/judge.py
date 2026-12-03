"""EVAL-0 C: the evaluators judged on half B (EVAL.md "C"); the labels' agreement with Stockfish 18.

    python tools/eval0/judge.py > review/scratch/eval0/judge.out

Sets: J, the judge slice (half-B population positions with Stockfish 18 labels; the headline, judged on those labels); P, every
half-B population position against its own label; R, "every range": half-B positions outside the population (not in check:
decided, unstable, or with a winning capture) against their own labels. Intervals: bootstrap over groups, 2,000 resamples,
seed 20261202, paired across the models and the subsets.
"""
from __future__ import annotations

import json
import os
import pickle
import time

import numpy as np

from tools.eval0 import common as C
from tools.eval0 import concepts as K
from tools.eval0.data import load
from tools.eval0.models import OUT

NB = 2000
MODELS = ("material", "tapered", "ebm", "gbm")
LABEL = {"material": "1 material only", "tapered": "2 tapered sum", "ebm": "3 EBM", "gbm": "4 GBM (black box)"}


def boot_counts(groups: np.ndarray, rng) -> tuple[np.ndarray, np.ndarray]:
    ug, inv = np.unique(groups, return_inverse=True)
    G = len(ug)
    W = np.stack([np.bincount(rng.integers(0, G, G), minlength=G) for _ in range(NB)]).astype(np.float64)
    return W, inv


def gsum(v, inv, G):
    return np.bincount(inv, weights=v, minlength=G)


def table(title, idx, y, preds, groups, subsets, rng, models=MODELS):
    W, inv = boot_counts(groups[idx], rng)
    G = W.shape[1]
    print(f"\n## {title}")
    print("subset | n | " + " | ".join(f"{LABEL[m]}: RMSE, MAE, R2 [95 %]" + ("" if m == "material" else ", beyond material [95 %]")
                                       for m in models))
    for name, mask in subsets:
        mk = mask.astype(np.float64)
        n = mk.sum()
        if n < 30:
            print(f"{name} | {int(n)} | too few")
            continue
        yy = y[idx]
        ng, sy, sy2 = gsum(mk, inv, G), gsum(mk * yy, inv, G), gsum(mk * yy * yy, inv, G)
        Bn, Bsy, Bsy2 = W @ ng, W @ sy, W @ sy2
        sst = Bsy2 - Bsy ** 2 / np.maximum(Bn, 1)
        res = {}
        for m in models:
            e = yy - preds[m][idx]
            se2, sae = gsum(mk * e * e, inv, G), gsum(mk * np.abs(e), inv, G)
            point_r2 = 1 - se2.sum() / (sy2.sum() - sy.sum() ** 2 / n)
            br2 = 1 - (W @ se2) / sst
            res[m] = (np.sqrt(se2.sum() / n), sae.sum() / n, point_r2, br2)
        cells = []
        for m in models:
            rmse, mae, pr2, br2 = res[m]
            c = f"{rmse:.4f}, {mae:.4f}, {pr2:.3f} [{np.percentile(br2, 2.5):.3f}, {np.percentile(br2, 97.5):.3f}]"
            if m != "material":
                pm, bm = res["material"][2], res["material"][3]
                beyond = (pr2 - pm) / (1 - pm)
                bb = (br2 - bm) / (1 - bm)
                dl = br2 - bm
                noise = " WITHIN NOISE OF MATERIAL" if np.percentile(dl, 2.5) <= 0 <= np.percentile(dl, 97.5) else ""
                c += f", {beyond:.3f} [{np.percentile(bb, 2.5):.3f}, {np.percentile(bb, 97.5):.3f}]{noise}"
            cells.append(c)
        print(f"{name} | {int(n)} | " + " | ".join(cells))


def subsets_for(d, idx, y, a, bands=None):
    yy = y[idx]
    out = [("all", np.ones(len(idx), bool))]
    out += [(f"source {s}", d.src[idx] == s) for s in ("game", "db")]
    out += [(f"phase {p}", d.bphase[idx] == p) for p in ("opening", "middlegame", "endgame")]
    if bands is None:
        bands = [(a, 0.3, False), (0.3, 0.7, True), (0.7, 1 - a, True)]
    for lo, hi, inc in bands:
        m = (yy >= lo) & ((yy <= hi) if inc else (yy < hi))
        out.append((f"band [{lo:.2f}, {hi:.2f}{']' if inc else ')'}", m))
    return out


def sf18_cp() -> dict:
    """Stockfish 18's own score per key, in centipawns (mate as +-1000), read from sf18.jsonl, not inverted from WP."""
    out = {}
    for line in open(C.DATA / "sf18.jsonl"):
        s = json.loads(line)
        out[s["key"]] = s["cp18"] if s["cp18"] is not None else (1000 if s["mate18"] > 0 else -1000)
    return out


def agreement(d, idx, title, cp18_of):
    y, y18 = d.y[idx], d.y18[idx]
    print(f"\n## The labels against Stockfish 18 at depth 18: {title}")
    for s in ("game", "db", "all"):
        m = np.ones(len(idx), bool) if s == "all" else d.src[idx] == s
        a, b = y[m], y18[m]
        dif = np.abs(a - b)
        cp = np.array([d.rows[i]["cp"] if d.rows[i]["cp"] is not None else (1000 if d.rows[i]["mate"] > 0 else -1000)
                       for i in idx[m]])
        cp18 = np.array([cp18_of[d.rows[i]["key"]] for i in idx[m]])
        big = (np.abs(cp) >= 50) | (np.abs(cp18) >= 50)
        sign = np.mean(np.sign(cp[big]) == np.sign(cp18[big]))
        print(f"{s}: n {m.sum()}, Pearson r of WP {np.corrcoef(a, b)[0, 1]:.4f}, mean |dWP| {dif.mean():.4f}, "
              f"p90 |dWP| {np.percentile(dif, 90):.4f}, within 0.05 {np.mean(dif <= 0.05):.3f}, within 0.10 "
              f"{np.mean(dif <= 0.10):.3f}, sign agreement where either |cp| >= 50: {sign:.3f} (n {big.sum()}), "
              f"mean (label - SF18) WP {np.mean(a - b):+.4f}")
    dep = np.array([d.rows[i]["depth"] for i in idx if d.src[i] == "db"])
    if len(dep):
        print(f"database depths on this slice: min {dep.min()}, p10 {np.percentile(dep, 10):.0f}, median "
              f"{np.median(dep):.0f}, p90 {np.percentile(dep, 90):.0f}, max {dep.max()}")


def main():
    t0 = time.time()
    rng = np.random.default_rng(C.SEED)
    d = load()
    main_ = pickle.load(open(OUT / "main.pkl", "rb"))
    sec = pickle.load(open(OUT / "sf18.pkl", "rb"))
    print(f"# EVAL-0 C: the evaluators on half B (2026-12-02). a = {d.a:.2f}; choices: {main_['choice']}")
    print(f"secondary (Stockfish 18 half-A slice) choices: {sec['choice']}")
    J = np.where((d.half == 1) & (d.status == "ok") & d.in18)[0]
    P = np.where((d.half == 1) & (d.status == "ok"))[0]
    R = np.where((d.half == 1) & np.isin(d.status, ["winning_capture", "unstable", "decided"]))[0]
    A18 = np.where((d.half == 0) & d.in18)[0]
    cp18_of = sf18_cp()
    agreement(d, J, f"the judge slice (half B, {len(J)})", cp18_of)
    agreement(d, A18, f"the half-A slice ({len(A18)})", cp18_of)
    need = np.unique(np.concatenate([J, P, R]))
    X = d.X.astype(np.float64)
    pred = {m: np.full(len(d.y), np.nan) for m in MODELS}
    pred18 = {m: np.full(len(d.y), np.nan) for m in MODELS}
    for m in MODELS:
        pred[m][need] = main_["models"][m].predict(X[need])
        pred18[m][J] = sec["models"][m].predict(X[J])
    table("J: the judge slice, judged on Stockfish 18's labels (the headline)", J, d.y18, pred, d.group,
          subsets_for(d, J, d.y18, d.a), rng)
    table("J judged on the database's / games' own labels (the same positions)", J, d.y, pred, d.group,
          subsets_for(d, J, d.y, d.a), rng)
    table("P: every half-B population position, its own label", P, d.y, pred, d.group, subsets_for(d, P, d.y, d.a), rng)
    rb = [(0, 0.1, False), (0.1, 0.3, False), (0.3, 0.7, True), (0.7, 0.9, True), (0.9, 1.0, True)]
    sub_r = subsets_for(d, R, d.y, d.a, rb) + [(f"status {s}", d.status[R] == s) for s in ("winning_capture", "unstable", "decided")]
    table("R: every range, half B outside the population (not in check), its own label", R, d.y, pred, d.group, sub_r, rng)
    table("The secondary fit (fitted on the half-A Stockfish 18 slice), judged on J's Stockfish 18 labels", J, d.y18,
          pred18, d.group, subsets_for(d, J, d.y18, d.a), rng)
    print("\n## The learning curve of 4 (judged on J's Stockfish 18 labels)")
    for n in (25_000, 100_000):
        g = pickle.load(open(OUT / f"gbm_{n}.pkl", "rb"))
        q = g.predict(X[J])
        print(f"fit on {n}: R2 {1 - np.sum((d.y18[J] - q) ** 2) / np.sum((d.y18[J] - d.y18[J].mean()) ** 2):.4f}")
    q = pred["gbm"][J]
    print(f"fit on {len(main_['fit_keys'])}: R2 {1 - np.sum((d.y18[J] - q) ** 2) / np.sum((d.y18[J] - d.y18[J].mean()) ** 2):.4f}")
    # contributions on J
    # each concept's contribution per position: every half-B population position (P), saved; the table below on J
    full = {m: main_["models"][m].contrib(X[P]) / C.PAWN_UNIT for m in ("tapered", "ebm")}
    np.savez_compressed(C.DATA / "contrib_B.npz", keys=np.array([d.rows[i]["key"] for i in P]),
                        in_J=np.isin(P, J), tapered=full["tapered"].astype(np.float32), ebm=full["ebm"].astype(np.float32))
    print(f"\ncontributions saved for every half-B population position: {len(P)} (.work/eval0/contrib_B.npz)")
    print("\n## Each concept's mean |contribution| on J (pawn units; both sides' terms summed, then per side)")
    inJ = np.isin(P, J)
    con = {m: full[m][inJ] for m in full}
    print("concept | family | 2 tapered: both, White, Black | 3 EBM: both, White, Black")
    rows = []
    for k, n in enumerate(K.NAMES):
        cells = []
        for m in ("tapered", "ebm"):
            w, b = con[m][:, 2 * k], con[m][:, 2 * k + 1]
            cells.append((np.mean(np.abs(w + b)), np.mean(np.abs(w)), np.mean(np.abs(b))))
        rows.append((cells[1][0], n, cells))
    for _, n, cells in sorted(rows, reverse=True):
        print(f"{n} | {K.FAMILY[n]} | " + " | ".join(f"{a:.3f}, {b:.3f}, {c:.3f}" for a, b, c in cells))
    for m in ("tapered", "ebm"):
        print(f"{m}: side to move {np.mean(np.abs(con[m][:, 78])):.3f}" + (f"; the interactions together {np.mean(np.abs(con[m][:, 80])):.3f}" if m == "ebm" else ""))
    ebm = main_["models"]["ebm"].m
    inter = [" x ".join(K.INPUTS[f] for f in feats) for feats in ebm.term_features_ if len(feats) > 1]
    print("the EBM's interactions:", "; ".join(inter))
    print(f"\njudged in {time.time() - t0:.0f}s, load {os.getloadavg()}")


if __name__ == "__main__":
    main()

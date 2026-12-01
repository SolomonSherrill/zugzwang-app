"""MAIA-0 D: the strength ladder from the games (MAIA.md "D. Strength ladder", "Fit").

    .work/maia0/venv/bin/python tools/maia0/d_fit.py <games.jsonl> <out.md> [--reps 500]

Bradley-Terry / Elo by maximum likelihood over every game (a draw = half a win; P(i beats j) = 1/(1 + 10^((Rj-Ri)/400))),
anchored at Stockfish's UCI_Elo 1500 = 1500, with a weak Gaussian prior (mean 1500, sd 1000) on every other player so a
player who won or lost every game still has a finite rating. Intervals: 95% percentile over --reps bootstrap resamples of
the games, resampled within each pairing (the design kept). Writes a markdown table per mode: each setting's fitted
strength with its interval, the gap to the setting below with its interval, its score against each reference; the
slope of strength on the label (least squares over the settings 600-2600); and the size check.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import SEED  # noqa: E402
from tools.maia0.d_match import LADDER, REFS, SIZE_CHECK  # noqa: E402

ANCHOR = "sf:1500"
SCORE = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}


def fit(games: list[tuple[str, str, float]], players: list[str]) -> dict[str, float]:
    idx = {p: i for i, p in enumerate(players)}
    a = idx[ANCHOR]
    W = np.array([idx[g[0]] for g in games])
    B = np.array([idx[g[1]] for g in games])
    S = np.array([g[2] for g in games])
    k = math.log(10) / 400

    def full(x):
        r = np.insert(x, a, 1500.0)
        return r

    def nll(x):
        r = full(x)
        d = k * (r[W] - r[B])
        # log-likelihood of a fractional outcome s: s*log(sig(d)) + (1-s)*log(1-sig(d))
        ll = S * -np.logaddexp(0, -d) + (1 - S) * -np.logaddexp(0, d)
        prior = ((x - 1500.0) ** 2).sum() / (2 * 1000.0 ** 2)
        sig = 1 / (1 + np.exp(-d))
        g_r = np.zeros(len(players))
        resid = (S - sig) * k
        np.add.at(g_r, W, -resid)
        np.add.at(g_r, B, resid)
        grad = np.delete(g_r, a) + (x - 1500.0) / 1000.0 ** 2
        return -ll.sum() + prior, grad

    x0 = np.full(len(players) - 1, 1500.0)
    res = minimize(nll, x0, jac=True, method="L-BFGS-B")
    r = full(res.x)
    return {p: float(r[i]) for p, i in idx.items()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("games")
    ap.add_argument("out")
    ap.add_argument("--reps", type=int, default=500)
    a = ap.parse_args()
    rows = [json.loads(ln) for ln in open(a.games) if ln.strip()]
    games = [(g["w"], g["b"], SCORE[g["result"]]) for g in rows]
    players = sorted({p for g in games for p in g[:2]})
    point = fit(games, players)
    by_pair = defaultdict(list)
    for g in games:
        by_pair[tuple(sorted(g[:2]))].append(g)
    rng = random.Random(SEED)
    boots = []
    for _ in range(a.reps):
        sample = []
        for gl in by_pair.values():
            sample.extend(gl[rng.randrange(len(gl))] for _ in gl)
        boots.append(fit(sample, players))

    def ci(f):
        v = sorted(f(b) for b in boots)
        return v[int(0.025 * (len(v) - 1))], v[int(math.ceil(0.975 * (len(v) - 1)))]

    score = defaultdict(lambda: [0.0, 0])
    for w, b, s in games:
        score[(w, b)][0] += s
        score[(w, b)][1] += 1
        score[(b, w)][0] += 1 - s
        score[(b, w)][1] += 1
    adj = sum(1 for g in rows if g["how"] == "adjudicated")
    cap = sum(1 for g in rows if g["how"] == "ply cap")
    L = [f"# MAIA-0 D: the strength ladder ({len(rows):,} games; {adj:,} adjudicated, {cap:,} drawn at the ply cap)", "",
         f"Scale: Stockfish 18's UCI_Elo (limited strength), anchored at sf:1500 = 1500; {a.reps} bootstrap resamples within "
         "pairings; 95% intervals. The references' own fitted values show how well Stockfish's labels hold on this scale.", ""]
    L += ["## References", "", "| player | fitted | 95% interval | games |", "|---|---|---|---|"]
    for r in REFS:
        p = f"sf:{r}"
        if p in point:
            lo, hi = ci(lambda b, p=p: b[p])
            n = sum(1 for g in games if p in g[:2])
            L.append(f"| {p} | {point[p]:.0f} | {lo:.0f} to {hi:.0f} | {n} |")
    for t in ("t0", "t1"):
        mode = "argmax (temperature 0)" if t == "t0" else "sampling (temperature 1)"
        L += ["", f"## Maia-3 23M, {mode}", "",
              "| label | fitted | 95% interval | gap to the setting below | gap interval | " +
              " | ".join(f"score v sf:{r}" for r in REFS) + " |", "|---|---|---|---|---|" + "---|" * len(REFS)]
        xs, ys = [], []
        prev = None
        for lab in LADDER:
            p = f"maia:23m:{lab}:{t}"
            if p not in point:
                continue
            lo, hi = ci(lambda b, p=p: b[p])
            gap = gl = gh = None
            if prev:
                gap = point[p] - point[prev]
                gl, gh = ci(lambda b, p=p, q=prev: b[p] - b[q])
            sc = []
            for r in REFS:
                s, n = score[(p, f"sf:{r}")]
                sc.append(f"{s:g}/{n}" if n else "-")
            L.append(f"| {lab} | {point[p]:.0f} | {lo:.0f} to {hi:.0f} | " +
                     (f"{gap:+.0f} | {gl:+.0f} to {gh:+.0f}" if gap is not None else "- | -") + " | " + " | ".join(sc) + " |")
            xs.append(lab)
            ys.append(point[p])
            prev = p
        if len(xs) > 2:
            slope = np.polyfit(xs, ys, 1)[0]
            bs = []
            for b in boots:
                yy = [b[f"maia:23m:{x}:{t}"] for x in xs]
                bs.append(np.polyfit(xs, yy, 1)[0])
            bs.sort()
            L += ["", f"Slope of fitted strength on the label, 600-2600: {slope:.2f} points per label point "
                      f"(95% {bs[int(0.025 * (len(bs) - 1))]:.2f} to {bs[int(math.ceil(0.975 * (len(bs) - 1)))]:.2f})."]
    L += ["", "## Size check (argmax): fitted strength at the same label", "", "| label | 5M | 23M | 79M |", "|---|---|---|---|"]
    for lab in SIZE_CHECK:
        cells = []
        for s in ("5m", "23m", "79m"):
            p = f"maia:{s}:{lab}:t0"
            if p in point:
                lo, hi = ci(lambda b, p=p: b[p])
                cells.append(f"{point[p]:.0f} ({lo:.0f} to {hi:.0f})")
            else:
                cells.append("-")
        L.append(f"| {lab} | " + " | ".join(cells) + " |")
    Path(a.out).write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""FIX-1 C3: human think times, Maia-3's ponder head against a simple model, judged on real Lichess clocks.

Input: tools/fix1/movetime_maia.py's positions (MAIA-0's held-out games, its half B of the 2026-09 month, every 3rd game; the
game id and ply per position, so the set is exact). Split again by game (sha1 of the Lichess game id, its first byte's low bit):
every fit on half A (0), every figure on half B (1).
Think time t = the mover's clock two plies before - its clock after + the increment (Lichess clocks: whole seconds); the target
is y = log(t + 0.5).

- **Simple model:** least squares of y on the time control (log of base + 40 x increment), the clock left (log), the clock
  left as a share of the base, the move number (its first 10 apart: the opening's fast moves), Maia's top probability and its
  square; one residual spread per speed. A move's time: exp(mean + spread x a normal draw) - 0.5.
- **Ponder head:** Maia-3 23M's `fc_ponder` output o (no clock input: the published models take none) with a per-speed
  calibration fitted on half A (y on o, and on log o; the better on half A kept), one spread per speed. Without the per-speed
  calibration it cannot tell bullet from classical at all.

Judged on half B, by speed: the mean absolute error on y (the point prediction), the spread (the real y's standard deviation
against the sampled times'), the distance between the sampled and the real distributions (Kolmogorov-Smirnov, on y), and
instant replies (the share of think times of at most 1 s, real and sampled).

    .venv/bin/python tools/fix1/movetime_fit.py POSITIONS.jsonl > review/scratch/fix1/c_movetime.out
"""
import json
import math
import sys

import numpy as np

rows = [json.loads(l) for l in open(sys.argv[1])]
import hashlib
rows = [r for r in rows if r["think"] is not None and r["think"] >= 0 and r["before"] > 0]
for r in rows:
    r["half"] = hashlib.sha1(r["g"].encode()).digest()[0] & 1
SPEEDS = ("bullet", "blitz", "rapid", "classical")


def feats(r):
    scale = r["base"] + 40 * r["inc"]
    mv = r["ply"] // 2 + 1
    return [1.0, math.log(scale), math.log(r["before"] + 1), r["before"] / max(r["base"], 1), min(mv, 40) / 40,
            1.0 if mv <= 10 else 0.0, r["top"], r["top"] ** 2]


def y(r):
    return math.log(r["think"] + 0.5)


A = [r for r in rows if r["half"] == 0]
B = [r for r in rows if r["half"] == 1]
print(f"# FIX-1 C3: positions {len(rows)} (half A {len(A)}, half B {len(B)}), games {len({r['g'] for r in rows})}")
XA = np.array([feats(r) for r in A]); yA = np.array([y(r) for r in A])
beta, *_ = np.linalg.lstsq(XA, yA, rcond=None)
print("# simple model's coefficients (const, log scale, log clock, clock share, move/40, move<=10, top, top^2):",
      " ".join(f"{b:.4f}" for b in beta))
QS = np.linspace(0, 1, 41)
res_q = {}
for s in SPEEDS:
    idx = [i for i, r in enumerate(A) if r["speed"] == s]
    if idx:
        res_q[s] = np.quantile(yA[idx] - XA[idx] @ beta, QS)
sd_simple = {s: float(np.std(yA[[i for i, r in enumerate(A) if r["speed"] == s]] - XA[[i for i, r in enumerate(A) if r["speed"] == s]] @ beta))
             for s in SPEEDS if any(r["speed"] == s for r in A)}
# the head, calibrated per speed on half A
cal = {}
for s in SPEEDS:
    As = [r for r in A if r["speed"] == s]
    if len(As) < 50:
        continue
    ys = np.array([y(r) for r in As])
    best = None
    for form in ("o", "log o"):
        o = np.array([r["ponder"] if form == "o" else math.log(max(r["ponder"], 1e-4)) for r in As])
        X = np.stack([np.ones_like(o), o], 1)
        b, *_ = np.linalg.lstsq(X, ys, rcond=None)
        err = float(np.mean(np.abs(ys - X @ b)))
        if best is None or err < best[0]:
            best = (err, form, b, float(np.std(ys - X @ b)))
    cal[s] = best
    print(f"# head calibration {s}: y = {best[2][0]:.4f} + {best[2][1]:.4f} x {best[1]}  (half A MAE {best[0]:.4f})")

rng = np.random.default_rng(20261202)


def ks(a, b):
    a, b = np.sort(a), np.sort(b)
    grid = np.concatenate([a, b])
    return float(np.max(np.abs(np.searchsorted(a, grid, side="right") / len(a) - np.searchsorted(b, grid, side="right") / len(b))))


print("\n# half B, by speed: n; MAE on log(t+0.5); sd of y real / sampled; KS(sampled, real); instant (t <= 1 s) real / sampled;"
      " median t real / sampled (s)")
print(f"{'speed':10s} {'model':7s} {'n':>6s} {'MAE':>7s} {'sd real':>8s} {'sd smp':>7s} {'KS':>6s} {'inst real':>9s} {'inst smp':>8s} {'med real':>8s} {'med smp':>8s}")
summary = {}
for s in SPEEDS:
    Bs = [r for r in B if r["speed"] == s]
    if len(Bs) < 50 or s not in cal:
        continue
    ys = np.array([y(r) for r in Bs])
    t_real = np.array([r["think"] for r in Bs])
    for model in ("simple", "simpleQ", "head"):
        if model in ("simple", "simpleQ"):
            mu = np.array([feats(r) for r in Bs]) @ beta
            sd = sd_simple[s]
        else:
            err, form, b, sd = cal[s]
            o = np.array([r["ponder"] if form == "o" else math.log(max(r["ponder"], 1e-4)) for r in Bs])
            mu = b[0] + b[1] * o
        if model == "simpleQ":       # the residual drawn from half A's own residual quantiles (its skew and its instant mass)
            smp_y = mu + np.interp(rng.random(len(mu)), QS, res_q[s])
        else:
            smp_y = mu + sd * rng.standard_normal(len(mu))
        smp_t = np.maximum(np.exp(smp_y) - 0.5, 0.0)
        mae = float(np.mean(np.abs(ys - mu)))
        summary.setdefault(s, {})[model] = mae
        print(f"{s:10s} {model:7s} {len(Bs):6d} {mae:7.4f} {np.std(ys):8.4f} {np.std(smp_y):7.4f} {ks(smp_y, ys):6.3f} "
              f"{np.mean(t_real <= 1):9.3f} {np.mean(smp_t <= 1):8.3f} {np.median(t_real):8.1f} {np.median(smp_t):8.1f}")
wins = {s: min((m for m in v if m != "simpleQ"), key=v.get) for s, v in summary.items()}
print("\n# the better by MAE on half B, per speed:", wins)
print("# shipped constants (simple model): BETA =", [round(float(b), 6) for b in beta], "SD =", {k: round(v, 4) for k, v in sd_simple.items()})
print("# residual quantiles (simpleQ), 41 per speed at 0, 0.025, ..., 1:")
for s, q in res_q.items():
    print(f"#   {s}: {[round(float(v), 4) for v in q]}")

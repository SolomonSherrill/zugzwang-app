"""EVAL-0 D: where the evaluator misses, and whether its credit is stable (EVAL.md "D").

    python tools/eval0/diagnose.py refits      # the bootstrap refits (models 2 and 3), saved under .work/eval0/models/
    python tools/eval0/diagnose.py run         # everything else; prints review/scratch/eval0/diagnose.out's text
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import time
from collections import Counter
from multiprocessing import Pool

import chess
import chess.engine
import numpy as np

from tools.eval0 import candidates as CA
from tools.eval0 import common as C
from tools.eval0 import concepts as K
from tools.eval0.data import load
from tools.eval0.models import EBM, OUT, Linear, sigmoid
from zugzwang.positional import context as Cx

N_REFIT = {"tapered": 20, "ebm": 10}
REFIT_ROWS = 100_000
N_PERTURB = 2000
WORKERS = 4


def judge_slice(d):
    return np.where((d.half == 1) & (d.status == "ok") & d.in18)[0]


# ---------------------------------------------------------------- refits

def group_bootstrap(keys_groups, rng, rows=REFIT_ROWS):
    groups = {}
    for i, g in enumerate(keys_groups):
        groups.setdefault(g, []).append(i)
    glist = list(groups.values())
    out = []
    while len(out) < rows:
        out += glist[rng.integers(len(glist))]
    return np.array(out[:rows])


def cmd_refits():
    d = load()
    main_ = pickle.load(open(OUT / "main.pkl", "rb"))
    idx = {r["key"]: i for i, r in enumerate(d.rows)}
    fit = np.array([idx[k] for k in main_["fit_keys"]])
    X, y = d.X[fit].astype(np.float64), d.y[fit]
    grp = d.group[fit]
    kinds = sys.argv[2:] or list(N_REFIT)
    for kind in kinds:
        for b in range(N_REFIT[kind]):
            if (OUT / f"refit_{kind}_{b}.pkl").exists():          # resumable: each refit's draw is its own
                print(f"refit {kind} {b}: kept (already fitted)", flush=True)
                continue
            t = time.time()
            rng = np.random.default_rng([C.SEED, list(N_REFIT).index(kind), b])   # each refit's own draw: kinds run apart
            s = group_bootstrap(grp, rng)
            m = Linear("tapered", main_["choice"]["lambda"]).fit(X[s], y[s]) if kind == "tapered" else EBM(C.SEED + b).fit(X[s], y[s], grp[s])
            pickle.dump(m, open(OUT / f"refit_{kind}_{b}.pkl", "wb"))
            print(f"refit {kind} {b}: {len(s)} rows, {time.time() - t:.0f}s, load {os.getloadavg()[0]:.1f}", flush=True)


def refits(kind):
    return [pickle.load(open(OUT / f"refit_{kind}_{b}.pkl", "rb")) for b in range(N_REFIT[kind])]


# ---------------------------------------------------------------- board work in a pool

_eng = None


def _init(engine=False):
    global _eng
    os.nice(5)
    if engine:
        _eng = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
        _eng.configure({"Threads": 1, "Hash": 64})


def _board_facts(fen):
    b = chess.Board(fen)
    nb = b.copy(stack=False)
    nb.push(chess.Move.null())
    fl = Cx.tactical_flags(nb) if not b.is_check() else {"T1": False, "T2": False, "T3": False}
    return CA.values(b), CA.material_class(b), fl


def _mirror_vecs(fen):
    b = chess.Board(fen)
    m = K.vector(b.mirror())
    f = None
    if not b.castling_rights:
        f = K.vector(b.transform(chess.flip_horizontal))
    return m, f


def _perturb(arg):
    fen, seed = arg
    rnd = np.random.default_rng(seed)
    b = chess.Board(fen)
    opts = []
    for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        for c in (chess.WHITE, chess.BLACK):
            for s in b.pieces(pt, c):
                for t in chess.scan_forward(b.attacks_mask(s) & ~b.occupied):
                    opts.append((s, t))
    rnd.shuffle(opts)
    for s, t in opts[:12]:
        p = b.copy(stack=False)
        p.set_piece_at(t, p.remove_piece_at(s))
        p.ep_square = None
        p.castling_rights = p.clean_castling_rights()
        if not p.is_valid() or p.is_check() or Cx.best_see(p) >= 1:
            continue
        i0 = _eng.analyse(b, chess.engine.Limit(depth=12), game=object())["score"].white()
        i1 = _eng.analyse(p, chess.engine.Limit(depth=12), game=object())["score"].white()
        w0, w1 = C.wp_white(i0.score(), i0.mate()), C.wp_white(i1.score(), i1.mate())
        return {"fen": fen, "pfen": p.fen(), "move": chess.square_name(s) + chess.square_name(t), "dwp": w1 - w0,
                "vec": K.vector(p)}
    return None


# ---------------------------------------------------------------- the report

def cmd_run():
    t0 = time.time()
    d = load()
    main_ = pickle.load(open(OUT / "main.pkl", "rb"))
    M = main_["models"]
    J = judge_slice(d)
    X = d.X.astype(np.float64)
    XJ, yJ = X[J], d.y18[J]
    fensJ = [d.rows[i]["fen"] for i in J]
    print(f"# EVAL-0 D (2026-12-02): the judge slice J, {len(J)} positions; Stockfish 18 labels. {WORKERS} workers, nice 5.")
    with Pool(WORKERS, initializer=_init) as pool:
        facts = pool.map(_board_facts, fensJ, chunksize=64)
    cand = np.array([f[0] for f in facts])
    mclass = np.array([f[1] for f in facts])
    flags = [f[2] for f in facts]
    q = {m: M[m].predict(XJ) for m in ("material", "tapered", "ebm", "gbm")}
    names = list(CA.CANDIDATES)
    # ---- 1. the misses
    fit_keys = main_["fit_keys"]
    idx = {r["key"]: i for i, r in enumerate(d.rows)}
    fit = np.array([idx[k] for k in fit_keys])
    with Pool(WORKERS, initializer=_init) as pool:
        cand_fit = np.array(pool.map(CA.values, [chess.Board(d.rows[i]["fen"]) for i in fit], chunksize=256))
    from sklearn.ensemble import HistGradientBoostingRegressor
    l3_fit = M["ebm"].logit(X[fit])
    yf = np.clip(d.y[fit], 1e-4, 1 - 1e-4)
    resid = np.log(yf / (1 - yf)) - l3_fit
    l3 = M["ebm"].logit(XJ)
    for model in ("ebm", "gbm"):
        err = np.abs(q[model] - yJ)
        k = int(np.ceil(0.02 * len(J)))
        miss = np.zeros(len(J), bool)
        miss[np.argsort(-err)[:k]] = True
        print(f"\n## Misses of {model}: the {k} positions of J (2 %) with the largest |prediction - label|; "
              f"their |error| from {err[miss].min():.3f} to {err[miss].max():.3f} (all of J: mean {err.mean():.3f})")

        def grouped(title, cats):
            cats = np.asarray(cats)
            print(f"{title}: " + "; ".join(
                f"{c} {np.sum(miss & (cats == c))}/{k} (rest {np.mean(cats[~miss] == c):.3f})"
                for c, _ in Counter(cats[miss]).most_common()))

        grouped("phase", d.bphase[J])
        grouped("source", d.src[J])
        grouped("sign (the model rates White too high / too low)", np.where(q[model] > yJ, "too high", "too low"))
        grouped("band (Stockfish 18 WP)", np.array(["below 0.3", "0.3 to 0.7", "above 0.7"])[np.digitize(yJ, [0.3, 0.7])])
        grouped("material", mclass)
        for t in ("T1", "T2", "T3"):
            grouped(f"tactics flag {t} for the side not to move", np.array([str(f[t]) for f in flags]))
        print("candidate | fires on misses | rate on misses | rate on the rest | lift | gain on J (SSE fall) | gain on the misses")
        rows = []
        for j, n in enumerate(names):
            fires = cand[:, j] != 0
            rm, rr = fires[miss].mean(), fires[~miss].mean()
            g = HistGradientBoostingRegressor(max_iter=50, random_state=C.SEED).fit(
                cand_fit[:, j:j + 1], resid)   # the candidate alone (EVAL.md D 1)
            q2 = sigmoid(l3 + g.predict(cand[:, j:j + 1]))
            base = q["ebm"]
            gain = np.sum((base - yJ) ** 2) - np.sum((q2 - yJ) ** 2)
            gm = np.sum((base[miss] - yJ[miss]) ** 2) - np.sum((q2[miss] - yJ[miss]) ** 2)
            rows.append((gain, n, fires[miss].sum(), rm, rr, gm))
        for gain, n, fm, rm, rr, gm in sorted(rows, reverse=True):
            print(f"{n} | {fm} | {rm:.3f} | {rr:.3f} | {(rm / rr if rr else float('inf')):.2f} | {gain:+.3f} | {gm:+.3f}")
        g = HistGradientBoostingRegressor(max_iter=50, random_state=C.SEED).fit(cand_fit, resid)
        q2 = sigmoid(l3 + g.predict(cand))
        sst = np.sum((yJ - yJ.mean()) ** 2)
        print(f"all ten together: J's R2 for model 3 {1 - np.sum((q['ebm'] - yJ) ** 2) / sst:.4f} -> "
              f"{1 - np.sum((q2 - yJ) ** 2) / sst:.4f}")
        print("the 15 worst, as they stand:")
        for i in np.argsort(-err)[:15]:
            print(f"  {d.rows[J[i]]['key']} | {fensJ[i]} | SF18 {yJ[i]:.3f}, label {d.y[J[i]]:.3f}, {model} {q[model][i]:.3f} | "
                  f"{d.bphase[J[i]]}, {mclass[i]} | " + ", ".join(f"{n} {cand[i, j]:g}" for j, n in enumerate(names) if cand[i, j]))
    # ---- 2a. the bootstrap refits
    print("\n## Stability under bootstrap refits (each on a group bootstrap of 100,000 half-A fit positions)")
    for kind in ("tapered", "ebm"):
        R = refits(kind)
        con = np.stack([r.contrib(XJ)[:, :78] / C.PAWN_UNIT for r in R])          # (refits, n, 78)
        both = con[:, :, 0::2] + con[:, :, 1::2]                                    # (refits, n, 39)
        mabs = np.abs(both).mean(1)                                                   # (refits, 39)
        mainc = M[kind].contrib(XJ)[:, :78] / C.PAWN_UNIT
        main_both = mainc[:, 0::2] + mainc[:, 1::2]
        print(f"\n### {kind}: {len(R)} refits. concept | main fit's mean |contribution| | refits: mean, SD, CV | "
              f"median correlation of per-position contributions between refits")
        order = np.argsort(-np.abs(main_both).mean(0))
        for c in order:
            cors = []
            for i in range(len(R)):
                for j in range(i + 1, len(R)):
                    a, b = both[i, :, c], both[j, :, c]
                    if a.std() > 0 and b.std() > 0:
                        cors.append(np.corrcoef(a, b)[0, 1])
            mc = np.median(cors) if cors else float("nan")
            print(f"{K.NAMES[c]} | {np.abs(main_both[:, c]).mean():.3f} | {mabs[:, c].mean():.3f}, {mabs[:, c].std():.3f}, "
                  f"{mabs[:, c].std() / max(mabs[:, c].mean(), 1e-9):.2f} | {mc:.3f}")
        # 2d. trading credit: the plan's rule (each concept's mean contribution on J, signed, correlated across refits),
        # then the same on mean |contribution| beside it; every pair listed
        msig = both.mean(1)                                                           # (refits, 39)
        for label, A in (("mean contribution (the plan's rule)", msig), ("mean |contribution|", mabs)):
            cc = np.corrcoef(A.T)
            pairs = [(cc[i, j], i, j) for i in range(39) for j in range(i + 1, 39) if cc[i, j] <= -0.5]
            print(f"{kind}: concept pairs whose credit trades across refits (correlation of {label} <= -0.5): "
                  f"{len(pairs)}, all listed")
            for r_, i, j in sorted(pairs):
                print(f"  {K.NAMES[i]} / {K.NAMES[j]}: r {r_:.2f}; SD {A[:, i].std():.3f} and {A[:, j].std():.3f}, "
                      f"of their sum {(A[:, i] + A[:, j]).std():.3f}")
    Xf = X[fit][:, :78]
    sd = Xf.std(0)
    ok = sd > 0
    cr = np.corrcoef(Xf[:, ok].T)
    cols = [K.INPUTS[i] for i in np.where(ok)[0]]
    hi = [(cr[i, j], cols[i], cols[j]) for i in range(len(cols)) for j in range(i + 1, len(cols)) if abs(cr[i, j]) >= 0.7]
    print(f"\ninputs whose values correlate at |r| >= 0.7 on the fit set: {len(hi)}")
    for r_, a, b in sorted(hi, key=lambda t: -abs(t[0])):
        print(f"  {a} / {b}: r {r_:+.2f}")
    # ---- 2b. small irrelevant changes
    rng = np.random.default_rng(C.SEED)
    order = rng.permutation(len(J))
    args = [(fensJ[i], int(C.SEED + i)) for i in order[:6000]]
    kept = []
    t = time.time()
    with Pool(WORKERS, initializer=_init, initargs=(True,)) as pool:
        for r in pool.imap(_perturb, args, chunksize=16):
            if r is not None:
                kept.append(r)
    irr = [r for r in kept if abs(r["dwp"]) <= 0.02]
    irr = irr[:N_PERTURB]
    print(f"\n## Small irrelevant changes: {len(args)} positions tried, {len(kept)} with a legal quiet move of a piece, "
          f"{len(irr)} kept (Stockfish 18 depth 12 |dWP| <= 0.02); {time.time() - t:.0f}s, load {os.getloadavg()}")
    Xo = np.array([K.vector(chess.Board(r["fen"])) for r in irr], dtype=np.float64)
    Xp = np.array([r["vec"] for r in irr], dtype=np.float64)
    for m in ("material", "tapered", "ebm", "gbm"):
        dq = np.abs(M[m].predict(Xp) - M[m].predict(Xo))
        print(f"{m}: |dWP| > 0.02 on {np.mean(dq > 0.02):.3f}, > 0.05 on {np.mean(dq > 0.05):.3f}; mean {dq.mean():.4f}")
    for m in ("tapered", "ebm"):
        dc = (M[m].contrib(Xp)[:, :78] - M[m].contrib(Xo)[:, :78]) / C.PAWN_UNIT
        dcb = np.abs(dc[:, 0::2] + dc[:, 1::2]).mean(0)
        top = np.argsort(-dcb)[:10]
        print(f"{m}: the concepts that move most (mean |d contribution|, pawns): " +
              ", ".join(f"{K.NAMES[c]} {dcb[c]:.3f}" for c in top))
    with open(C.SCRATCH / "perturb.set.txt", "w") as f:
        for r in irr:
            f.write(f"{r['fen']}\t{r['move']}\t{r['dwp']:+.4f}\n")
    # ---- 2c. mirrored positions
    with Pool(WORKERS, initializer=_init) as pool:
        mv = pool.map(_mirror_vecs, fensJ, chunksize=64)
    Xm = np.array([v[0] for v in mv], dtype=np.float64)
    fl = [i for i, v in enumerate(mv) if v[1] is not None]
    Xh = np.array([mv[i][1] for i in fl], dtype=np.float64)
    print(f"\n## Mirrored positions: J colour-flipped ({len(J)}); the left-right flip for the {len(fl)} with no castling right")
    for m in ("material", "tapered", "ebm", "gbm"):
        s = np.abs(M[m].predict(XJ) + M[m].predict(Xm) - 1)
        h = np.abs(M[m].predict(XJ[fl]) - M[m].predict(Xh))
        print(f"{m}: colour flip |q(x) + q(x') - 1| mean {s.mean():.4f}, p99 {np.percentile(s, 99):.4f}, max {s.max():.4f}; "
              f"left-right |q(x) - q(x')| mean {h.mean():.4f}, max {h.max():.4f}")
    for m in ("tapered", "ebm"):
        c0 = M[m].contrib(XJ)[:, :78] / C.PAWN_UNIT
        c1 = M[m].contrib(Xm)[:, :78] / C.PAWN_UNIT
        asym = np.abs((c0[:, 0::2] + c0[:, 1::2]) + (c1[:, 0::2] + c1[:, 1::2])).mean(0)
        top = np.argsort(-asym)[:10]
        print(f"{m}: per concept mean |c(x) + c(x')| (pawns; 0 when symmetric), the largest: " +
              ", ".join(f"{K.NAMES[c]} {asym[c]:.3f}" for c in top))
        stm = np.abs(M[m].contrib(XJ)[:, 78] + M[m].contrib(Xm)[:, 78]).mean() / C.PAWN_UNIT
        print(f"{m}: the side-to-move term's mean |c(x) + c(x')| {stm:.3f}")
    print(f"\nD ran in {time.time() - t0:.0f}s; load {os.getloadavg()}")


if __name__ == "__main__":
    {"refits": cmd_refits, "run": cmd_run}[sys.argv[1]]()

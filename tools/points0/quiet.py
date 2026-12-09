"""POINTS-0 B, within the quiet share (N5.2, exploratory, said as such): what changed between the best and the played line in EVAL-0's
39 concepts (`zugzwang/core/move_effects/concepts.py`, holding POS-1 and POS-2's positional features). No engine.

    python tools/points0/quiet.py        # review/scratch/points0/b_quiet.out

K8 moves (the first assignment) with L >= 0.05 (the focal set) and, as the baseline, K8 moves with L < 0.02. Two boards: after the
best move and the best line's next stored move; after his move and the opponent's stored reply. Each concept his value minus the
opponent's; d = best's - played's. Per concept and family: the share of moves with d > 0 and d < 0, net = the first less the second,
and the loss-weighted mean d; a game bootstrap (N4) on net.
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from tools.points0 import common as C  # noqa: E402

FOCAL, BASE = 0.05, 0.02


#: the concepts that count a harm to the side (more of it is worse for him): their sign is turned for the oriented figures
HARM = frozenset({"isolated", "doubled", "backward", "islands", "bad_bishop", "restricted", "king_open_files", "king_attackers",
                  "zone_attacked", "king_stuck", "loose", "hanging", "attacked_by_lesser", "holes"})


def two_boards(m: dict):
    import chess
    b = chess.Board(m["fen"])
    me = b.turn
    best = b.copy()
    if not m["best"]:
        return None
    best.push_uci(m["best"])
    pv = m["pv"]
    if len(pv) >= 2 and pv[0] == m["best"]:
        mv = chess.Move.from_uci(pv[1])
        if mv in best.legal_moves:
            best.push(mv)
    two = 2 if best.ply() - b.ply() == 2 else 1
    played = b.copy()
    played.push_uci(m["played"])
    if m["reply"]:
        mv = chess.Move.from_uci(m["reply"][0])
        if mv in played.legal_moves:
            played.push(mv)
    one_ply = two == 1 or played.ply() - b.ply() == 1
    return me, best, played, one_ply


def diff(m: dict):
    from zugzwang.core.move_effects import concepts as K
    got = two_boards(m)
    if got is None:
        return None
    me, best, played, one_ply = got
    out = []
    for _, _, f in K.CONCEPTS:
        vb = float(f(best, me)[0]) - float(f(best, not me)[0])
        vp = float(f(played, me)[0]) - float(f(played, not me)[0])
        out.append(vb - vp)
    return {"key": m["key"], "ply": m["ply"], "L": m["L"], "set": "focal" if m["L"] >= FOCAL else "base", "d": out, "one_ply": one_ply}


def main() -> int:
    from zugzwang.core.move_effects import concepts as K
    todo = []
    from collections import Counter
    same = Counter()
    for line in gzip.open(C.MOVES, "rt"):
        m = json.loads(line)
        # N5.2' (amended 2026-12-09 after the checker's round 1): a move that was the best move is left out (both boards are then
        # the same position, d = 0 on every concept by construction); counted below
        if m["kind"] == "quiet" and (m["L"] >= FOCAL or m["L"] < BASE):
            if m["played"] == m["best"]:
                same[("focal" if m["L"] >= FOCAL else "base")] += 1
                continue
            todo.append(m)
    t0 = time.time()
    print(f"quiet: {len(todo)} moves, {C.WORKERS} workers, load {C.load_avg()}", flush=True)
    rows = []
    with ProcessPoolExecutor(C.WORKERS) as ex:
        for r in ex.map(diff, todo, chunksize=200):
            if r is not None:
                rows.append(r)
    dt = time.time() - t0
    out = [f"POINTS-0 B, the quiet share's concepts: EXPLORATORY (N5.2), no finding is drawn from it. {len(rows)} moves "
           f"(K8, played not the best move): focal L >= {FOCAL} {sum(r['set'] == 'focal' for r in rows)}, baseline L < {BASE} "
           f"{sum(r['set'] == 'base' for r in rows)}; {dt:.0f} s at {C.WORKERS} processes, load {C.load_avg()}.",
           "d = the concept (his value minus the opponent's) after the best line's two plies, less the same after his move and the "
           "opponent's reply: d > 0 = more of the concept for him (against the opponent) in the best line. For a harm concept (the "
           "list on the 'Oriented' line below) d > 0 means the best line had more of the harm. net = share of d > 0 less share of d < 0, with a game bootstrap (1,000, seed 20261209).",
           f"Left out (N5.2'): K8 moves that were the best move (his move and the best are the same move; the boards differ only by "
           f"the stored continuation): focal {same['focal']}, baseline "
           f"{same['base']}. Moves where the best line has no second stored ply or there is no stored reply are measured on a "
           f"one-ply board on that side: {sum(r['one_ply'] for r in rows)} (focal {sum(r['one_ply'] for r in rows if r['set'] == 'focal')}).",
           "Oriented: the harm concepts' sign turned (" + ", ".join(sorted(HARM)) + "), so 'better' = the best line better for "
           "him on the concept. Every share and mean has a game bootstrap (1,000, seed 20261209) in brackets."]
    rng = np.random.default_rng(C.SEED)
    for which in ("focal", "base"):
        rs = [r for r in rows if r["set"] == which]
        keys = sorted({r["key"] for r in rs})
        ki = {k: i for i, k in enumerate(keys)}
        D = np.array([r["d"] for r in rs])
        Lw = np.array([r["L"] for r in rs])
        gi = np.array([ki[r["key"]] for r in rs])
        pos = np.zeros((len(keys), D.shape[1]))
        neg = np.zeros((len(keys), D.shape[1]))
        cnt = np.bincount(gi, minlength=len(keys)).astype(float)
        np.add.at(pos, gi, (D > 0).astype(float))
        np.add.at(neg, gi, (D < 0).astype(float))
        W = np.zeros((C.N_BOOT, len(keys)))
        for b in range(C.N_BOOT):
            W[b] = np.bincount(rng.integers(0, len(keys), len(keys)), minlength=len(keys))
        wd = np.zeros((len(keys), D.shape[1]))
        np.add.at(wd, gi, D * Lw[:, None])
        lw = np.bincount(gi, weights=Lw, minlength=len(keys))
        bc = W @ cnt
        pos_b, neg_b = (W @ pos) / bc[:, None], (W @ neg) / bc[:, None]
        net_b = pos_b - neg_b
        wm_b = (W @ wd) / (W @ lw)[:, None]
        net = (pos.sum(0) - neg.sum(0)) / cnt.sum()
        wmean = wd.sum(0) / lw.sum()

        def ci(a, j):
            return f"[{np.percentile(a[:, j], 2.5):+.3f}, {np.percentile(a[:, j], 97.5):+.3f}]"

        out.append(f"\n## {which}: {len(rs)} moves in {len(keys)} games" + (" (L >= 0.05)" if which == "focal" else " (L < 0.02)"))
        out.append(f"{'concept':22s} {'family':28s} {'d>0 [CI]':>24s} {'d<0 [CI]':>24s} {'net [95% CI]':>24s} "
                   f"{'L-weighted mean d [CI]':>28s}")
        order = np.argsort(-np.abs(net))
        for j in order:
            n = K.NAMES[j]
            out.append(f"{n:22s} {K.FAMILY_NAMES[K.FAMILY[n]]:28s} {pos[:, j].sum() / cnt.sum():6.3f} {ci(pos_b, j)} "
                       f"{neg[:, j].sum() / cnt.sum():6.3f} {ci(neg_b, j)} {net[j]:+.3f} {ci(net_b, j)} {wmean[j]:+.3f} {ci(wm_b, j)}")
        # per family, oriented: per move, the family's concepts with d != 0 counted for him (+1) or against (-1); the move is
        # "better in the best line" on the family when the count is above 0, "worse" below 0
        fams = sorted(set(K.FAMILY.values()))
        sgn = np.sign(D) * np.array([-1.0 if n in HARM else 1.0 for n in K.NAMES])
        out.append(f"  per family, oriented (the best line better for him on the family / worse / net) [95 % intervals]:")
        for fa in fams:
            cols = [j for j, n in enumerate(K.NAMES) if K.FAMILY[n] == fa]
            s = sgn[:, cols].sum(1)
            fp, fn = np.zeros(len(keys)), np.zeros(len(keys))
            np.add.at(fp, gi, (s > 0).astype(float))
            np.add.at(fn, gi, (s < 0).astype(float))
            bp, bn = (W @ fp) / bc, (W @ fn) / bc
            out.append(f"  {K.FAMILY_NAMES[fa]:28s} better {fp.sum() / cnt.sum():.3f} [{np.percentile(bp, 2.5):.3f}, "
                       f"{np.percentile(bp, 97.5):.3f}]  worse {fn.sum() / cnt.sum():.3f} [{np.percentile(bn, 2.5):.3f}, "
                       f"{np.percentile(bn, 97.5):.3f}]  net {(fp.sum() - fn.sum()) / cnt.sum():+.3f} "
                       f"[{np.percentile(bp - bn, 2.5):+.3f}, {np.percentile(bp - bn, 97.5):+.3f}]")
        if which == "focal":
            focal_net = dict(zip(K.NAMES, net))
        else:
            out.append("\n## focal less baseline (net): the concepts whose net differs most between moves that cost him and moves "
                       "that did not")
            for n, v in sorted(((n, focal_net[n] - b) for n, b in zip(K.NAMES, net)), key=lambda x: -abs(x[1]))[:15]:
                out.append(f"{n:22s} {K.FAMILY_NAMES[K.FAMILY[n]]:28s} {v:+.3f}")
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "b_quiet.out").write_text("\n".join(out) + "\n")
    print("\n".join(out[:4]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

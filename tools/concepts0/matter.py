"""CONCEPTS-0 B, L2/L3: does a concept's change on a quiet move matter (EXPLANATIONS.md "CONCEPTS-0", L2/L3). No engine.

    <venv with numpy>/python tools/concepts0/matter.py table     # .work/xp/CONCEPTS-0/moves.npz, from the fresh Lichess games
    <venv with numpy>/python tools/concepts0/matter.py judge     # review/scratch/concepts0/matter.out, matter.json

A row is a quiet move at ply t >= 8, t = s mod 4. x = the concept's net value (the mover's less the opponent's) after the move less before it. Y1 = the
mover's win probability eight plies on less at t, Y2 = the result less it, both x 100. y on x within cells of colour, phase, win-probability decile, speed,
rating band and move type; errors clustered by game; effects per SD of x over the half. The numpy is EVAL-0's venv (the app's has none).
"""
from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402
import numpy as np  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402

N = 8
FEATS = D.NAMES + list(D.CONTROLS)
FN = {**D.FUNCS, **D.CONTROLS}
TYPES = ("pawn", "knight", "bishop", "rook", "queen", "king", "castling")
SPEEDS = ("bullet", "blitz", "rapid", "classical", "?")
PHASES = ("opening", "middlegame", "endgame")
STRATUM_MIN = 5000


def game(line: str):
    from tools.pos1.positions import band, li_game
    from zugzwang.core.divider import divide, phase_at
    from zugzwang.positional.context import best_see
    g = li_game(line)
    if g is None or g["result"] is None:
        return []
    key, moves, wp = g["key"], g["moves"], g["wp_white"]
    b = chess.Board()
    boards = [b.copy(stack=False)]
    for m in moves:
        b.push(m)
        boards.append(b.copy(stack=False))
    middle, end = divide([x.board_fen() for x in boards])
    s = C.digest("concepts0:" + key)[0] % 4
    out = []
    for t in range(8, len(moves)):
        if t % 4 != s or wp[t] is None:
            continue
        b, m = boards[t], moves[t]
        if b.is_check() or b.is_capture(m) or m.promotion or b.gives_check(m) or best_see(b) >= 2:
            continue
        me = b.turn
        def view(x):
            return x if me else 1 - x
        e = view(wp[t])
        y1 = 100 * (view(wp[t + N]) - e) if t + N < len(wp) and wp[t + N] is not None else np.nan
        y2 = 100 * (view(g["result"]) - e)
        typ = 6 if b.is_castling(m) else b.piece_type_at(m.from_square) - 1
        r = band(g["we"] if me else g["be"])
        meta = [int(me), PHASES.index(phase_at(t, middle, end)), min(9, int(e * 10)), SPEEDS.index(g["speed"]), 0 if r == "<1000" else 9 if r == "2400+" else (int(r[:4]) - 800) // 200, typ]
        z = boards[t + 1]
        x = [float(FN[n](z, me)[0]) - float(FN[n](z, not me)[0]) - float(FN[n](b, me)[0]) + float(FN[n](b, not me)[0]) for n in FEATS]
        out.append((key, t, C.half(key), g["w"] if me else g["b"], meta, y1, y2, x))
    return out


def table() -> None:
    t0 = time.time()
    keys, plies, half, acct, meta, y1, y2, X = [], [], [], [], [], [], [], []
    ng = 0
    with Pool(C.WORKERS) as pool:
        for m in C.DUMPS:
            with open(C.DATA / f"fresh_{m}.jsonl") as f:
                for rows in pool.imap(game, f, chunksize=64):
                    ng += 1
                    for r in rows:
                        for box, v in zip((keys, plies, half, acct, meta, y1, y2), r[:7]):
                            box.append(v)
                        X.append(np.array(r[7], dtype=np.float32))
    np.savez(C.DATA / "moves.npz", key=np.array(keys), ply=np.array(plies, np.int16), half=np.array(half, np.int8), acct=np.array(acct),
             meta=np.array(meta, np.int8), y1=np.array(y1), y2=np.array(y2), X=np.stack(X), feats=np.array(FEATS))
    msg = f"moves table: {ng} games, {len(X)} quiet moves, {time.time() - t0:.0f} s, {C.WORKERS} processes, load {C.load_avg()}"
    print(msg)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "matter_table.out").write_text(msg + "\n")


def codes(*cols) -> np.ndarray:
    return np.unique(np.column_stack(cols), axis=0, return_inverse=True)[1].ravel()


def fits(y, X, cell, clus, sd):
    """Per column of X: the effect per SD, its clustered error and z (one regressor at a time, demeaned within cells)."""
    ok = ~np.isnan(y)
    y, X, cell, clus = y[ok], X[ok].astype(float), np.unique(cell[ok], return_inverse=True)[1], np.unique(clus[ok], return_inverse=True)[1]
    n, nc, ng = len(y), cell.max() + 1, clus.max() + 1
    cnt = np.bincount(cell)
    yt = y - (np.bincount(cell, y) / cnt)[cell]
    eff, se = np.zeros(X.shape[1]), np.full(X.shape[1], np.nan)
    for j in range(X.shape[1]):
        x = X[:, j]
        xt = x - (np.bincount(cell, x) / cnt)[cell]
        sxx = xt @ xt
        if sxx < 1e-9:
            continue
        beta = xt @ yt / sxx
        sc = np.bincount(clus, xt * (yt - beta * xt), minlength=ng)
        se[j] = np.sqrt(ng / (ng - 1) * (n - 1) / max(1, n - 1 - nc) * (sc @ sc)) / sxx * sd[j]
        eff[j] = beta * sd[j]
    return eff, se, np.where(np.isnan(se), 0, eff / np.where(se > 0, se, np.nan)), n


def bh(p: np.ndarray) -> np.ndarray:
    o = np.argsort(p)
    q = np.empty(len(p))
    q[o] = np.minimum(1, np.minimum.accumulate((p[o] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1])
    return q


def judge() -> None:
    from scipy.stats import norm
    z = np.load(C.DATA / "moves.npz")
    X, meta, half, key, acct, z0ply = z["X"], z["meta"], z["half"], z["key"], z["acct"], z["ply"]
    kid, aid = np.unique(key, return_inverse=True)[1], np.unique(acct, return_inverse=True)[1]
    cell, ys = codes(*meta.T), {"Y1": z["y1"], "Y2": z["y2"]}
    ga = np.unique(np.column_stack([aid, kid]), axis=0)[:, 0]
    games_of = np.bincount(ga, minlength=aid.max() + 1)
    res, out = {}, []
    nf, nc = len(FEATS), len(D.CONTROLS)
    for h, hn in ((0, "A"), (1, "B")):
        r = half == h
        sd = X[r].std(0)
        out.append(f"half {hn}: {r.sum()} quiet moves in {len(np.unique(kid[r]))} games")
        for yn, y in ys.items():
            e, s, zz, n = fits(y[r], X[r], cell[r], kid[r], sd)
            res[hn, yn] = dict(e=e, s=s, z=zz, n=n)
            for t, tn in enumerate(TYPES):
                q = r & (meta[:, 5] == t)
                res[hn, yn, tn] = (*fits(y[q], X[q], cell[q], kid[q], sd)[0:3:2], int(q.sum()))
            q = r & (games_of[aid] >= 3)
            res[hn, yn, "player"] = (*fits(y[q], X[q], codes(meta[q, 0], meta[q, 1], meta[q, 2], meta[q, 5], aid[q]), kid[q], sd)[0:3], int(q.sum()))
            e_, s_, z_, n_ = res[hn, yn, "player"]
            res[hn, yn, "player"] = (e_, z_, n_, s_)
    p = np.concatenate([2 * norm.sf(abs(res["B", yn]["z"][:nf - nc])) for yn in ys])
    q = bh(p).reshape(2, -1)
    verdict = {}
    ctrl = {yn: abs(res["B", yn]["e"][nf - nc:]).max() for yn in ys}
    out.append(f"the largest negative control's |effect| on half B: Y1 {ctrl['Y1']:.3f}, Y2 {ctrl['Y2']:.3f}; within-player rows (accounts in 3 or more games): {res['B', 'Y1', 'player'][2]}")
    out.append(f"{'concept':20s} new  half A z (Y1, Y2)   half B effect per SD [95 %] on Y1; on Y2; q (Y1, Y2); types with the sign (Y1, Y2); within player (Y1, Y2); matters")
    for j, name in enumerate(FEATS):
        a = [res["A", yn]["z"][j] for yn in ys]
        sgn = np.sign(a)
        ok = name not in D.CONTROLS and sgn[0] == sgn[1] != 0
        cells = []
        types = []
        play = []
        within = True
        for k, yn in enumerate(ys):
            r = res["B", yn]
            cells.append(f"{r['e'][j]:+.3f} [{r['e'][j] - 1.96 * r['s'][j]:+.3f}, {r['e'][j] + 1.96 * r['s'][j]:+.3f}]")
            big = [t for t in TYPES if res["B", yn, t][2] >= STRATUM_MIN and res["B", yn, t][0][j] != 0]
            same = sum(np.sign(res["B", yn, t][0][j]) == sgn[k] for t in big)
            types.append(f"{same}/{len(big)}")
            pe = res["B", yn, "player"][0][j]
            play.append(f"{pe:+.3f}")
            ok &= bool(np.sign(r["e"][j]) == sgn[k] and abs(r["e"][j]) > ctrl[yn] and big and same * 3 >= 2 * len(big))
            if name not in D.CONTROLS:
                ok &= bool(q[k, j] <= 0.05)
            within &= bool(np.sign(pe) == sgn[k])
        qs = ("-", "-") if name in D.CONTROLS else (f"{q[0, j]:.4f}", f"{q[1, j]:.4f}")
        verdict[name] = dict(matters=bool(ok and within), but_player=bool(ok), zA=float(a[0]), zA2=float(a[1]), eB=[float(res["B", yn]["e"][j]) for yn in ys], qB=[float(x) for x in qs] if qs[0] != "-" else None)
        out.append(f"{name:20s} {'new' if name in D.NEW else 'ctl' if name in D.CONTROLS else '   '}  {a[0]:+6.2f} {a[1]:+6.2f}   {'; '.join(cells)}; {', '.join(qs)}; {', '.join(types)}; {', '.join(play)}; {'never changes on a quiet move' if not res['A', 'Y1']['e'][j] and not res['B', 'Y1']['e'][j] else 'YES' if ok and within else 'YES but for the player column' if ok else 'no'}")
    pse = res['B', 'Y1', 'player'][3]
    out.append(f"the within-player column's own error on Y1: median {np.nanmedian(pse):.3f} per SD, against effects of 0.68 at most: the sample does not allow the test (amended 2026-12-25)")
    for t, k in (("every criterion as fixed", "matters"), ("without the within-player sign", "but_player")):
        out.append(f"matter, {t}: new: {', '.join(n for n in D.NEW if verdict[n][k]) or 'none'}; old (re-run for the twins only): {', '.join(n for n in D.NAMES if n not in D.NEW and verdict[n][k]) or 'none'}")
    print("\n".join(out))
    (C.SCRATCH / "matter.out").write_text("CONCEPTS-0 L2/L3 (the set: the quiet moves at t = s mod 4, s = sha1(\"concepts0:\" + id)[0] mod 4, of the games in fresh_ids.txt.gz; sha1 of its id:ply list " + C.sha("\n".join(f"{a}:{b}" for a, b in zip(key, z0ply))) + ")\n" + "\n".join(out) + "\n")
    (C.SCRATCH / "matter.json").write_text(json.dumps(verdict, indent=1))


if __name__ == "__main__":
    {"table": table, "judge": judge}[sys.argv[1]]()

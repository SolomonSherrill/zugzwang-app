"""POS-1 C: L2 and L3 judged (POSITIONAL.md "Models", "Pass rules"). No engine.

    python tools/pos1/judge.py li <positions_li.tsv> <out.json> --N 8 --T T1 [--half 1] [--workers 4] [--drop bot_games.txt]
    python tools/pos1/judge.py ow <positions_ow.tsv> <out.json> --N 8 --windows <ow_windows.tsv> [--half 1]

Fits every model the plan names, for every feature (controls included), and applies the pass rules. Prints the tables and
writes every fit to <out.json> (review/scratch/pos1/, for the report and the checker).
"""
from __future__ import annotations

import json
import sys
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.pos1 import assoc as A  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402

#: Every cell includes the mover's colour: chosen on half A (POSITIONAL.md "Chosen on half A", 2): the control
#: ctrl_king_light fired at L2 on half A of the owner's positions because the kings' usual squares make it a proxy for the
#: colour to move (e1, g1 dark; e8, g8 light).
M0 = ("colour", "phase", "mat", "band", "speed")
M1 = ("colour", "phase", "mat", "evbin", "speed", "pressure")
M1P = M1 + ("band",)
M2 = M1P + ("eco", "struct")
M3 = M1P + ("acct",)

T: A.Table | None = None
SUBSETS: dict[str, list[int]] = {}


def task(args):
    label, subset, which, spec = args
    p = A.prep(T, SUBSETS[subset], which, spec)
    return label, {f: A.fit_x(T, p, f) for f in Fe.FEATURES}


def main() -> int:
    global T
    args = sys.argv[1:]
    opt = {"--N": "8", "--T": "T1", "--half": "1", "--workers": "4", "--windows": "", "--drop": ""}
    for k in list(opt):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            del args[i:i + 2]
    mode, path, out = args
    N, proxy, half, workers = int(opt["--N"]), opt["--T"], opt["--half"], int(opt["--workers"])
    if mode == "ow":
        from tools.pos1.choose import windows
        T = A.Table(path, "ow", half, windows=windows(opt["--windows"]))
        proxy = "REC"
    else:
        drop = {line.strip() for line in open(opt["--drop"])} if opt["--drop"] else None
        T = A.Table(path, "li", half, drop=drop)
        if drop:
            print(f"left out: the games of {len(drop):,} ids in {opt['--drop']} (a BOT account on either side)")
    t = T
    games = len(set(t.i["key"]))
    print(f"{mode} half {'B' if half == '1' else 'A'}: {t.n:,} positions, {games:,} games; N = {N}, tactics by {proxy}")
    allrows = list(range(t.n))
    SUBSETS["all"] = allrows
    for n_ in A.NS:
        SUBSETS[f"quiet{n_}"] = A.rows_where(t, "quiet", n_, proxy)
        SUBSETS[f"tact{n_}"] = A.rows_where(t, "tactical", n_, proxy)
    q = SUBSETS[f"quiet{N}"]
    bands = sorted(t.cats["band"].items(), key=lambda kv: kv[1])
    for bname, code in bands:
        SUBSETS[f"band:{bname}"] = [r for r in q if t.i["band"][r] == code]
    if mode == "li":
        from collections import Counter
        cnt = Counter(t.i["acct"][r] for r in allrows)
        SUBSETS["players"] = [r for r in q if cnt[t.i["acct"][r]] >= A.PLAYER_MIN]
        # within player by games (C as built): accounts that are the mover in at least 3 games of the set
        ng = Counter()
        for acct, _key in {(t.i["acct"][r], t.i["key"][r]) for r in allrows}:
            ng[acct] += 1
        SUBSETS["players3g"] = [r for r in q if ng[t.i["acct"][r]] >= 3]
    else:
        SUBSETS["own"] = [r for r in q if t.i["own"][r] == 1]
    print("subsets: " + ", ".join(f"{k} {len(v):,}" for k, v in SUBSETS.items()))
    tasks = [("L2 M0 all", "all", "E", M0)]
    for w in (f"Y1_{N}", "Y2"):
        tasks += [(f"M1 quiet {w}", f"quiet{N}", w, M1P), (f"M1 tactical {w}", f"tact{N}", w, M1P),
                  (f"M2 quiet {w}", f"quiet{N}", w, M2)]
        tasks += [(f"M1 band {b} {w}", f"band:{b}", w, M1) for b, _ in bands]
        if mode == "li":
            tasks.append((f"M3 players {w}", "players", w, M3))
            tasks.append((f"M1 players {w}", "players", w, M1P))   # the same rows without the player's effect
            tasks.append((f"M3 players3g {w}", "players3g", w, M3))
            tasks.append((f"M1 players3g {w}", "players3g", w, M1P))
        else:
            tasks.append((f"M1 own {w}", "own", w, M1P))
    for n_ in A.NS:
        if n_ != N:
            tasks.append((f"M1 quiet{n_} Y1_{n_}", f"quiet{n_}", f"Y1_{n_}", M1P))
    for f in Fe.FEATURES:
        t.sd(f)                      # computed once, before the workers fork
    with get_context("fork").Pool(workers) as pool:
        res = dict(pool.map(task, tasks, chunksize=1))
    feats = list(Fe.FEATURES)
    ctrls = list(Fe.CONTROLS)
    verdict = {}
    # L2
    l2 = res["L2 M0 all"]
    ok2 = A.holm([l2[f].get("p", 1.0) for f in feats])
    c_eff2 = max(abs(l2[c].get("eff", 0)) for c in ctrls)
    print("\nL2 (M0: E_t on x, cells colour x phase x material x band x speed; all positions); effect per SD of x over the "
          "half's positions, in win-probability points")
    for f, h in zip(feats, ok2):
        passed = h and abs(l2[f].get("eff", 0)) > c_eff2
        verdict.setdefault(f, {})["L2"] = passed
        print(f"  {f:22s} {A.fmt(l2[f])}  holm {'yes' if h else 'no '}  L2 {'PASS' if passed else 'fail'}")
    print(f"  (largest |effect| among the controls: {c_eff2:.3f})")
    # L3
    y1, y2 = f"Y1_{N}", "Y2"
    pl = [res[f"M1 quiet {w}"][f].get("p", 1.0) for w in (y1, y2) for f in feats]
    hk = A.holm(pl)
    h1, h2 = hk[:len(feats)], hk[len(feats):]
    cmax = {w: (max(abs(res[f"M1 quiet {w}"][c].get("eff", 0)) for c in ctrls),
                max(abs(res[f"M1 quiet {w}"][c].get("z", 0)) for c in ctrls)) for w in (y1, y2)}
    print(f"\nL3 (M1 on quiet positions, N = {N}; cells colour x phase x material x eval level x speed x pressure x band)")
    for k, f in enumerate(feats):
        r1, r2 = res[f"M1 quiet {y1}"][f], res[f"M1 quiet {y2}"][f]
        a = h1[k] and h2[k] and (r1.get("z", 0) > 0) == (r2.get("z", 0) > 0)
        bands_ok = True
        band_txt = []
        for w, rr in ((y1, r1), (y2, r2)):
            big = [b for b, _ in bands if res[f"M1 band {b} {w}"][f].get("n", 0) >= A.BAND_MIN]
            same = [b for b in big if (res[f"M1 band {b} {w}"][f].get("z", 0) > 0) == (rr.get("z", 0) > 0)]
            band_txt.append(f"{w} {len(same)}/{len(big)} bands same sign")
            bands_ok = bands_ok and len(big) > 0 and len(same) * 3 >= 2 * len(big)
        ctrl_ok = all(abs(rr.get("eff", 0)) > cmax[w][0] and abs(rr.get("z", 0)) > cmax[w][1]
                      for w, rr in ((y1, r1), (y2, r2)))
        m2 = all((res[f"M2 quiet {w}"][f].get("z", 0) > 0) == (rr.get("z", 0) > 0) for w, rr in ((y1, r1), (y2, r2)))
        passed = a and bands_ok and ctrl_ok and m2
        verdict[f].update({"L3": passed, "L3a": a, "L3b": bands_ok, "L3c": ctrl_ok, "L3d": m2})
        print(f"  {f:22s} Y1 {A.fmt(r1)} | Y2 {A.fmt(r2)}")
        print(f"  {'':22s} (a) holm+sign {'yes' if a else 'no'}; (b) {'; '.join(band_txt)} {'yes' if bands_ok else 'no'}; "
              f"(c) beyond controls {'yes' if ctrl_ok else 'no'}; (d) M2 sign {'yes' if m2 else 'no'} -> "
              f"L3 {'PASS' if passed else 'fail'}")
    for w in (y1, y2):
        print(f"  controls' largest |effect| / |z| for {w}: {cmax[w][0]:.3f} / {cmax[w][1]:.2f}")
    print("\nBy rating band (M1, quiet), effect per SD [95%], z; bands with fewer than 5,000 positions marked *")
    for f in feats:
        for w in (y1, y2):
            cells_ = []
            for b, _ in bands:
                m = res[f"M1 band {b} {w}"][f]
                star = "*" if m.get("n", 0) < A.BAND_MIN else ""
                cells_.append(f"{b}{star} {m.get('eff', 0):+.2f} (z {m.get('z', 0):+.1f})" if "beta" in m else f"{b}* -")
            print(f"  {f:22s} {w:5s} " + " | ".join(cells_))
    print("\nRobustness and strata (pooled)")
    other = "M3 players" if mode == "li" else "M1 own"
    for f in feats:
        parts = [f"M2 {w} {A.fmt(res[f'M2 quiet {w}'][f])}" for w in (y1, y2)]
        parts += [f"{other} {w} {A.fmt(res[f'{other} {w}'][f])}" for w in (y1, y2)]
        if mode == "li":
            parts += [f"M1 on M3's rows {w} {A.fmt(res[f'M1 players {w}'][f])}" for w in (y1, y2)]
            parts += [f"M3 (3+ games) {w} {A.fmt(res[f'M3 players3g {w}'][f])}" for w in (y1, y2)]
            parts += [f"M1 on those rows {w} {A.fmt(res[f'M1 players3g {w}'][f])}" for w in (y1, y2)]
        parts += [f"tactical {w} {A.fmt(res[f'M1 tactical {w}'][f])}" for w in (y1, y2)]
        parts += [f"N={n_} Y1 {A.fmt(res[f'M1 quiet{n_} Y1_{n_}'][f])}" for n_ in A.NS if n_ != N]
        print(f"  {f}\n    " + "\n    ".join(parts))
    print("\nSummary: " + "; ".join(f"{f} L2 {'P' if verdict[f]['L2'] else '-'} L3 {'P' if verdict[f]['L3'] else '-'}"
                                    for f in feats))
    def clean(o):
        if isinstance(o, float) and o != o:
            return None
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        return o
    with open(out, "w") as fo:
        json.dump(clean({"mode": mode, "half": half, "N": N, "T": proxy, "n": t.n, "games": games,
                   "subsets": {k: len(v) for k, v in SUBSETS.items()}, "fits": res, "verdict": verdict}), fo, indent=0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

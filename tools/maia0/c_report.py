"""MAIA-0 C: the human-likeness tables (MAIA.md "C. Human-likeness").

    .work/maia0/venv/bin/python tools/maia0/c_report.py <data_dir> <out.md>

Reads, from <data_dir>: c_games.jsonl (c_select.py), c_maia_{5m,23m,79m}.jsonl (maia_run.py), c_sf.jsonl (sf_run.py),
owner_games.jsonl and owner_{in,raw}_{5m,23m,79m}.jsonl. Every rate is over plies; every interval resamples games (2,000
resamples, seed 20261201). Writes the tables MAIA.md fixes: top-1 and top-3 per cell and size; the Stockfish baselines on
their subset beside Maia on the same positions, and Maia 23M minus the Play opponent with its interval; the secondary
filter (after ply 10, clock at least 30 s); log-loss; calibration over every legal move (ECE per size and speed, the bins);
top-1 confidence against accuracy per band; the owner's games against half B's Lichess figures at the same speed and band.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import chess
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import BANDS, SEED  # noqa: E402

SIZES = ["5m", "23m", "79m"]
SPEEDS = ["bullet", "blitz", "rapid", "classical"]
CAL_EDGES = [0.0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
R = 2000
RNG = np.random.default_rng(SEED)


def rate_ci(groups: dict[str, list[float]]):
    """Mean over items, 95% interval resampling the dict's keys (games)."""
    keys = sorted(groups)
    if not keys:
        return None, None, None, 0, 0
    s = np.array([sum(groups[k]) for k in keys], float)
    n = np.array([len(groups[k]) for k in keys], float)
    idx = RNG.integers(0, len(keys), (R, len(keys)))
    b = s[idx].sum(1) / n[idx].sum(1)
    return s.sum() / n.sum(), np.quantile(b, 0.025), np.quantile(b, 0.975), int(n.sum()), len(keys)


def diff_ci(ga: dict, gb: dict, paired: bool):
    """Difference of two rates: paired (same games, same resample) or independent (separate resamples)."""
    if paired:
        keys = sorted(set(ga) & set(gb))
        sa = np.array([sum(ga[k]) for k in keys], float)
        sb = np.array([sum(gb[k]) for k in keys], float)
        n = np.array([len(ga[k]) for k in keys], float)
        idx = RNG.integers(0, len(keys), (R, len(keys)))
        d = (sa[idx].sum(1) - sb[idx].sum(1)) / n[idx].sum(1)
        return (sa.sum() - sb.sum()) / n.sum(), np.quantile(d, 0.025), np.quantile(d, 0.975)
    ka, kb = sorted(ga), sorted(gb)
    sa, na = np.array([sum(ga[k]) for k in ka]), np.array([len(ga[k]) for k in ka])
    sb, nb = np.array([sum(gb[k]) for k in kb]), np.array([len(gb[k]) for k in kb])
    ia, ib = RNG.integers(0, len(ka), (R, len(ka))), RNG.integers(0, len(kb), (R, len(kb)))
    d = sa[ia].sum(1) / na[ia].sum(1) - sb[ib].sum(1) / nb[ib].sum(1)
    return sa.sum() / na.sum() - sb.sum() / nb.sum(), np.quantile(d, 0.025), np.quantile(d, 0.975)


def pct(x):
    return "-" if x is None else f"{100 * x:.1f}"


def fmt(t):
    p, lo, hi = t[:3]
    return "-" if p is None else f"{100 * p:.1f} ({100 * lo:.1f}-{100 * hi:.1f})"


def load(path):
    rows, cal = [], {}
    for ln in open(path):
        r = json.loads(ln)
        if "cal" in r:
            cal[(r["k"], r["side"])] = r["cal"]
        else:
            rows.append(r)
    return rows, cal


def main() -> int:
    d, out = Path(sys.argv[1]), sys.argv[2]
    games = {g["id"]: g for g in map(json.loads, open(d / "c_games.jsonl"))}
    cellof = {}
    secondary = set()
    for g in games.values():
        base = float(g["tc"].split("+")[0])
        for side, c in (g.get("cells") or {}).items():
            if c:
                cellof[(g["id"], side)] = (c["speed"], c["band"], c["sf"])
        clk = g.get("clk") or []
        for i in range(len(g["san"])):
            before = base if i < 2 else (clk[i - 2] if i - 2 < len(clk) and clk[i - 2] is not None else None)
            if i >= 10 and before is not None and before >= 30:
                secondary.add((g["id"], i))
    M = {s: load(d / f"c_maia_{s}.jsonl") for s in SIZES}
    SF = {(r["k"], r["ply"]): r for r in map(json.loads, open(d / "c_sf.jsonl"))}
    L = ["# MAIA-0 C: human-likeness (Lichess 2026-09, half B)", ""]

    def groups(rows, pred, cellpred=lambda c: True, keyfilter=lambda r: True):
        g = defaultdict(list)
        for r in rows:
            c = cellof[(r["k"], r["side"])]
            if cellpred(c) and keyfilter(r):
                g[r["k"]].append(float(pred(r)))
        return g
    # 1. top-1 and top-3 per cell
    for what, pred in (("top-1", lambda r: r["rank"] == 1), ("top-3", lambda r: r["rank"] <= 3)):
        L += [f"## {what} move matching, % of plies (95% interval), all plies", ""]
        for sp in SPEEDS:
            L += [f"### {sp}", "", "| band | plies | games | " + " | ".join(f"Maia {s}" for s in SIZES) + " |",
                  "|---|---|---|" + "---|" * len(SIZES)]
            for band in BANDS:
                ts = [rate_ci(groups(M[s][0], pred, lambda c: c[0] == sp and c[1] == band)) for s in SIZES]
                if ts[0][3] == 0:
                    continue
                L.append(f"| {band} | {ts[0][3]:,} | {ts[0][4]} | " + " | ".join(fmt(t) for t in ts) + " |")
            L.append("")
    # pooled per size and speed (all bands) and secondary filter
    L += ["## Pooled over bands: top-1, all plies and the secondary filter (after ply 10, clock at least 30 s)", "",
          "| speed | size | plies | top-1 all plies | plies (secondary) | top-1 secondary | mean log-loss |", "|---|---|---|---|---|---|---|"]
    for sp in SPEEDS:
        for s in SIZES:
            t = rate_ci(groups(M[s][0], lambda r: r["rank"] == 1, lambda c: c[0] == sp))
            t2 = rate_ci(groups(M[s][0], lambda r: r["rank"] == 1, lambda c: c[0] == sp,
                                lambda r: (r["k"], r["ply"]) in secondary))
            ll = [r["nll"] for r in M[s][0] if cellof[(r["k"], r["side"])][0] == sp]
            L.append(f"| {sp} | {s} | {t[3]:,} | {fmt(t)} | {t2[3]:,} | {fmt(t2)} | {np.mean(ll):.3f} |")
    # 2. Stockfish baselines on their subset
    L += ["", "## The Stockfish baselines on their subset (the first 100 games of each cell), Maia on the same plies", "",
          "| speed | band | plies | SF d12 top-1 | SF d12 top-3 | Play opponent | Maia 5m top-1 | Maia 23m top-1 | Maia 79m top-1 | Maia 23m - Play opponent |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    bypos = {s: {(r["k"], r["ply"]): r for r in M[s][0]} for s in SIZES}
    played = {}
    for g in games.values():
        b = chess.Board()
        for i, s in enumerate(g["san"]):
            m = b.parse_san(s)
            played[(g["id"], i)] = m.uci()
            b.push(m)
    band_pool = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for sp in SPEEDS:
        for band in BANDS:
            keys = [k for k, r in SF.items() if cellof[(k[0], r["side"])][:2] == (sp, band)]
            if not keys:
                continue
            gsf1, gsf3, gplay = defaultdict(list), defaultdict(list), defaultdict(list)
            gm = {s: defaultdict(list) for s in SIZES}
            for k in keys:
                r = SF[k]
                pl = played[k]
                gsf1[k[0]].append(float(r["top3"][:1] == [pl]))
                gsf3[k[0]].append(float(pl in r["top3"]))
                gplay[k[0]].append(float(r["play"] == pl))
                band_pool[band]["play"][k[0]].append(float(r["play"] == pl))
                for s in SIZES:
                    hit = float(bypos[s][k]["rank"] == 1)
                    gm[s][k[0]].append(hit)
                    band_pool[band][s][k[0]].append(hit)
            dd = diff_ci(gm["23m"], gplay, paired=True)
            L.append(f"| {sp} | {band} | {len(keys):,} | {fmt(rate_ci(gsf1))} | {fmt(rate_ci(gsf3))} | {fmt(rate_ci(gplay))} | "
                     + " | ".join(fmt(rate_ci(gm[s])) for s in SIZES) +
                     f" | {100 * dd[0]:+.1f} ({100 * dd[1]:+.1f} to {100 * dd[2]:+.1f}) |")
    L += ["", "### Per band, speeds pooled: each size minus the Play opponent (paired, same plies)", "",
          "| band | plies | Play opponent | " + " | ".join(f"Maia {s} - Play" for s in SIZES) + " |", "|---|---|---|" + "---|" * len(SIZES)]
    for band in BANDS:
        if band not in band_pool:
            continue
        gp = band_pool[band]["play"]
        cells = []
        for s in SIZES:
            dd = diff_ci(band_pool[band][s], gp, paired=True)
            cells.append(f"{100 * dd[0]:+.1f} ({100 * dd[1]:+.1f} to {100 * dd[2]:+.1f})")
        t = rate_ci(gp)
        L.append(f"| {band} | {t[3]:,} | {fmt(t)} | " + " | ".join(cells) + " |")
    # 3. calibration over every legal move
    L += ["", "## Calibration: every legal move's predicted probability against how often it was played", "",
          "| size | speed | ECE | 95% interval | pairs (position, legal move) |", "|---|---|---|---|---|"]
    bins_all = {}
    for s in SIZES:
        cal = M[s][1]
        for sp in SPEEDS + ["all"]:
            keys = [k for k in cal if sp == "all" or cellof[k][0] == sp]
            if not keys:
                continue
            arr = np.array([cal[k] for k in keys], float)          # (G, bins, 3)
            gid = np.array([k[0] for k in keys])
            ug, inv = np.unique(gid, return_inverse=True)
            per_game = np.zeros((len(ug),) + arr.shape[1:])
            np.add.at(per_game, inv, arr)

            def ece(t):
                n, sp_, o = t[:, 0], t[:, 1], t[:, 2]
                m = n > 0
                return float((n[m] / n.sum() * np.abs(sp_[m] / n[m] - o[m] / n[m])).sum())
            tot = per_game.sum(0)
            idx = RNG.integers(0, len(ug), (500, len(ug)))
            bs = [ece(per_game[i].sum(0)) for i in idx]
            L.append(f"| {s} | {sp} | {ece(tot):.4f} | {np.quantile(bs, 0.025):.4f} to {np.quantile(bs, 0.975):.4f} | {int(tot[:, 0].sum()):,} |")
            if sp == "all":
                bins_all[s] = tot
    for s in SIZES:
        t = bins_all[s]
        L += ["", f"### Bins, Maia {s}, all speeds", "", "| predicted | pairs | mean predicted | share played |", "|---|---|---|---|"]
        for b in range(len(CAL_EDGES) - 1):
            n, sp_, o = t[b]
            if n:
                L.append(f"| {CAL_EDGES[b]:.2f}-{CAL_EDGES[b + 1]:.2f} | {int(n):,} | {sp_ / n:.4f} | {o / n:.4f} |")
    # 4. top-1 confidence against accuracy per band
    L += ["", "## Top-1 confidence against top-1 accuracy, per band (all speeds)", "",
          "| band | " + " | ".join(f"{s} mean top-1 p | {s} top-1 accuracy" for s in SIZES) + " |", "|---|" + "---|---|" * len(SIZES)]
    for band in BANDS:
        cells = []
        for s in SIZES:
            rr = [r for r in M[s][0] if cellof[(r["k"], r["side"])][1] == band]
            if not rr:
                cells += ["-", "-"]
                continue
            cells += [f"{100 * np.mean([r['top'][0][1] for r in rr]):.1f}", f"{100 * np.mean([r['rank'] == 1 for r in rr]):.1f}"]
        if any(c != "-" for c in cells):
            L.append(f"| {band} | " + " | ".join(cells) + " |")
    # 5. the owner's games
    og = {g["id"]: g for g in map(json.loads, open(d / "owner_games.jsonl"))}
    L += ["", "## The owner's Chess.com games against Lichess half B at the same speed and band (top-1, %)", "",
          "Ratings converted with the ChessGoals table the app ships; \"raw\" feeds Maia the unconverted Chess.com numbers on the "
          "same plies. Differences: owner set minus Lichess, independent game resamples.", ""]
    for s in SIZES:
        rows_in, _ = load(d / f"owner_in_{s}.jsonl")
        rows_raw, _ = load(d / f"owner_raw_{s}.jsonl")
        raw_by = {(r["k"], r["ply"]): r for r in rows_raw}
        L += [f"### Maia {s}", "", "| speed | band | whose | plies | games | top-1 | top-1 raw ratings | Lichess top-1 | owner set - Lichess |",
              "|---|---|---|---|---|---|---|---|---|"]
        for sp in ("bullet", "blitz", "rapid"):
            for band in BANDS:
                li = groups(M[s][0], lambda r: r["rank"] == 1, lambda c: c[0] == sp and c[1] == band)
                for whose in ("his", "opponents'"):
                    g, graw = defaultdict(list), defaultdict(list)
                    for r in rows_in:
                        gg = og[r["k"]]
                        c = gg["cells"][r["side"]]
                        if not c or c["speed"] != sp or c["band"] != band:
                            continue
                        if (r["side"] == gg["owner"]) != (whose == "his"):
                            continue
                        g[r["k"]].append(float(r["rank"] == 1))
                        graw[r["k"]].append(float(raw_by[(r["k"], r["ply"])]["rank"] == 1))
                    if not g:
                        continue
                    t = rate_ci(g)
                    dd = diff_ci(g, li, paired=False) if li else (None, None, None)
                    L.append(f"| {sp} | {band} | {whose} | {t[3]:,} | {t[4]} | {fmt(t)} | {fmt(rate_ci(graw))} | "
                             f"{fmt(rate_ci(li)) if li else '-'} | " +
                             (f"{100 * dd[0]:+.1f} ({100 * dd[1]:+.1f} to {100 * dd[2]:+.1f})" if dd[0] is not None else "-") + " |")
        L.append("")
    Path(out).write_text("\n".join(L) + "\n")
    print(f"wrote {out}: {len(L)} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

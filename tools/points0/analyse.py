"""POINTS-0 B: the totals and shares by every cut (N5), their game-bootstrap intervals pooled and per half (N4), the findings (N6),
the trends (N5.5), the deciding moves (N5.6), the games he was winning and did not win (N5.3). Reads .work/points0/moves.jsonl.gz and
games.jsonl.gz (measure.py). No engine.

    python tools/points0/analyse.py      # review/scratch/points0/b_shares.out, b_trend.out, b_deciding.out, b_findings.json,
                                         # b_moves.set.txt.gz
"""
from __future__ import annotations

import gzip
import json
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from tools.points0 import common as C  # noqa: E402

MIN_GAMES = 30                 # N6: a category with fewer games carrying a loss is never a finding
TREND_MIN_GAMES = 10           # N5.5
TOP_FAMILIES = 12              # N5.5
KINDS = ("book", "time", "allowed", "missed", "hung", "opening", "forcing", "quiet")
KIND_NAMES = {"book": "K1 in the book", "time": "K2 time (clock low)", "allowed": "K3 allowed a forcing win (threat missed)",
              "missed": "K4 missed a forcing win (chance missed)", "hung": "K5 hung material outright",
              "opening": "K6 the opening (out of book)", "forcing": "K7 forcing, not a moment", "quiet": "K8 quiet (positional)"}
Z = 1.959963984540054


def load():
    games = [json.loads(line) for line in gzip.open(C.GAMES, "rt")]
    moves = [json.loads(line) for line in gzip.open(C.MOVES, "rt")]
    return games, moves


def weights(rng, n: int, n_boot: int, strata: list[int] | None = None) -> np.ndarray:
    """(n_boot, n) resample counts of games: with replacement over all, or within each stratum (month) when given."""
    W = np.zeros((n_boot, n), dtype=np.float64)
    if strata is None:
        for b in range(n_boot):
            W[b] = np.bincount(rng.integers(0, n, n), minlength=n)
        return W
    by = defaultdict(list)
    for i, s in enumerate(strata):
        by[s].append(i)
    groups = [np.array(v) for _, v in sorted(by.items())]
    for b in range(n_boot):
        for idx in groups:
            pick = idx[rng.integers(0, len(idx), len(idx))]
            W[b] += np.bincount(pick, minlength=n)
    return W


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


class Cut:
    """One cut: per game, the points lost per category (G) and in all (T)."""

    def __init__(self, name: str, cats: list[str], G: np.ndarray, M: np.ndarray, T: np.ndarray):
        self.name, self.cats, self.G, self.M, self.T = name, cats, G, M, T


def build(name, games, moves_by_game, cat_of, cats=None) -> Cut:
    seen = Counter()
    for g in games:
        for mv in moves_by_game[g["key"]]:
            c = cat_of(g, mv)
            if c is not None:
                seen[c] += mv["L"]
    if cats is None:
        cats = [c for c, _ in seen.most_common()] + [c for c in seen if seen[c] == 0 and c not in dict(seen.most_common())]
    ix = {c: j for j, c in enumerate(cats)}
    G = np.zeros((len(games), len(cats)))
    M = np.zeros((len(games), len(cats)))
    T = np.zeros(len(games))
    for i, g in enumerate(games):
        for mv in moves_by_game[g["key"]]:
            T[i] += mv["L"]
            c = cat_of(g, mv)
            if c is not None and c in ix:
                G[i, ix[c]] += mv["L"]
                M[i, ix[c]] += 1
    return Cut(name, cats, G, M, T)


def summarise(cut: Cut, sel: np.ndarray, W: np.ndarray) -> dict:
    """Shares and intervals over the games selected (a boolean mask), W the resample counts over those games."""
    G, T, M = cut.G[sel], cut.T[sel], cut.M[sel]
    tot = T.sum()
    pts = G.sum(axis=0)
    share = pts / tot if tot else pts * 0
    bs = (W @ G) / (W @ T)[:, None]
    lo, hi = np.percentile(bs, 2.5, axis=0), np.percentile(bs, 97.5, axis=0)
    games_with = (G > 0).sum(axis=0)
    order = np.argsort(-pts, kind="stable")
    rank = np.empty(len(pts), dtype=int)
    rank[order] = np.arange(1, len(pts) + 1)
    return {"points": pts, "share": share, "lo": lo, "hi": hi, "rank": rank, "moves": M.sum(axis=0), "games_with": games_with,
            "total": tot, "n_games": int(sel.sum())}


def findings(cut: Cut, P: dict, A: dict, B: dict) -> list[dict]:
    out = []
    order = list(np.argsort(P["rank"]))
    for pos, j in enumerate(order):
        why = []
        if A["rank"][j] != B["rank"][j]:
            why.append(f"rank {A['rank'][j]} on half A, {B['rank'][j]} on half B")
        if not (B["lo"][j] <= A["share"][j] <= B["hi"][j] and A["lo"][j] <= B["share"][j] <= A["hi"][j]):
            why.append("its share differs between the halves")
        if pos + 1 < len(order):
            k = order[pos + 1]
            if not P["lo"][j] > P["hi"][k]:
                why.append(f"its interval overlaps the next one's ({cut.cats[k]})")
        elif pos > 0:
            k = order[pos - 1]
            if not P["hi"][j] < P["lo"][k]:
                why.append(f"its interval overlaps the one above's ({cut.cats[k]})")
        if P["games_with"][j] < MIN_GAMES:
            why.append(f"fewer than {MIN_GAMES} games carry a loss in it")
        note = ""
        if 0 < pos < len(order) - 1 and not P["lo"][order[pos - 1]] > P["hi"][j]:
            note = f"its interval overlaps the one above's ({cut.cats[order[pos - 1]]}); N6 (c) reads the next one down only"
        out.append({"cut": cut.name, "cat": cut.cats[j], "rank": int(P["rank"][j]), "share": float(P["share"][j]),
                    "lo": float(P["lo"][j]), "hi": float(P["hi"][j]), "share_A": float(A["share"][j]),
                    "share_B": float(B["share"][j]), "points": float(P["points"][j]), "finding": not why,
                    "why_not": why, "note": note, "games_with": int(P["games_with"][j])})
    return out


def label(cut_name: str, c: str) -> str:
    return KIND_NAMES.get(c, c) if cut_name.startswith("2") else c


MONTH_NOTE = "a month's share is mostly how many games he played that month; it says little about his play"
LEFTOVER = {"none": "a leftover bucket: games with no speed recorded", "other": "a leftover bucket: the families outside the top 12"}


def fmt_cut(cut: Cut, P, A, B, fs, out, descriptive: bool = False):
    out.append(f"\n## {cut.name}")
    out.append(f"pooled: {P['n_games']} games, {P['total']:.2f} points lost ({P['total'] / P['n_games']:.3f} a game); "
               f"half A {A['n_games']} games, {A['total']:.2f}; half B {B['n_games']} games, {B['total']:.2f}")
    out.append(f"{'category':44s} {'rank':>4s} {'moves':>7s} {'games':>6s} {'points':>8s} {'share [95% CI]':>22s} "
               f"{'A share [CI] rank':>25s} {'B share [CI] rank':>25s}  {'per move':>8s}  verdict")
    fmap = {f["cat"]: f for f in fs}
    for j in np.argsort(P["rank"]):
        c = cut.cats[j]
        f = fmap[c]
        pm = P["points"][j] / P["moves"][j] if P["moves"][j] else float("nan")
        if descriptive:
            verdict = "(descriptive)"
        else:
            verdict = "FINDING" if f["finding"] else "not stable: " + "; ".join(f["why_not"])
            if f["finding"] and f["note"]:
                verdict += " (note: " + f["note"] + ")"
            if f["finding"] and c in LEFTOVER and cut.name[0] == "5":
                verdict += " (note: " + LEFTOVER[c] + ")"
            if f["finding"] and cut.name.startswith("5d"):
                verdict += " (note: " + MONTH_NOTE + ")"
        out.append(f"{label(cut.name, c)[:44]:44s} {P['rank'][j]:4d} {int(P['moves'][j]):7d} {int(P['games_with'][j]):6d} "
                   f"{P['points'][j]:8.2f} {P['share'][j]:7.3f} [{P['lo'][j]:.3f}, {P['hi'][j]:.3f}] "
                   f"{A['share'][j]:6.3f} [{A['lo'][j]:.3f}, {A['hi'][j]:.3f}] {A['rank'][j]:2d} "
                   f"{B['share'][j]:6.3f} [{B['lo'][j]:.3f}, {B['hi'][j]:.3f}] {B['rank'][j]:2d}  {pm:8.4f}  {verdict}")


def run_cut(cut, Ws, masks, out, allf):
    P = summarise(cut, masks["all"], Ws["all"])
    A = summarise(cut, masks["A"], Ws["A"])
    B = summarise(cut, masks["B"], Ws["B"])
    fs = findings(cut, P, A, B)
    fmt_cut(cut, P, A, B, fs, out)
    allf.extend(fs)
    return P, A, B


def trend(cut: Cut, games, sel: np.ndarray, rng, skip: frozenset = frozenset()) -> dict:
    idx = np.where(sel)[0]
    idx = np.array([i for i in idx if games[i]["month"] not in skip], dtype=int)
    months = [games[i]["month"] for i in idx]
    cnt = Counter(months)
    keep = [i for i, m in zip(idx, months) if cnt[m] >= TREND_MIN_GAMES]
    if not keep:
        return {}
    keep = np.array(keep)
    mlist = sorted({games[i]["month"] for i in keep})

    def mindex(m):
        y, mo = int(m[:4]), int(m[5:7])
        return y * 12 + mo - 1

    x0 = mindex(mlist[0])
    mi = {m: j for j, m in enumerate(mlist)}
    H = np.zeros((len(keep), len(mlist)))
    for r, i in enumerate(keep):
        H[r, mi[games[i]["month"]]] = 1
    x = np.array([mindex(m) - x0 for m in mlist], dtype=float)
    G, T = cut.G[keep], cut.T[keep]
    strata = [mi[games[i]["month"]] for i in keep]
    W = weights(rng, len(keep), C.N_BOOT, strata)

    def slope(Gm, Tm):     # Gm (months, cats) or (b, months, cats); Tm (months,) or (b, months)
        with np.errstate(invalid="ignore", divide="ignore"):
            y = Gm / Tm[..., None]
        w = Tm
        xm = (w * x).sum(-1) / w.sum(-1)
        dx = x - xm[..., None]
        ym = (w[..., None] * y).sum(-2) / w.sum(-1)[..., None]
        num = (w[..., None] * dx[..., None] * (y - ym[..., None, :])).sum(-2)
        den = (w * dx * dx).sum(-1)
        return num / den[..., None] * 12          # share per year

    Gm, Tm = H.T @ G, H.T @ T
    s = slope(Gm, Tm)
    bG = np.einsum("bn,nm,nc->bmc", W, H, G)
    bT = W @ H * 0
    bT = np.einsum("bn,nm,n->bm", W, H, T)
    bs = slope(bG, bT)
    with np.errstate(invalid="ignore", divide="ignore"):
        mshare = bG / bT[..., None]
    return {"months": mlist, "n_games": len(keep), "slope": s, "lo": np.percentile(bs, 2.5, axis=0),
            "hi": np.percentile(bs, 97.5, axis=0), "monthly": (Gm / Tm[:, None]), "month_games": H.sum(axis=0),
            "m_lo": np.nanpercentile(mshare, 2.5, axis=0), "m_hi": np.nanpercentile(mshare, 97.5, axis=0)}


def main() -> int:
    games_all, moves = load()
    games = [g for g in games_all if "drop" not in g and "error" not in g]
    dropped = Counter(g.get("drop", "error") for g in games_all if "drop" in g or "error" in g)
    by = defaultdict(list)
    for mv in moves:
        by[mv["key"]].append(mv)
    no_moves = sum(1 for g in games if not by[g["key"]])
    games = [g for g in games if by[g["key"]]]
    n = len(games)
    halves = np.array([g["half"] for g in games])
    masks = {"all": np.ones(n, bool), "A": halves == 0, "B": halves == 1}
    rng = np.random.default_rng(C.SEED)
    Ws = {k: weights(rng, int(m.sum()), C.N_BOOT) for k, m in masks.items()}
    fam_count = Counter()
    for g in games:
        fam_count[g["family"] or "none"] += len(by[g["key"]])
    top_f = {f for f, _ in fam_count.most_common(TOP_FAMILIES)}
    rep = set()
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    for fam, col in con.execute("SELECT family, color FROM repertoire WHERE saved = 1"):
        rep.add((fam, col))
    con.close()

    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    from zugzwang.core.database import standard_run_sql
    n_copy = con.execute("SELECT count(*) FROM games").fetchone()[0]
    no_run = con.execute("SELECT count(*) FROM games g WHERE NOT EXISTS (SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id)").fetchone()[0]
    no_std = con.execute(f"""SELECT count(*) FROM games g WHERE EXISTS (SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id)
        AND NOT EXISTS (SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id AND r.completed_at IS NOT NULL
        AND {standard_run_sql('r')})""").fetchone()[0]
    con.close()
    tot_lines = []
    for k, lab in (("all", "pooled"), ("A", "half A"), ("B", "half B")):
        T = np.array([sum(m["L"] for m in by[g["key"]]) for g in games])[masks[k]]
        bt = Ws[k] @ T
        nk = int(masks[k].sum())
        tot_lines.append(f"{lab}: {nk} games, {T.sum():.2f} points lost [{np.percentile(bt, 2.5):.2f}, {np.percentile(bt, 97.5):.2f}], "
                         f"{T.sum() / nk:.3f} a game [{np.percentile(bt, 2.5) / nk:.3f}, {np.percentile(bt, 97.5) / nk:.3f}]")
    out = [f"POINTS-0 B: where his points go (COACH.md \"POINTS-0\", N3-N6). Copy of {C.BACKUP.name}; no engine.",
           f"Population: {n} games, {len(moves)} moves of his; games measure.py dropped: {dict(dropped) or 'none'}; "
           f"games with no move of his: {no_moves}; "
           f"half A {int(masks['A'].sum())} games, half B {int(masks['B'].sum())}.",
           f"Bootstrap: {C.N_BOOT} resamples of games, seed {C.SEED}; 95 % percentile intervals. A share is the category's points "
           "lost over all his points lost in the same games. 'per move' = points lost per move in the category.",
           "Stored coach moments (version 3) against today's code (K3'/K4'): " +
           ", ".join(f"{k} {v}" for k, v in Counter({True: "same", False: "differ", None: "absent"}[g["stored_same"]]
                                                       for g in games).items()),
           f"Maia rows (N1): {dict(Counter(mv['maia'] for mv in moves))}",
           f"Games in the copy {n_copy}: no analysis run {no_run}; runs but no complete standard run {no_std}; read by measure.py "
           f"{len(games_all)}; with no move of his {no_moves}; in the population {n}.",
           "Totals (points lost, game bootstrap): " + "; ".join(tot_lines)]
    allf: list[dict] = []
    cuts = {
        "1 phase": build("1 phase", games, by, lambda g, m: m["phase"], ["opening", "middlegame", "endgame"]),
        "2 kind": build("2 kind", games, by, lambda g, m: m["kind"]),
        "2b kind, the second assignment (no time, no opening)": build("2b kind, the second assignment (no time, no opening)",
                                                                       games, by, lambda g, m: m["kind2"]),
        "3 position before the move": build("3 position before the move", games, by, lambda g, m: m["position"],
                                            ["winning", "level", "losing"]),
        "4 findability at his level": build("4 findability at his level", games, by, lambda g, m: m["find"]),
        "5a time control": build("5a time control", games, by, lambda g, m: g["speed"]),
        "5b colour": build("5b colour", games, by, lambda g, m: g["colour"], ["white", "black"]),
        "5d month": build("5d month", games, by, lambda g, m: g["month"]),
        "5c opening family": build("5c opening family", games, by,
                                   lambda g, m: (g["family"] or "none") if (g["family"] or "none") in top_f else "other"),
    }
    res = {}
    for name, cut in cuts.items():
        res[name] = run_cut(cut, Ws, masks, out, allf)

    # the opening, and where (K1 and K6 moves): descriptive
    out.append("\n## 2, the opening and where (K1 and K6 moves; descriptive, no finding rule)")
    def where(g, m):
        if m["kind"] not in ("book", "opening"):
            return None
        if m["kind"] == "book":
            return "in the book"
        s = m["since_exit"] or 0
        b = "1-4" if s <= 4 else "5-8" if s <= 8 else "9+"
        return f"out of book, his move {b} since; {g['exit_side']} left first"
    cw = build("where", games, by, where)
    P, A, B = summarise(cw, masks["all"], Ws["all"]), summarise(cw, masks["A"], Ws["A"]), summarise(cw, masks["B"], Ws["B"])
    fmt_cut(cw, P, A, B, findings(cw, P, A, B), out, descriptive=True)
    # N5.2: the ply the game left the book (the first ply not flagged as book), with the K6 points of games by that ply
    def exit_bin(g):
        e = g["exit_ply"]
        return "all book" if e is None else "ply 0-5" if e <= 5 else "ply 6-9" if e <= 9 else "ply 10-13" if e <= 13 else "ply 14+"
    ce = build("the ply the game left the book (K6 moves)", games, by, lambda g, m: exit_bin(g) if m["kind"] == "opening" else None,
               ["ply 0-5", "ply 6-9", "ply 10-13", "ply 14+", "all book"])
    P, A, B = summarise(ce, masks["all"], Ws["all"]), summarise(ce, masks["A"], Ws["A"]), summarise(ce, masks["B"], Ws["B"])
    fmt_cut(ce, P, A, B, findings(ce, P, A, B), out, descriptive=True)
    ex = [g["exit_ply"] for g in games if g["exit_ply"] is not None]
    q = np.percentile(ex, [25, 50, 75])
    out.append(f"the ply the game left the book: {len(ex)} games; quartiles {q[0]:.0f}, {q[1]:.0f}, {q[2]:.0f}; he left it first in "
               f"{sum(g['exit_side'] == 'him' for g in games)} games, the opponent in {sum(g['exit_side'] == 'opponent' for g in games)}")
    def in_rep(g, m):
        if m["kind"] not in ("book", "opening"):
            return None
        return "repertoire family" if (g["family"], g["colour"]) in rep else "not in his repertoire"
    cr = build("repertoire", games, by, in_rep)
    P, A, B = summarise(cr, masks["all"], Ws["all"]), summarise(cr, masks["A"], Ws["A"]), summarise(cr, masks["B"], Ws["B"])
    fmt_cut(cr, P, A, B, findings(cr, P, A, B), out, descriptive=True)
    out.append(f"his repertoire (the copy's, saved): {sorted(rep)}")

    # time across kinds (clocked games): the second assignment split by K2's clock rule
    out.append("\n## 2, time across kinds (clocked games; the second assignment's kinds, clock low or not)")
    clocked = np.array([bool(g["clocked"]) for g in games])
    ct = build("time x kind", games, by, lambda g, m: (m["kind2"] + (" | clock low" if m["time_low"] else " | clock ok"))
               if g["clocked"] else None)
    Wc = weights(rng, int(clocked.sum()), C.N_BOOT)
    P = summarise(ct, clocked, Wc)
    for j in np.argsort(P["rank"]):
        out.append(f"{ct.cats[j]:34s} moves {int(P['moves'][j]):7d} points {P['points'][j]:8.2f} share {P['share'][j]:.3f} "
                   f"[{P['lo'][j]:.3f}, {P['hi'][j]:.3f}] per move {P['points'][j] / max(P['moves'][j], 1):.4f}")
    out.append(f"(clocked games: {int(clocked.sum())} of {n}; share of the clocked games' points)")

    # N5.3: the games he was winning and did not win
    out.append("\n## 3, the games he was winning and did not win (win_prob before one of his moves not in the book)")
    for thr in (0.70, 0.80, 0.90):
        firsts = {}
        for g in games:
            if g["result"] == "win":
                pass
            for m in by[g["key"]]:
                if not m["book"] and m["wp"] >= thr:
                    firsts[g["key"]] = m["ply"]
                    break
        had = [g for g in games if g["key"] in firsts]
        nw = [g for g in had if g["result"] != "win"]
        k = len(nw)
        lo, hi = wilson(k, len(had))
        after = sum(m["L"] for g in nw for m in by[g["key"]] if m["ply"] >= firsts[g["key"]])
        tot = sum(m["L"] for g in games for m in by[g["key"]])
        out.append(f"threshold {thr:.2f}{' (N5.3)' if thr == 0.80 else ''}: {len(had)} games reached it, {k} not won "
                   f"({k / max(len(had), 1):.3f} [{lo:.3f}, {hi:.3f}]: {sum(g['result'] == 'draw' for g in nw)} drawn, "
                   f"{sum(g['result'] == 'loss' for g in nw)} lost); their points lost from that move on {after:.2f} "
                   f"= {after / tot:.3f} of all his points")
        if thr == 0.80:
            sel = np.array([g["key"] in firsts and g["result"] != "win" for g in games])
            for nm, f in (("kind", "kind"), ("phase", "phase")):
                cx = build(f"winning, not won, by {nm}", games, by,
                           lambda g, m, f=f: m[f] if (g["key"] in firsts and g["result"] != "win"
                                                      and m["ply"] >= firsts[g["key"]]) else None)
                Wx = weights(rng, int(sel.sum()), C.N_BOOT)
                G, Mx = cx.G[sel], cx.M[sel]
                pts = G.sum(axis=0)
                bs = (Wx @ G) / (Wx @ G).sum(axis=1)[:, None]
                out.append(f"  by {nm} (share of these games' points from the first winning move on):")
                for j in np.argsort(-pts):
                    out.append(f"    {label('2' if nm == 'kind' else '', cx.cats[j]):44s} moves {int(Mx[:, j].sum()):6d} points "
                               f"{pts[j]:7.2f} share {pts[j] / pts.sum():.3f} [{np.percentile(bs[:, j], 2.5):.3f}, "
                               f"{np.percentile(bs[:, j], 97.5):.3f}]")

    # findings summary
    fl = [f for f in allf if f["finding"]]
    out.append("\n## Findings (N6): " + str(len(fl)))
    for f in sorted(fl, key=lambda f: -f["share"]):
        out.append(f"{f['cut']}: {label(f['cut'], f['cat'])}: share {f['share']:.3f} [{f['lo']:.3f}, {f['hi']:.3f}], "
                   f"rank {f['rank']}, half A {f['share_A']:.3f}, half B {f['share_B']:.3f}" +
                   (f" (note: {MONTH_NOTE})" if f["cut"].startswith("5d") else ""))
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "b_shares.out").write_text("\n".join(out) + "\n")

    # N5.5: trends
    mc = Counter(g["month"] for g in games)
    tout = ["POINTS-0 B: trends (N5.5): each category's share per month (months with at least 10 games), its weighted "
            "least-squares slope over the month index, as share per year, with a game bootstrap within months. Growing or "
            "shrinking: the slope's interval excludes zero on both halves with the same sign, and (N6) at least 30 games carry a "
            "loss in the category.",
            "His games by month: " + ", ".join(f"{m} {c}" for m, c in sorted(mc.items())) + ". The months used are not evenly "
            "spaced: 2023-02 stands 37 months before the next; 2026-12 is a part-month (the backup is of 2026-12-02). The "
            "sensitivity line under each category drops those two months; it is reported, not the rule."]
    gw_all = {}
    for name in cuts:
        P0 = summarise(cuts[name], masks["all"], Ws["all"])
        for j, c in enumerate(cuts[name].cats):
            gw_all[(name, c)] = int(P0["games_with"][j])
    trends = []
    for name in ("1 phase", "2 kind", "2b kind, the second assignment (no time, no opening)", "3 position before the move",
                 "4 findability at his level"):
        cut = cuts[name]
        tr = {k: trend(cut, games, masks[k], rng) for k in ("all", "A", "B")}
        sens = {k: trend(cut, games, masks[k], rng, frozenset({"2023-02", "2026-12"})) for k in ("all", "A", "B")}
        tout.append(f"\n## {name}: months {tr['all']['months'][0]} to {tr['all']['months'][-1]}, {len(tr['all']['months'])} "
                    f"months, {tr['all']['n_games']} games (A {tr['A']['n_games']}, B {tr['B']['n_games']})")
        for j, c in enumerate(cut.cats):
            sa, sb = tr["A"]["slope"][j], tr["B"]["slope"][j]
            stable = ((tr["A"]["lo"][j] > 0 and tr["B"]["lo"][j] > 0) or (tr["A"]["hi"][j] < 0 and tr["B"]["hi"][j] < 0))
            few = gw_all[(name, c)] < MIN_GAMES
            verdict = ("FINDING: " + ("growing" if sa > 0 else "shrinking")) if stable and not few else "not stable"
            if stable and few:
                verdict += f" (the slopes agree, but fewer than {MIN_GAMES} games carry a loss in it)"
            stable = stable and not few
            s_ok = ((sens["A"]["lo"][j] > 0 and sens["B"]["lo"][j] > 0) or (sens["A"]["hi"][j] < 0 and sens["B"]["hi"][j] < 0))
            sens_line = (f"    sensitivity without 2023-02 and 2026-12: pooled {sens['all']['slope'][j]:+.3f} "
                         f"[{sens['all']['lo'][j]:+.3f}, {sens['all']['hi'][j]:+.3f}]  A {sens['A']['slope'][j]:+.3f}  "
                         f"B {sens['B']['slope'][j]:+.3f}  " + (("would read " + ("growing" if sens["A"]["slope"][j] > 0 else
                         "shrinking")) if s_ok and not few else "would read not stable"))
            tout.append(f"{label(name, c)[:44]:44s} pooled {tr['all']['slope'][j]:+.3f} [{tr['all']['lo'][j]:+.3f}, "
                        f"{tr['all']['hi'][j]:+.3f}]  A {sa:+.3f} [{tr['A']['lo'][j]:+.3f}, {tr['A']['hi'][j]:+.3f}]  "
                        f"B {sb:+.3f} [{tr['B']['lo'][j]:+.3f}, {tr['B']['hi'][j]:+.3f}]  {verdict}")
            tout.append(sens_line)
            trends.append({"cut": name, "cat": c, "slope": float(tr["all"]["slope"][j]), "finding": stable,
                           "A": float(sa), "B": float(sb), "sensitivity_finding": bool(s_ok and not few)})
        tout.append("  per month, pooled share [95 % interval] (games):")
        for j, c in enumerate(cut.cats):
            tout.append(f"    {label(name, c)[:40]:40s} " + "  ".join(
                f"{m} {tr['all']['monthly'][i][j]:.2f} [{tr['all']['m_lo'][i][j]:.2f}, {tr['all']['m_hi'][i][j]:.2f}]"
                for i, m in enumerate(tr["all"]["months"])))
        tout.append("    games: " + ", ".join(f"{m} {int(tr['all']['month_games'][i])}" for i, m in enumerate(tr["all"]["months"])))
    (C.SCRATCH / "b_trend.out").write_text("\n".join(tout) + "\n")

    # N5.6: the deciding move
    dout = ["POINTS-0 B: the deciding move of each game he did not win (N5.6): game_report.point_of_no_return over the stored "
            "estimates; decided against him: his last move before that position; else his move with the largest loss."]
    nw = [g for g in games if g["result"] != "win" and g["deciding"]]
    mv_at = {(m["key"], m["ply"]): m for m in moves}
    dout.append(f"games not won: {len(nw)} ({sum(g['result'] == 'loss' for g in nw)} lost, {sum(g['result'] == 'draw' for g in nw)} "
                f"drawn); how chosen: {dict(Counter(g['deciding']['how'] for g in nw))}")
    dec = []
    for field in ("kind", "kind2", "phase", "position", "find"):
        dout.append(f"\n## by {field}")
        cnt = {k: Counter() for k in ("all", 0, 1)}
        for g in nw:
            m = mv_at[(g["key"], g["deciding"]["ply"])]
            cnt["all"][m[field]] += 1
            cnt[g["half"]][m[field]] += 1
        tot = {k: sum(v.values()) for k, v in cnt.items()}
        ranked = [c for c, _ in cnt["all"].most_common()]
        for i, c in enumerate(ranked):
            lo, hi = wilson(cnt["all"][c], tot["all"])
            rA = [x for x, _ in cnt[0].most_common()].index(c) + 1 if c in cnt[0] else None
            rB = [x for x, _ in cnt[1].most_common()].index(c) + 1 if c in cnt[1] else None
            verdict = ""
            if i == 0:
                _, hi2 = wilson(cnt["all"][ranked[1]], tot["all"]) if len(ranked) > 1 else (0, 0)
                ok = lo > hi2 and rA == 1 and rB == 1
                verdict = "FINDING" if ok else "not stable"
                dec.append({"field": field, "cat": c, "finding": ok, "share": cnt["all"][c] / tot["all"]})
            dout.append(f"{(KIND_NAMES.get(c, c) if field.startswith('kind') else c)[:44]:44s} {cnt['all'][c]:5d} {cnt['all'][c] / tot['all']:.3f} [{lo:.3f}, {hi:.3f}]"
                        f"  A {cnt[0][c]} ({cnt[0][c] / max(tot[0], 1):.3f}, rank {rA})  B {cnt[1][c]} "
                        f"({cnt[1][c] / max(tot[1], 1):.3f}, rank {rB})  {verdict}")
    (C.SCRATCH / "b_deciding.out").write_text("\n".join(dout) + "\n")
    json.dump({"findings": allf, "trends": trends, "deciding": dec}, open(C.SCRATCH / "b_findings.json", "w"), indent=1,
              default=float)

    # the committed set: every move, keyed by platform game id + ply (the measurement house rule)
    with gzip.open(C.SCRATCH / "b_moves.set.txt.gz", "wt") as f:
        f.write("key\tply\thalf\tL\tphase\tkind\tkind2\tposition\tfind\tspeed\tcolour\tmonth\n")
        gk = {g["key"]: g for g in games}
        for m in moves:
            g = gk.get(m["key"])
            if g is None:
                continue
            f.write(f"{m['key']}\t{m['ply']}\t{g['half']}\t{m['L']:.4f}\t{m['phase']}\t{m['kind']}\t{m['kind2']}\t"
                    f"{m['position']}\t{m['find']}\t{g['speed']}\t{g['colour']}\t{g['month']}\n")
    print("\n".join(out[-len(fl) - 2:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

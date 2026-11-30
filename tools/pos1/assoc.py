"""POS-1 C: L2 and L3 (POSITIONAL.md "Models", "Pass rules"). No engine; pure Python (the venv has no numpy).

Library + CLI over the positions table (positions.py):

    python tools/pos1/assoc.py choose <positions_ow.tsv> <positions_li.tsv> <ow_windows.tsv>   # half A: T, then N
    python tools/pos1/assoc.py judge <positions_li.tsv> --N 8 --T T2 [--set li] [--half 1]     # half B: L2, L3

Every model is one regressor at a time after demeaning y and x within the cells of fixed effects (Frisch-Waugh), with
standard errors clustered by game (CR1: G/(G-1) x (n-1)/(n-1-C), C = the cells). Effects are in win-probability points
per one standard deviation of x (x = the feature's value for the mover minus the opponent's).
"""
from __future__ import annotations

import math
import sys
from array import array
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.core.stats import normal_two_sided_p  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402

NAN = float("nan")
NS = (4, 8, 16)
BAND_MIN = 5000
PLAYER_MIN = 30


class Table:
    """The positions of one set and half, as typed columns (array module: about 8 bytes a cell)."""

    def __init__(self, path: str, set_: str, half: str | None, windows: dict | None = None, drop: set | None = None):
        self.cats: dict[str, dict[str, int]] = defaultdict(dict)
        cols_i = ["key", "colour", "band", "speed", "pressure", "eco", "struct", "phase", "mat", "T1", "T2", "T3", "S", "acct",
                  "own", "R", "ply"]
        cols_f = ["E", "E4", "E8", "E16", "score"]
        self.i = {c: array("i") for c in cols_i}
        self.f = {c: array("d") for c in cols_f}
        self.x = {n: array("i") for n in Fe.FEATURES}
        self.m = {n: array("i") for n in Fe.FEATURES}      # the mover's own value
        self.o = {n: array("i") for n in Fe.FEATURES}      # the opponent's
        self.keys: list[str] = []
        with open(path) as fh:
            head = fh.readline().rstrip("\n").split("\t")
            ix = {h: k for k, h in enumerate(head)}
            for line in fh:
                r = line.rstrip("\n").split("\t")
                if r[ix["set"]] != set_ or (half is not None and r[ix["half"]] != half):
                    continue
                key = r[ix["key"]]
                if drop and key in drop:
                    continue
                self.i["key"].append(self.cat("key", key))
                for c, h in (("colour", "mover"), ("band", "band"), ("speed", "speed"), ("eco", "eco_fam"), ("struct", "struct"),
                             ("phase", "phase"), ("acct", "account")):
                    self.i[c].append(self.cat(c, r[ix[h]]))
                p = r[ix["pressure"]]
                self.i["pressure"].append(int(p) if p else 2)
                self.i["mat"].append(max(-4, min(4, int(r[ix["mat"]]))))
                for c in ("T1", "T2", "T3"):
                    self.i[c].append(int(r[ix[c]]))
                s = r[ix["S"]]
                self.i["S"].append(int(s) if s else -1)
                self.i["own"].append(1 if r[ix["account"]] == "owner" else 0)
                rt = r[ix["rating"]]
                self.i["R"].append(int(rt) if rt else -1)
                ply = int(r[ix["ply"]])
                self.i["ply"].append(ply)
                for c, h in (("E", "E"), ("E4", "E4"), ("E8", "E8"), ("E16", "E16"), ("score", "score")):
                    v = r[ix[h]]
                    self.f[c].append(float(v) if v else NAN)
                for n in Fe.FEATURES:
                    a, b = r[ix[n]].split(":")
                    a, b = int(a), int(b)
                    self.m[n].append(a)
                    self.o[n].append(b)
                    self.x[n].append(a - b)
                if windows is not None:
                    self.keys.append(f"{key}:{ply}")
        self.n = len(self.i["key"])
        self.rec = None
        if windows is not None:
            self.rec = array("i", (windows.get(k, -1) for k in self.keys))
            self.keys = []

    def sd(self, feature: str) -> float:
        """The SD of x (mover minus opponent) over every row of the table (the half's positions)."""
        if not hasattr(self, "_sd"):
            self._sd = {}
        if feature not in self._sd:
            xs = self.x[feature]
            n = len(xs)
            m = sum(xs) / max(1, n)
            self._sd[feature] = math.sqrt(sum((v - m) ** 2 for v in xs) / max(1, n - 1))
        return self._sd[feature]

    def cat(self, col: str, v: str) -> int:
        d = self.cats[col]
        if v not in d:
            d[v] = len(d)
        return d[v]

    def name(self, col: str, code: int) -> str:
        for k, v in self.cats[col].items():
            if v == code:
                return k
        return "?"


def cells(t: Table, rows: list[int], spec: tuple[str, ...]) -> list[int]:
    """The fixed-effect cell of each row, as ints."""
    ids: dict[tuple, int] = {}
    out = []
    ev = t.f["E"]
    for r in rows:
        k = []
        for s in spec:
            if s == "evbin":
                k.append(min(9, int(ev[r] // 10)))
            else:
                k.append(t.i[s][r])
        k = tuple(k)
        if k not in ids:
            ids[k] = len(ids)
        out.append(ids[k])
    return out


def demean(vals: list[float], cell: list[int]) -> list[float]:
    s, c = defaultdict(float), defaultdict(int)
    for v, k in zip(vals, cell):
        s[k] += v
        c[k] += 1
    return [v - s[k] / c[k] for v, k in zip(vals, cell)]


def fit(y: list[float], x: list[float], cell: list[int], clus: list[int]) -> dict:
    """y on x with cell fixed effects; clustered SE. Returns beta, se, z, p, n, G, sd (of raw x), effect per SD."""
    n = len(y)
    if n < 50:
        return {"n": n}
    yt, xt = demean(y, cell), demean(x, cell)
    sxx = sum(v * v for v in xt)
    if sxx <= 0:
        return {"n": n, "beta": 0.0, "se": NAN, "z": 0.0, "p": 1.0, "sd": 0.0, "eff": 0.0, "lo": 0.0, "hi": 0.0}
    beta = sum(a * b for a, b in zip(xt, yt)) / sxx
    score = defaultdict(float)
    for a, b, g in zip(xt, yt, clus):
        score[g] += a * (b - beta * a)
    G = len(score)
    C = len(set(cell))
    adj = (G / max(1, G - 1)) * ((n - 1) / max(1, n - 1 - C))
    var = adj * sum(v * v for v in score.values()) / (sxx * sxx)
    se = math.sqrt(var)
    mx = sum(x) / n
    sd = math.sqrt(sum((v - mx) ** 2 for v in x) / max(1, n - 1))
    z = beta / se if se > 0 else 0.0
    return {"n": n, "G": G, "beta": beta, "se": se, "z": z, "p": normal_two_sided_p(z), "sd": sd, "eff": beta * sd,
            "lo": (beta - 1.959963984540054 * se) * sd, "hi": (beta + 1.959963984540054 * se) * sd}


def outcome(t: Table, r: int, which: str) -> float:
    E = t.f["E"][r]
    if which == "Y2":
        s = t.f["score"][r]
        return s - E
    v = t.f[which.replace("Y1_", "E")][r]
    return v - E


def rows_where(t: Table, quiet: str | None, N: int, T: str, extra=None) -> list[int]:
    """quiet: None (all), "quiet" or "tactical" by proxy T (or "REC" for the record) firing at an offset < N."""
    out = []
    w = t.rec if T == "REC" else t.i[T]
    for r in range(t.n):
        if quiet is not None:
            o = w[r]
            tact = 0 <= o < N
            if (quiet == "quiet") == tact:
                continue
        if extra is not None and not extra(r):
            continue
        out.append(r)
    return out


def model(t: Table, rows: list[int], feature: str, which: str, spec: tuple[str, ...], x_kind: str = "x") -> dict:
    keep = [r for r in rows if not math.isnan(outcome(t, r, which))] if which != "E" else list(rows)
    if which == "E":
        y = [t.f["E"][r] for r in keep]
    else:
        y = [outcome(t, r, which) for r in keep]
    xs = {"x": t.x, "m": t.m, "o": t.o}[x_kind][feature]
    x = [float(xs[r]) for r in keep]
    return fit(y, x, cells(t, keep, spec), [t.i["key"][r] for r in keep])


def prep(t: Table, rows: list[int], which: str, spec: tuple[str, ...]) -> dict:
    """The outcome demeaned once for a row set and a cell spec, to fit every feature against."""
    if which == "E":
        keep = list(rows)
        y = [t.f["E"][r] for r in keep]
    else:
        keep = [r for r in rows if not math.isnan(outcome(t, r, which))]
        y = [outcome(t, r, which) for r in keep]
    cell = cells(t, keep, spec)
    return {"keep": keep, "yt": demean(y, cell), "cell": cell, "clus": [t.i["key"][r] for r in keep],
            "C": len(set(cell))}


def fit_x(t: Table, p: dict, feature: str, x_kind: str = "x") -> dict:
    keep, yt, cell, clus, C = p["keep"], p["yt"], p["cell"], p["clus"], p["C"]
    n = len(keep)
    if n < 50:
        return {"n": n}
    xs = {"x": t.x, "m": t.m, "o": t.o}[x_kind][feature]
    x = [float(xs[r]) for r in keep]
    xt = demean(x, cell)
    sxx = sum(v * v for v in xt)
    # POSITIONAL.md "Feature value in the models": per one SD of x over the half's positions (all rows of the table),
    # the same scale for every fit of a feature (checker C, 3)
    sd = t.sd(feature) if x_kind == "x" else math.sqrt(sum((v - sum(x) / n) ** 2 for v in x) / max(1, n - 1))
    if sxx <= 1e-12:
        return {"n": n, "beta": 0.0, "se": NAN, "z": 0.0, "p": 1.0, "sd": sd, "eff": 0.0, "lo": 0.0, "hi": 0.0, "G": 0}
    beta = sum(a * b for a, b in zip(xt, yt)) / sxx
    score = defaultdict(float)
    for a, b, g in zip(xt, yt, clus):
        score[g] += a * (b - beta * a)
    G = len(score)
    adj = (G / max(1, G - 1)) * ((n - 1) / max(1, n - 1 - C))
    se = math.sqrt(adj * sum(v * v for v in score.values()) / (sxx * sxx))
    z = beta / se if se > 0 else 0.0
    return {"n": n, "G": G, "beta": beta, "se": se, "z": z, "p": normal_two_sided_p(z), "sd": sd, "eff": beta * sd,
            "lo": (beta - 1.959963984540054 * se) * sd, "hi": (beta + 1.959963984540054 * se) * sd}


def holm(ps: list[float], alpha: float = 0.05) -> list[bool]:
    order = sorted(range(len(ps)), key=lambda k: ps[k])
    ok = [False] * len(ps)
    m = len(ps)
    for rank, k in enumerate(order):
        if ps[k] <= alpha / (m - rank):
            ok[k] = True
        else:
            break
    return ok


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def fmt(m: dict) -> str:
    if "beta" not in m:
        return f"n={m.get('n', 0)} (too few)"
    return (f"{m['eff']:+.3f} [{m['lo']:+.3f}, {m['hi']:+.3f}] z={m['z']:+.2f} n={m['n']:,} G={m.get('G', 0):,}")

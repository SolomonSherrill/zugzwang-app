"""POS-1 C: what half A chooses (POSITIONAL.md "Tactics", "Outcomes"): the tactics proxy T, then the primary N.

    python tools/pos1/choose.py T <positions_ow.tsv> <ow_windows.tsv>
    python tools/pos1/choose.py N <positions_li.tsv> --T T2

T: on half A of the owner's positions, for each window N in (4, 8, 16), each board-only proxy (T1, T2, T3) and the
evaluation-swing proxy S against the TIMELINE-1 record (an AVAILABLE event in the window): recall, precision, F1. The chosen
proxy is the board-only one with the best mean F1 over the three windows. N: on half A of the Lichess positions, quiet by
the chosen proxy, M1 pooled for Y1 at each N; the chosen N has the largest mean |z| over the non-control features.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.pos1 import assoc as A  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402

M1 = ("colour", "phase", "mat", "evbin", "speed", "pressure", "band")


def windows(path: str) -> dict[str, int]:
    out = {}
    with open(path) as f:
        f.readline()
        for line in f:
            k, p, r = line.rstrip("\n").split("\t")
            out[f"{k}:{p}"] = int(r)
    return out


def prf(t: A.Table, proxy: str, N: int) -> tuple[float, float, float, int, int]:
    tp = fp = fn = 0
    for r in range(t.n):
        rec = 0 <= t.rec[r] < N
        o = t.i[proxy][r]
        pr = 0 <= o < N
        tp += rec and pr
        fp += pr and not rec
        fn += rec and not pr
    rc = tp / max(1, tp + fn)
    pc = tp / max(1, tp + fp)
    f1 = 2 * rc * pc / max(1e-9, rc + pc)
    return rc, pc, f1, tp + fn, t.n


def report_T(t: A.Table, label: str) -> dict[str, float]:
    mean = {}
    for proxy in ("T1", "T2", "T3", "S"):
        f1s = []
        for N in A.NS:
            rc, pc, f1, pos, n = prf(t, proxy, N)
            lo_r, hi_r = A.wilson(round(rc * pos), pos)
            print(f"  {label} {proxy} N={N:>2}: recall {rc:.3f} [{lo_r:.3f}, {hi_r:.3f}] (of {pos:,} windows with an idea), "
                  f"precision {pc:.3f}, F1 {f1:.3f}; {n:,} positions")
            f1s.append(f1)
        mean[proxy] = sum(f1s) / len(f1s)
        print(f"  {label} {proxy}: mean F1 {mean[proxy]:.3f}")
    return mean


def main() -> int:
    what = sys.argv[1]
    if what == "T":
        w = windows(sys.argv[3])
        t = A.Table(sys.argv[2], "ow", "0", windows=w)
        print(f"half A of the owner's positions: {t.n:,}")
        mean = report_T(t, "half A")
        best = max(("T1", "T2", "T3"), key=lambda p: mean[p])
        print(f"CHOSEN on half A: T = {best} (mean F1 {mean[best]:.3f}; S, which reads the outcome, is not eligible)")
    elif what == "N":
        T = sys.argv[sys.argv.index("--T") + 1]
        t = A.Table(sys.argv[2], "li", "0")
        print(f"half A of the Lichess positions: {t.n:,}; quiet by {T}")
        best, best_v = None, -1.0
        for N in A.NS:
            rows = A.rows_where(t, "quiet", N, T)
            zs = []
            for f in Fe.FEATURES:
                if f in Fe.CONTROLS:
                    continue
                m = A.model(t, rows, f, f"Y1_{N}", M1)
                zs.append(abs(m.get("z", 0.0)))
            v = sum(zs) / len(zs)
            print(f"  N={N}: {len(rows):,} quiet positions; mean |z| over {len(zs)} features (M1 pooled, Y1) {v:.2f}")
            if v > best_v:
                best, best_v = N, v
        print(f"CHOSEN on half A: N = {best}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

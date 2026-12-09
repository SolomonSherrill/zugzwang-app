"""LEVEL-1 B1, B2, B4 (COACH.md "LEVEL-1", P3-P5, P7), from maia_pass.py's rows. No engine, no Maia (the rows hold its output).

    python tools/level1/measure.py <maia_rows.jsonl.gz> <copy.db> <out dir>

Writes <out>/b1_found.out, b2_slow.out, b4_critical.out, and the keyed sets (platform game id + ply per item):
d_set.set.txt.gz (the decision set D: key, ply, half, found, p_best), slow_b.set.txt.gz (half B's moments).
"""
from __future__ import annotations

import gzip
import io
import itertools
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.level1 import stats as S  # noqa: E402
from zugzwang.core.classification import WPL_INACCURACY, win_prob  # noqa: E402

MISSES = ("inaccuracy", "mistake", "miss", "blunder")
GRID_H = (0.15, 0.25, 0.35)
GRID_S = (0.20, 0.30, 0.40)
GRID_F = (1, 2, 3, 5)
GRID_L = (0.10, 0.25, 0.40)
GRID_W = (0.55, 0.70, 0.80)            # P5′
GRID_S2 = (0.10, 0.20, 0.30)           # P5′
CRIT_H = (0.15, 0.25, 0.35)
CRIT_S = (0.10, 0.20, 0.30)


def load(path: str) -> list[dict]:
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def in_d(r: dict) -> bool:
    """P3: not a book ply; a best and a second line; the best's win probability at least WPL_INACCURACY above the second's."""
    if r["book"] or not r["best"] or r["second"] is None or r["p_best"] is None:
        return False
    if r["ss"][0] is None and r["ss"][1] is None:
        return False
    return gap(r) >= WPL_INACCURACY


def gap(r: dict) -> float:
    return win_prob(*r["sb"]) - win_prob(*r["ss"])


def shown(p: float) -> str:
    """P4's rounding: the nearest 5 %; below 15 % "less than 15 %"; 95 % or more "more than 95 %"."""
    if p < 0.15:
        return "less than 15 %"
    if p >= 0.95:
        return "more than 95 %"
    return f"{int(round(p * 20)) * 5} %"


def phases(db: str) -> dict[str, tuple]:
    import chess
    import chess.pgn
    from zugzwang.core.divider import divide
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out = {}
    for ext, pgn in con.execute("SELECT external_id, pgn FROM games WHERE source = 'chesscom'"):
        g = chess.pgn.read_game(io.StringIO(pgn))
        b = g.board()
        pl = [b.board_fen()]
        for m in g.mainline_moves():
            b.push(m)
            pl.append(b.board_fen())
        out[str(ext)] = divide(pl)
    return out


def b1(rows: list[dict], out: list[str]) -> None:
    D = [r for r in rows if in_d(r)]
    out.append(f"His moves with Maia's output: {len(rows):,} in {len({r['key'] for r in rows}):,} games. "
               f"Decision set D (P3): {len(D):,} moves in {len({r['key'] for r in D}):,} games.")
    off = Counter(r["off"] for r in rows)
    out.append("His rating against the ChessGoals table (P2), moves: " + ", ".join(f"{k} {v:,}" for k, v in sorted(off.items())))
    elos = sorted(r["elo"] for r in rows)
    out.append(f"His converted rating fed to Maia: median {elos[len(elos)//2]}, 10th percentile {elos[len(elos)//10]}, "
               f"90th {elos[len(elos)*9//10]}")
    for name, sub in (("half A", [r for r in D if r["half"] == 0]), ("half B", [r for r in D if r["half"] == 1]),
                      ("pooled", D)):
        p = np.array([r["p_best"] for r in sub])
        y = np.array([1 if r["played"] == r["best"] else 0 for r in sub])
        g = np.array([r["key"] for r in sub])
        W = S.boot_weights(g)
        a = S.auc_w(p, y)
        ab = S.auc_w(p, y, W)
        edges = S.bins_equal(p)
        e = S.ece_w(p, y, edges)
        eb = S.ece_w(p, y, edges, W)
        k = int(y.sum())
        lo, hi = S.wilson(k, len(y))
        out.append("")
        out.append(f"### B1, {name}: n {len(y):,} in {len(set(g)):,} games; his found rate {k / len(y):.3f} ({lo:.3f} to {hi:.3f}); "
                   f"mean p(best) {p.mean():.3f}")
        out.append(f"AUC of p(best) for found: {a:.3f} (95% {S.ci(ab)[0]:.3f} to {S.ci(ab)[1]:.3f}); "
                   f"ECE (10 equal-count bins): {e:.3f} (95% {S.ci(eb)[0]:.3f} to {S.ci(eb)[1]:.3f})")
        out.append("")
        out.append("| bin | n | mean p(best) | his found rate | Wilson 95% | observed - predicted |")
        out.append("|---|---|---|---|---|---|")
        b = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, 9)
        for i in range(10):
            m = b == i
            n = int(m.sum())
            if not n:
                continue
            kk = int(y[m].sum())
            wl, wh = S.wilson(kk, n)
            out.append(f"| {edges[i]:.3f} to {min(edges[i+1], 1):.3f} | {n:,} | {p[m].mean():.3f} | {kk / n:.3f} | "
                       f"{wl:.3f} to {wh:.3f} | {kk / n - p[m].mean():+.3f} |")
        if name == "pooled":
            out.append("")
            out.append("By speed (pooled):")
            out.append("")
            out.append("| speed | n | found rate | mean p(best) | AUC |")
            out.append("|---|---|---|---|---|")
            for sp in ("bullet", "blitz", "rapid"):
                ss = [r for r in sub if r["speed"] == sp]
                if len(ss) < 50:
                    continue
                pp = np.array([r["p_best"] for r in ss])
                yy = np.array([1 if r["played"] == r["best"] else 0 for r in ss])
                out.append(f"| {sp} | {len(ss):,} | {yy.mean():.3f} | {pp.mean():.3f} | {S.auc_w(pp, yy):.3f} |")
    # the card's population: his moves labelled inaccuracy or worse
    M = [r for r in rows if r["cls"] in MISSES and r["best"] and r["p_best"] is not None]
    out.append("")
    out.append(f"### The card's population: his moves labelled {', '.join(MISSES)}: {len(M):,}")
    out.append("")
    out.append("| label | n | p(best) < 15 % | 15 % to 50 % | 50 % or more | median p(best) |")
    out.append("|---|---|---|---|---|---|")
    for lab in MISSES + ("all",):
        ss = [r["p_best"] for r in M if lab == "all" or r["cls"] == lab]
        if not ss:
            continue
        a = np.array(ss)
        out.append(f"| {lab} | {len(a):,} | {(a < 0.15).mean():.3f} | {((a >= 0.15) & (a < 0.5)).mean():.3f} | "
                   f"{(a >= 0.5).mean():.3f} | {np.median(a):.3f} |")
    shownc = Counter(shown(r["p_best"]) for r in M)
    out.append("")
    out.append("As the card would say it (P4's rounding): " + ", ".join(
        f"{k} {v:,}" for k, v in sorted(shownc.items(), key=lambda kv: (kv[0][0].isdigit(), int(kv[0].split()[0]) if kv[0][0].isdigit() else 0))))


def clocked(r: dict) -> bool:
    return r["tc"] is not None and r["spent"] is not None and r["clock_before"] is not None


def time_ok(r: dict, L: float) -> bool:
    return r["clock_before"] >= max(30.0, L * r["tc"][0])


def b2(rows: list[dict], out: list[str]) -> dict:
    D = [r for r in rows if in_d(r)]
    games_clocked = defaultdict(set)
    for r in rows:
        if r["tc"] is not None and r["clock_after"] is not None:
            games_clocked[r["half"]].add(r["key"])
    # a game counts as clocked when every move of his has a time spent
    full = defaultdict(lambda: True)
    for r in rows:
        if not clocked(r):
            full[r["key"]] = False
    clocked_games = {h: {k for k in games_clocked[h] if full[k]} for h in (0, 1)}
    out.append(f"Clocked games (every move of his with a time spent): half A {len(clocked_games[0]):,}, "
               f"half B {len(clocked_games[1]):,}")

    def evaluate(sub, H, Sx, F, L, n_games, with_boot=True):
        cand = [r for r in sub if r["key"] in clocked_games[r["half"]] and r["p_best"] <= H and gap(r) >= Sx
                and time_ok(r, L)]
        fast = [r for r in cand if r["spent"] <= F]
        slow = [r for r in cand if r["spent"] > F]
        miss = lambda rs: sum(1 for r in rs if r["played"] != r["best"])
        mf, ms = miss(fast), miss(slow)
        moments = mf
        res = {"H": H, "S": Sx, "F": F, "L": L, "nf": len(fast), "ns": len(slow), "mf": mf, "ms": ms,
               "rf": mf / len(fast) if fast else float("nan"), "rs": ms / len(slow) if slow else float("nan"),
               "per_game": moments / n_games if n_games else float("nan")}
        res["diff"] = res["rf"] - res["rs"]
        if with_boot and fast and slow:
            g = np.array([r["key"] for r in cand])
            isf = np.array([r["spent"] <= F for r in cand])
            ism = np.array([r["played"] != r["best"] for r in cand])
            W = S.boot_weights(g, n_boot=400 if with_boot == "quick" else S.N_BOOT)
            with np.errstate(invalid="ignore", divide="ignore"):
                rf = (W * (isf & ism)).sum(1) / (W * isf).sum(1)
                rs = (W * (~isf & ism)).sum(1) / (W * ~isf).sum(1)
            res["ci"] = S.ci(rf - rs)
        return res

    A = [r for r in D if r["half"] == 0]
    B = [r for r in D if r["half"] == 1]
    table = []
    for H, Sx, F, L in itertools.product(GRID_H, GRID_S, GRID_F, GRID_L):
        res = evaluate(A, H, Sx, F, L, len(clocked_games[0]), with_boot="quick")
        table.append(res)
    ok = [t for t in table if t["nf"] >= 50 and 0.1 <= t["per_game"] <= 1.0 and "ci" in t]
    out.append("")
    out.append(f"### B2, half A: the grid ({len(table)} points; {len(ok)} meet the constraints: at least 50 fast positions, "
               f"0.1 to 1.0 moments per clocked game)")
    out.append("")
    out.append("| H | S | F | L | fast n | fast missed | slow n | slow missed | fast − slow | 95% (400 resamples) | moments per game |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for t in sorted(table, key=lambda t: (t["H"], t["S"], t["F"], t["L"])):
        c = t.get("ci", (float("nan"), float("nan")))
        mark = " *" if t in ok else ""
        out.append(f"| {t['H']} | {t['S']} | {t['F']} | {t['L']} | {t['nf']} | {t['mf']} | {t['ns']} | {t['ms']} | "
                   f"{t['diff']:+.3f} | {c[0]:+.3f} to {c[1]:+.3f} | {t['per_game']:.3f}{mark} |")
    if not ok:
        out.append("No grid point meets the constraints: nothing chosen.")
        return {}
    best = max(ok, key=lambda t: (t["ci"][0], t["H"], t["S"]))
    # P5: the chosen point's interval at the full 1,000 resamples on half A, for the record
    best_full = evaluate(A, best["H"], best["S"], best["F"], best["L"], len(clocked_games[0]))
    out.append("")
    out.append(f"**Chosen on half A:** H {best['H']}, S {best['S']}, F {best['F']} s, L {best['L']} "
               f"(fast − slow {best_full['diff']:+.3f}, 95% {best_full['ci'][0]:+.3f} to {best_full['ci'][1]:+.3f} at 1,000 "
               f"resamples; {best_full['per_game']:.3f} moments per clocked game)")
    chk = evaluate(B, best["H"], best["S"], best["F"], best["L"], len(clocked_games[1]))
    fl, fh = S.wilson(chk["mf"], chk["nf"])
    sl, sh = S.wilson(chk["ms"], chk["ns"])
    out.append("")
    out.append("### B2, half B (fixed thresholds)")
    out.append(f"- Fast hard high-stakes positions with time to look: {chk['nf']:,}, missed {chk['mf']:,} = {chk['rf']:.3f} "
               f"(Wilson {fl:.3f} to {fh:.3f})")
    out.append(f"- The same played slowly: {chk['ns']:,}, missed {chk['ms']:,} = {chk['rs']:.3f} (Wilson {sl:.3f} to {sh:.3f})")
    out.append(f"- Difference {chk['diff']:+.3f}, game-clustered 95% {chk['ci'][0]:+.3f} to {chk['ci'][1]:+.3f}: "
               f"**{'above zero: the label ships' if chk['ci'][0] > 0 else 'not above zero: the label does not ship'}**")
    per = Counter()
    for r in B:
        if (r["key"] in clocked_games[1] and r["p_best"] <= best["H"] and gap(r) >= best["S"] and time_ok(r, best["L"])
                and r["spent"] <= best["F"] and r["played"] != best and r["played"] != r["best"]):
            per[r["key"]] += 1
    dist = Counter(per.get(k, 0) for k in clocked_games[1])
    out.append(f"- Moments per clocked game: mean {chk['per_game']:.3f}; games with 0, 1, 2, 3+: "
               + ", ".join(f"{dist.get(i, 0):,}" for i in (0, 1, 2)) + f", {sum(v for k, v in dist.items() if k >= 3):,}")
    return {"best": best, "check": chk, "clocked": clocked_games}


def loss(r: dict) -> float:
    """P5′: the best line's win probability minus the position's after his move, his view (both stored from the mover's)."""
    return win_prob(*r["sb"]) - win_prob(*r["sa"])


def reason(r: dict) -> str:
    w = win_prob(*r["sb"])
    lead = "a winning position" if w >= 0.70 else "a better position" if w >= 0.55 else "a game still in the balance"
    return lead + ", a hard move, and time to look"


def b2_prime(rows: list[dict], out: list[str]) -> dict:
    full = defaultdict(lambda: True)
    for r in rows:
        if not clocked(r):
            full[r["key"]] = False
    clocked_games = {h: {r["key"] for r in rows if r["half"] == h and full[r["key"]] and r["tc"] is not None} for h in (0, 1)}
    base = [r for r in rows if not r["book"] and r["best"] and r["p_best"] is not None
            and r["key"] in clocked_games[r["half"]] and (r["sa"][0] is not None or r["sa"][1] is not None)]
    out.append(f"Clocked games: half A {len(clocked_games[0]):,}, half B {len(clocked_games[1]):,}; his scored non-book moves in them: "
               f"{len(base):,}")

    def evaluate(sub, H, Wv, Sx, F, L, n_games, n_boot=S.N_BOOT):
        cand = [r for r in sub if r["p_best"] <= H and win_prob(*r["sb"]) >= Wv and time_ok(r, L)]
        isf = np.array([r["spent"] <= F for r in cand], dtype=bool)
        ism = np.array([loss(r) >= Sx for r in cand], dtype=bool)
        nf, ns = int(isf.sum()), int((~isf).sum())
        mf, mss = int((isf & ism).sum()), int((~isf & ism).sum())
        res = {"H": H, "W": Wv, "S": Sx, "F": F, "L": L, "nf": nf, "ns": ns, "mf": mf, "ms": mss,
               "rf": mf / nf if nf else float("nan"), "rs": mss / ns if ns else float("nan"),
               "per_game": mf / n_games if n_games else float("nan")}
        res["diff"] = res["rf"] - res["rs"]
        if nf and ns:
            g = np.array([r["key"] for r in cand])
            Wt = S.boot_weights(g, n_boot=n_boot)
            with np.errstate(invalid="ignore", divide="ignore"):
                rf = (Wt * (isf & ism)).sum(1) / (Wt * isf).sum(1)
                rs = (Wt * (~isf & ism)).sum(1) / (Wt * ~isf).sum(1)
            res["ci"] = S.ci(rf - rs)
        return res

    A = [r for r in base if r["half"] == 0]
    B = [r for r in base if r["half"] == 1]
    table = [evaluate(A, H, Wv, Sx, F, L, len(clocked_games[0]), n_boot=400)
             for H, Wv, Sx, F, L in itertools.product(GRID_H, GRID_W, GRID_S2, GRID_F, GRID_L)]
    ok = [t for t in table if t["nf"] >= 50 and 0.1 <= t["per_game"] <= 1.0 and "ci" in t]
    out.append("")
    out.append(f"### B2 under P5′, half A: the grid ({len(table)} points; {len(ok)} meet the constraints, marked *)")
    out.append("")
    out.append("| H | W | S | F | L | fast n | fast missed | slow n | slow missed | fast − slow | 95% (400 resamples) | moments per game |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for t in table:
        c = t.get("ci", (float("nan"), float("nan")))
        out.append(f"| {t['H']} | {t['W']} | {t['S']} | {t['F']} | {t['L']} | {t['nf']} | {t['mf']} | {t['ns']} | {t['ms']} | "
                   f"{t['diff']:+.3f} | {c[0]:+.3f} to {c[1]:+.3f} | {t['per_game']:.3f}{' *' if t in ok else ''} |")
    if not ok:
        out.append("No grid point meets the constraints: nothing chosen; the label does not ship.")
        return {}
    best = max(ok, key=lambda t: (t["ci"][0], t["H"], t["S"]))
    bf = evaluate(A, best["H"], best["W"], best["S"], best["F"], best["L"], len(clocked_games[0]))
    out.append("")
    out.append(f"**Chosen on half A (P5′):** H {best['H']}, W {best['W']}, S {best['S']}, F {best['F']} s, L {best['L']} "
               f"(fast − slow {bf['diff']:+.3f}, 95% {bf['ci'][0]:+.3f} to {bf['ci'][1]:+.3f} at 1,000 resamples; "
               f"{bf['per_game']:.3f} moments per clocked game)")
    chk = evaluate(B, best["H"], best["W"], best["S"], best["F"], best["L"], len(clocked_games[1]))
    fl, fh = S.wilson(chk["mf"], chk["nf"])
    sl, sh = S.wilson(chk["ms"], chk["ns"])
    out.append("")
    out.append("### B2 under P5′, half B (fixed thresholds)")
    out.append(f"- Hard positions with a winning chance at stake and time to look, played fast: {chk['nf']:,}, missed "
               f"{chk['mf']:,} = {chk['rf']:.3f} (Wilson {fl:.3f} to {fh:.3f})")
    out.append(f"- The same played slowly: {chk['ns']:,}, missed {chk['ms']:,} = {chk['rs']:.3f} (Wilson {sl:.3f} to {sh:.3f})")
    out.append(f"- Difference {chk['diff']:+.3f}, game-clustered 95% {chk['ci'][0]:+.3f} to {chk['ci'][1]:+.3f}: "
               f"**{'above zero: the label ships' if chk['ci'][0] > 0 else 'not above zero: the label does not ship'}**")
    per = Counter()
    for r in B:
        if (r["p_best"] <= best["H"] and win_prob(*r["sb"]) >= best["W"] and time_ok(r, best["L"]) and r["spent"] <= best["F"]
                and loss(r) >= best["S"]):
            per[r["key"]] += 1
    dist = Counter(per.get(k, 0) for k in clocked_games[1])
    out.append(f"- Moments per clocked game: mean {chk['per_game']:.3f}; games with 0, 1, 2, 3+ moments: "
               + ", ".join(f"{dist.get(i, 0):,}" for i in (0, 1, 2)) + f", {sum(v for k, v in dist.items() if k >= 3):,}")
    rs = Counter(reason(r).split(",")[0] for r in B if r["key"] in per and r["p_best"] <= best["H"]
                 and win_prob(*r["sb"]) >= best["W"] and time_ok(r, best["L"]) and r["spent"] <= best["F"] and loss(r) >= best["S"])
    out.append("- Their reason line: " + ", ".join(f"{k} {v:,}" for k, v in rs.most_common()))
    return {"best": best, "check": chk, "clocked": clocked_games, "base": base}


def b4(rows: list[dict], ph: dict, out: list[str]) -> None:
    D = [r for r in rows if in_d(r)]
    n_games = len({r["key"] for r in rows})
    out.append(f"Games: {n_games:,}; his moves in D: {len(D):,}; found in D: {sum(r['played'] == r['best'] for r in D):,}")
    out.append("")
    out.append("| H′ (p(best) ≤) | S′ (gap ≥) | critical moves | per game | opening | middlegame | endgame |")
    out.append("|---|---|---|---|---|---|---|")
    from zugzwang.core.divider import phase_at
    for H, Sx in itertools.product(CRIT_H, CRIT_S):
        c = Counter()
        for r in D:
            if r["played"] == r["best"] and r["p_best"] <= H and gap(r) >= Sx:
                mid, end = ph.get(r["key"], (None, None))
                c[phase_at(r["ply"], mid, end)] += 1
        tot = sum(c.values())
        out.append(f"| {H} | {Sx} | {tot:,} | {tot / n_games:.3f} | {c['opening']:,} | {c['middlegame']:,} | {c['endgame']:,} |")
    allph = Counter()
    for r in rows:
        mid, end = ph.get(r["key"], (None, None))
        allph[phase_at(r["ply"], mid, end)] += 1
    out.append("")
    out.append("His moves by phase (all): " + ", ".join(f"{k} {v:,}" for k, v in sorted(allph.items())))


def main() -> int:
    rows_path, db, out_dir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = load(rows_path)
    o1: list[str] = ["# LEVEL-1 B1: found at your level (COACH.md \"LEVEL-1\" P3, P4)", ""]
    b1(rows, o1)
    (out_dir / "b1_found.out").write_text("\n".join(o1) + "\n")
    o2: list[str] = ["# LEVEL-1 B2: Slow down here (COACH.md \"LEVEL-1\" P5)", ""]
    res = b2(rows, o2)
    (out_dir / "b2_slow.out").write_text("\n".join(o2) + "\n")
    if res:
        (out_dir / "b2_chosen.json").write_text(json.dumps({k: res["best"][k] for k in ("H", "S", "F", "L")}) + "\n")
    o2p: list[str] = ["# LEVEL-1 B2 under P5′ (COACH.md \"LEVEL-1\" P5′, amended before any half-B figure of B2)", ""]
    res2 = b2_prime(rows, o2p)
    (out_dir / "b2_slow_p5prime.out").write_text("\n".join(o2p) + "\n")
    if res2:
        b = res2["best"]
        (out_dir / "b2_chosen.json").write_text(json.dumps({k: b[k] for k in ("H", "W", "S", "F", "L")}) + "\n")
        with gzip.open(out_dir / "slow_b.set.txt.gz", "wt") as f:
            f.write("# platform game id, ply, p_best, win prob at stake, loss, spent, clock_before (half B's moments, P5′)\n")
            for r in res2["base"]:
                if (r["half"] == 1 and r["p_best"] <= b["H"] and win_prob(*r["sb"]) >= b["W"] and time_ok(r, b["L"])
                        and r["spent"] <= b["F"] and loss(r) >= b["S"]):
                    f.write(f"{r['key']}\t{r['ply']}\t{r['p_best']:.5f}\t{win_prob(*r['sb']):.3f}\t{loss(r):.3f}\t"
                            f"{r['spent']}\t{r['clock_before']}\n")
    o4: list[str] = ["# LEVEL-1 B4: the critical-move label, measured only (COACH.md \"LEVEL-1\" P7; CLS-V3-T9)", ""]
    b4(rows, phases(db), o4)
    (out_dir / "b4_critical.out").write_text("\n".join(o4) + "\n")
    with gzip.open(out_dir / "d_set.set.txt.gz", "wt") as f:
        f.write("# platform game id, ply, half, found, p_best (the decision set D, P3)\n")
        for r in rows:
            if in_d(r):
                f.write(f"{r['key']}\t{r['ply']}\t{r['half']}\t{int(r['played'] == r['best'])}\t{r['p_best']:.5f}\n")
    if res:
        b = res["best"]
        with gzip.open(out_dir / "slow_b.set.txt.gz", "wt") as f:
            f.write("# platform game id, ply, p_best, gap, spent, clock_before (half B's Slow down here moments)\n")
            for r in rows:
                if (r["half"] == 1 and in_d(r) and r["key"] in res["clocked"][1] and r["p_best"] <= b["H"]
                        and gap(r) >= b["S"] and time_ok(r, b["L"]) and r["spent"] <= b["F"] and r["played"] != r["best"]):
                    f.write(f"{r['key']}\t{r['ply']}\t{r['p_best']:.5f}\t{gap(r):.3f}\t{r['spent']}\t{r['clock_before']}\n")
    print("\n".join(o2p[-12:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

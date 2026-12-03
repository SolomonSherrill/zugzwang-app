"""WHY-0 B: the thresholds chosen on half A, the figures judged on half B (WHY.md "Thresholds", "What is measured"). No engine.

    python tools/why0/judge.py [--delta D --theta T]
    python tools/why0/judge.py --extension      # C's draw: raw_ext.jsonl judged at half A's thresholds -> points_Bext.jsonl

Reads .work/why0/raw.jsonl (tools/why0/reasons.py on the sample) and the noise run's two files (noise_14.jsonl, noise_18.jsonl).
Prints: the noise figures and the chosen delta and theta (half A); half A's figures (what the choice saw); half B's figures per kind
(rate, main point, cost, disagreement with the stored line, no claim) by source, form, label, phase and WP band; the main point and
the pairwise check; the unnamed bucket and POS-3's coverage; the grid neighbours (sensitivity only). Writes
.work/why0/points_<half>.jsonl (every item's reasons, weights and main point with its sentence) for C and D.
"""
from __future__ import annotations

import json
import random

import chess
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.why0 import common as CM  # noqa: E402
from tools.why0 import decide as D  # noqa: E402

GRID = (0.03, 0.05, 0.08, 0.10, 0.15, 0.20)
BANDS = ((0, 0.1), (0.1, 0.3), (0.3, 0.7), (0.7, 0.9), (0.9, 1.01))
POS3_KEYS = None


def q(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * f))] if xs else None


def load(p: Path) -> list[dict]:
    return [json.loads(line) for line in open(p)] if p.exists() else []


def attach(raw: list[dict]) -> dict:
    """Board facts the raw records lack, from the sample and population files (no engine): each item's whole stored line after
    the move (frees' disagreement: "does not hold s_j") and its move type with the recapture decided on the previous position
    (a capture onto the square where the previous move captured; reasons.py's own split was wrong, FIX in check-B round 1).
    The previous position is the population's item at ply - 1; when it is not there (a book ply, or a ply with no population
    item, such as a move labelled brilliant), the capture stays "capture" and is counted. Returns the counts."""
    want = {(r["key"], r["ply"]) for r in raw}
    stored, prev_fen = {}, {}
    for name in ("sample.jsonl", "sample_ext.jsonl"):
        for it in load(CM.WORK / name):
            stored[(it["key"], it["ply"], it["form"])] = it.get("stored_after") or []
    for src in ("owner", "lichess"):
        with open(CM.WORK / f"population_{src}.jsonl") as f:
            for line in f:
                it = json.loads(line)
                if (it["key"], it["ply"] + 1) in want:
                    prev_fen[(it["key"], it["ply"] + 1)] = it["fen"]
    n = Counter()
    pop = {}
    for name in ("sample.jsonl", "sample_ext.jsonl"):
        for it in load(CM.WORK / name):
            pop[(it["key"], it["ply"], it["form"])] = it.get("prev_uci")
    for r in raw:
        k3 = (r["key"], r["ply"], r["form"])
        r["stored_full"] = stored.get(k3)
        mt = r.get("move_type")
        if mt in ("capture", "recapture"):
            mt = "capture"
            pu, pf = pop.get(k3), prev_fen.get((r["key"], r["ply"]))
            if pu and pf:
                pb, pm, x = chess.Board(pf), chess.Move.from_uci(pu), chess.Move.from_uci(r["uci"])
                if pb.is_capture(pm) and x.to_square == pm.to_square:
                    mt = "recapture"
            else:
                n["capture, previous position unknown"] += 1
            r["move_type"] = mt
    return dict(n)


def choose(n14: list[dict], n18: list[dict]) -> tuple[float, float, dict]:
    by = {(r["key"], r["ply"], r["form"]): r for r in n18 if "V" in r}
    dv, dg = [], []
    for r in n14:
        s = by.get((r["key"], r["ply"], r["form"]))
        if s is None or "V" not in r:
            continue
        for u, v in r["V"].items():
            if u in s["V"]:
                dv.append(abs(v - s["V"][u]))
        if r.get("pass") and s.get("pass"):
            dv.append(abs(r["pass"]["V"] - s["pass"]["V"]))
        t14 = sorted(r["V"].values(), reverse=True)
        t18 = sorted(s["V"].values(), reverse=True)
        if len(t14) >= 2 and len(t18) >= 2:
            dg.append(abs((t14[0] - t14[1]) - (t18[0] - t18[1])))
    p90v, p90g = q(dv, 0.9), q(dg, 0.9)
    if p90v > GRID[-1] or p90g > GRID[-1]:
        raise SystemExit(f"the noise is above the whole grid (p90 value {p90v}, gap {p90g}): WHY.md gives no rule for this")
    delta = next(g for g in GRID if g >= p90v)
    theta = next(g for g in GRID if g >= p90g)
    return delta, theta, {"items": len(n14), "values": len(dv), "gaps": len(dg), "p90_value": p90v, "p90_gap": p90g,
                          "median_value": q(dv, 0.5), "median_gap": q(dg, 0.5)}


def boot(per_game: dict, seed: int = CM.SEED, n: int = 2000) -> tuple[float, float]:
    """Game-clustered bootstrap 95 % interval of sum(num)/sum(den) over games."""
    games = list(per_game.values())
    if not games:
        return (0.0, 0.0)
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        num = den = 0
        for _ in range(len(games)):
            a, b = games[rng.randrange(len(games))]
            num += a
            den += b
        vals.append(num / den if den else 0.0)
    vals.sort()
    return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def share(rows: list[dict], pred, keyf=lambda r: r["key"]) -> str:
    per = defaultdict(lambda: [0, 0])
    for r in rows:
        per[keyf(r)][1] += 1
        if pred(r):
            per[keyf(r)][0] += 1
    num = sum(a for a, _ in per.values())
    den = sum(b for _, b in per.values())
    if not den:
        return "0/0"
    lo, hi = boot({k: tuple(v) for k, v in per.items()})
    return f"{num}/{den} = {num / den:.3f} [{lo:.3f}, {hi:.3f}]"


def evaluate(raw: list[dict], delta: float, theta: float) -> list[dict]:
    out = []
    for r in raw:
        e = {k: r.get(k) for k in ("key", "source", "half", "ply", "form", "uci", "label", "played_label", "phase",
                                   "colour", "order", "fen", "in_check", "error", "vbest", "x_rank", "move_type")}
        if r.get("in_check") or r.get("error") or "V" not in r:
            out.append(e)
            continue
        e["zugzwang"] = D.zugzwang(r)
        e["pass_improves"] = bool(r.get("pass")) and r["pass"]["V"] > r["vbest"]
        mp = D.main_point(r, delta, theta)
        R, W = mp["R"], mp["W"]
        e["kinds"] = sorted({rid[0] for rid in R})
        e["reasons"] = [list(rid) for rid in R]
        e["weights"] = {f"{rid[0]}:{rid[1]}": (None if w is None else round(w["w"], 4)) for rid, w in W.items()}
        e["no_claim"] = sorted({rid[0] for rid, w in W.items() if w is None})
        e["main"] = list(mp["main"]) if mp["main"] else None
        e["disagree"] = {f"{rid[0]}:{rid[1]}": D.disagrees(r, rid) for rid in R}
        if mp["main"]:
            rid = mp["main"]
            e["sentence"] = D.sentence(r, rid, R[rid])
            e["evidence"] = D.evidence(r, W[rid])
            e["main_alt"] = W[rid]["alt"]
            e["main_w"] = round(W[rid]["w"], 4)
        pp, pw = D.pairwise_point(r, R, W, delta, theta)
        e["pairwise_main"] = list(pp) if pp else None
        e["n_reasons"] = len(R)
        e["routes"] = sum(1 for p in r.get("prepares") or [] if p.get("route"))
        e["line"] = r["pv"][r["uci"]]
        e["cost"] = r.get("cost", {})
        e["seconds"] = r.get("seconds")
        # POS-3 coverage (unnamed items only)
        if not mp["main"]:
            cov = []
            for ft in r["pos3"][r["uci"]]:
                for side in (0, 1):
                    if r["pos3"][r["uci"]][ft][side] <= 0:
                        continue
                    best = None
                    for a in r["moves"][1:]:
                        if a not in r["V"] or r["pos3"][a][ft][side] > 0:
                            continue
                        lost = sum(1 for qd in R if not D.has(r, a, qd, delta))
                        key = (lost, -r["V"][a])
                        if best is None or key < best[0]:
                            best = (key, a, lost)
                    if best is not None and best[2] <= 1 and r["V"][r["uci"]] - r["V"][best[1]] >= theta:
                        cov.append(f"{ft}:{'own' if side == 0 else 'theirs'}")
            e["pos3_covered"] = cov
            e["pos3_changed"] = [f"{ft}:{'own' if s == 0 else 'theirs'}" for ft, v in r["pos3"][r["uci"]].items()
                                 for s in (0, 1) if v[s] > 0]
        out.append(e)
    return out


def band(v):
    for lo, hi in BANDS:
        if lo <= v < hi:
            return f"{lo}-{min(hi, 1)}"
    return "?"


def report(ev: list[dict], title: str, full: bool = True) -> None:
    ok = [e for e in ev if "kinds" in e]
    print(f"\n==== {title}: {len(ev)} items ({len({e['key'] for e in ev})} games); in check {sum(bool(e.get('in_check')) for e in ev)}; "
          f"errors {sum(bool(e.get('error')) for e in ev)}; measured {len(ok)}")
    if not ok:
        return
    print(f"  zugzwang (pass >= best + {D.ZUGZWANG}): {share(ok, lambda e: e['zugzwang'])}; pass > best: "
          f"{share(ok, lambda e: e['pass_improves'])}")
    print(f"  named (a main point): {share(ok, lambda e: e['main'] is not None)}")
    print("  per kind: fires | is the main point | disagrees with the stored line (of fired, x's instance) | no near-minimal "
          "alternative (of fired)")
    for k in D.KINDS:
        fired = [e for e in ok if k in e["kinds"]]
        dis = [v for e in fired for rid, v in e["disagree"].items() if rid.startswith(k + ":") and v is not None]
        print(f"    {k:9s} {share(ok, lambda e: k in e['kinds']):38s} main {share(ok, lambda e: bool(e['main']) and e['main'][0] == k):38s}"
              f" disagrees {sum(dis)}/{len(dis)}  no claim {sum(1 for e in fired if k in e['no_claim'])}/{len(fired)}")
    print("  improves by feature: fires / main")
    for ft in D.FEATURES:
        print(f"    {ft:15s} {sum(1 for e in ok if ['improves', ft] in e['reasons']):5d} / "
              f"{sum(1 for e in ok if e['main'] == ['improves', ft]):4d}")
    if not full:
        return
    for name, f in (("form", lambda e: e["form"]), ("label", lambda e: e["label"]), ("phase", lambda e: e["phase"]),
                    ("WP band (best)", lambda e: band(e["vbest"]))):
        print(f"  by {name}: n | named | per kind: fires (share, game-clustered 95 %) and main point (count)")
        for g in sorted({f(e) for e in ok}):
            sub = [e for e in ok if f(e) == g]
            print(f"    {str(g):12s} n {len(sub)} | named {share(sub, lambda e: bool(e['main']))}")
            for k in D.KINDS:
                print(f"      {k:9s} fires {share(sub, lambda e: k in e['kinds']):34s} main "
                      f"{sum(1 for e in sub if e['main'] and e['main'][0] == k)}")
    print(f"  prepares' routes (a later move of the piece x moved, WHY.md: counted apart, not tested): items with one "
          f"{share(ok, lambda e: e.get('routes', 0) > 0)}; routes {sum(e.get('routes', 0) for e in ok)}")
    multi = [e for e in ok if e["n_reasons"] >= 2]
    both = [e for e in multi if e["main"] or e["pairwise_main"]]
    print(f"  interactions: items with 2+ reasons {len(multi)}; with a single or pairwise main point {len(both)}; the two differ "
          f"{share(both, lambda e: e['main'] != e['pairwise_main'])}")
    bn = [e for e in both if e["main"] and e["pairwise_main"]]
    print(f"    of those: both name a point {len(bn)}, and differ {share(bn, lambda e: e['main'] != e['pairwise_main'])}; "
          f"the single only {sum(1 for e in both if e['main'] and not e['pairwise_main'])}; "
          f"the pairwise only {sum(1 for e in both if e['pairwise_main'] and not e['main'])}")
    ties = sum(1 for e in ok if e["main"] and any(
        rid.startswith(e["main"][0] + ":") and rid != f"{e['main'][0]}:{e['main'][1]}" and w is not None
        and w == e["weights"][f"{e['main'][0]}:{e['main'][1]}"] for rid, w in e["weights"].items()))
    print(f"  main points with an exactly tied reason of the same kind (decided by decide.FEATURES' order): {ties}")
    print("  cost per item, seconds (median, p95): all searches " + f"{q([e['seconds'] for e in ok], 0.5)}, {q([e['seconds'] for e in ok], 0.95)}")
    tags = sorted({t for e in ok for t in e["cost"]})
    for t in tags:
        xs = [e["cost"].get(t, 0.0) for e in ok]
        print(f"    {t:14s} median {q(xs, 0.5):.3f}  p95 {q(xs, 0.95):.3f}  mean {statistics.mean(xs):.3f}")
    for k in ("prevents", "prepares", "saves", "frees"):
        xs = [e["cost"].get(k, 0.0) + e["cost"].get("alt_" + k, 0.0) for e in ok]
        print(f"    {k:9s} with the alternatives: median {q(xs, 0.5):.3f}  p95 {q(xs, 0.95):.3f}")
    un = [e for e in ok if not e["main"]]
    print(f"  unnamed: {len(un)} ({len(un) / len(ok):.3f}); by move type {dict(Counter(e['move_type'] for e in un).most_common())}")
    print(f"    with no reason at all {sum(1 for e in un if not e['reasons'])}; with reasons all below theta or without an alternative "
          f"{sum(1 for e in un if e['reasons'])}")
    cov = Counter(c for e in un for c in e.get("pos3_covered", []))
    chg = Counter(c for e in un for c in e.get("pos3_changed", []))
    print("    POS-3 candidates: unnamed items it would name (covered) / where it changes in the mover's favour")
    for c, n in cov.most_common():
        print(f"      {c:28s} {n:5d} / {chg[c]:5d}")
    for c, n in chg.most_common():
        if c not in cov:
            print(f"      {c:28s} {0:5d} / {n:5d}")
    print(f"    unnamed items no candidate covers: {sum(1 for e in un if not e.get('pos3_covered'))}")


def extension() -> int:
    """C's draw only (WHY.md "C"): the half-B extension (raw_ext.jsonl) judged at half A's thresholds, written to
    points_Bext.jsonl. Its figures are not the study's; it prints only the main points by kind, what C may draw."""
    n14, n18 = load(CM.WORK / "noise_14.jsonl"), load(CM.WORK / "noise_18.jsonl")
    delta, theta, _ = choose(n14, n18)
    raw = load(CM.WORK / "raw_ext.jsonl")
    attach(raw)
    ev = evaluate(raw, delta, theta)
    with open(CM.WORK / "points_Bext.jsonl", "w") as f:
        for e in ev:
            f.write(json.dumps(e, separators=(",", ":")) + "\n")
    m = [e for e in ev if "kinds" in e]
    mains = Counter(e["main"][0] for e in m if e["main"])
    print(f"half-B extension at delta {delta}, theta {theta}: {len(raw)} items, {len(m)} measured, "
          f"{len({e['key'] for e in raw})} games; main points by kind {dict(mains)} (for C's draw only)")
    return 0


def main() -> int:
    if "--extension" in sys.argv:
        return extension()
    raw = load(CM.WORK / "raw.jsonl")
    for hv in (0, 1):
        print(f"move types, half {'AB'[hv]}: recaptures decided on the previous position; "
              f"{attach([r for r in raw if r.get('half') == hv]) or 'every previous position found'}")
    n14, n18 = load(CM.WORK / "noise_14.jsonl"), load(CM.WORK / "noise_18.jsonl")
    if "--delta" in sys.argv:
        delta = float(sys.argv[sys.argv.index("--delta") + 1])
        theta = float(sys.argv[sys.argv.index("--theta") + 1])
        print(f"delta {delta}, theta {theta} given on the command line (not the half-A choice)")
    else:
        delta, theta, info = choose(n14, n18)
        print(f"half A noise (depth 14 vs 18): {info}")
        print(f"chosen on half A: delta {delta}, theta {theta} (grid {GRID})")
    for hv in (0, 1):
        sub = [r for r in raw if r.get("half") == hv]
        ev = evaluate(sub, delta, theta)
        with open(CM.WORK / f"points_{'AB'[hv]}.jsonl", "w") as f:
            for e in ev:
                f.write(json.dumps(e, separators=(",", ":")) + "\n")
        if hv == 0:
            report(ev, "half A (where the thresholds were chosen), both sources", full=False)
            continue
        report(ev, "HALF B, both sources")
        for src in ("owner", "lichess"):
            report([e for e in ev if e["source"] == src], f"half B, {'his games' if src == 'owner' else 'Lichess'}")
        print("\n==== sensitivity on half B (the grid's neighbours; nothing re-chosen)")
        i, j = GRID.index(delta), GRID.index(theta)
        for dd in sorted({GRID[max(0, i - 1)], delta, GRID[min(len(GRID) - 1, i + 1)]}):
            for tt in sorted({GRID[max(0, j - 1)], theta, GRID[min(len(GRID) - 1, j + 1)]}):
                e2 = [e for e in evaluate(sub, dd, tt) if "kinds" in e]
                mains = Counter(e["main"][0] for e in e2 if e["main"])
                print(f"  delta {dd} theta {tt}: named {sum(1 for e in e2 if e['main'])}/{len(e2)}; main by kind {dict(mains)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

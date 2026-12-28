"""CAUSE-0 U3, U8, U9: the distributions, the grid, stop rule 1. No engine.

    python tools/cause0/judge.py        # review/scratch/cause0/judge.out, judge.items.tsv
"""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import common as C  # noqa: E402

GRID = [(c, d) for c in (0.4, 0.5, 0.6) for d in (0.15, 0.25, 0.35)]
CONTROL_MOST, SHARE_LEAST, CONTROL_STOP, NEAR = 0.20, 0.15, 1 / 3, 0.10


def close(r: dict, v: float | None, g: float) -> float | None:
    return None if v is None else (v - r["f"]["bp"]) / g


def placebos(r: dict, cls: str) -> list[float]:
    """The placebo values of a class; class B's where the class has none (as built: A often has no edit that undoes nothing)."""
    f = r["f"]
    if cls == "T" and f.get("tempo_controls"):
        return f["tempo_controls"]
    vs = [e["v"] for e in f["placebo"].get(cls, []) if e["v"] is not None]
    return vs or [e["v"] for e in f["placebo"].get("B", []) if e["v"] is not None]


def scored(r: dict, g: float) -> list[dict]:
    """Every change tried, with its closure (the lower of its edits') and its margin over the highest placebo."""
    out = []
    for i, t in enumerate(r["f"].get("atoms", [])):
        es = [e for e in t["edits"] if e.get("v") is not None]
        if not es:
            continue
        cl = [close(r, e["v"], g) for e in es]
        mg = [a - max(close(r, p, g) for p in ps) if (ps := placebos(r, e["cls"])) else None for a, e in zip(cl, es)]
        out.append({"i": i, "t": t, "close": min(cl), "margin": None if None in mg else min(mg), "cls": es[0]["cls"]})
    return out


def passing(r: dict, g: float | None, c: float, d: float) -> list[dict]:
    if g is None or r["f"].get("nogap") or "error" in r["f"]:
        return []
    return sorted((s for s in scored(r, g) if s["t"]["used"] is not None and s["close"] >= c and s["margin"] is not None and s["margin"] >= d), key=lambda s: -s["close"])


def gap(r: dict, by_id: dict) -> float | None:
    """The denominator: the item's own gap, or for a control its mistake's; None where there is none."""
    q = by_id[r["donor"]] if r["set"] == "good" else r
    f = q["f"]
    if "error" in f or f.get("over") or f.get("nogap") or f["bb"] - f["bp"] < C.NO_GAP:
        return None
    return f["bb"] - f["bp"]


def placebo_passes(r: dict, g: float | None, c: float, d: float) -> bool | None:
    """U7c: one placebo edit by hash, judged as if it were the cause; None where the item has too few."""
    if g is None or "placebo" not in r["f"]:
        return None
    es = [(k, i, e["v"]) for k, v in r["f"]["placebo"].items() for i, e in enumerate(v) if e["v"] is not None and len(v) >= 2]
    if not es:
        return None
    k, i, v = min(es, key=lambda x: C.sha(f"cause0-placebo:{r['id']}:{x[0]}:{x[1]}"))
    rest = [e["v"] for j, e in enumerate(r["f"]["placebo"][k]) if j != i and e["v"] is not None]
    a = close(r, v, g)
    return bool(rest) and a >= c and a - max(close(r, p, g) for p in rest) >= d


def name(t: dict) -> str:
    s = t.get("s", t.get("z", t.get("p")))
    return f"{t['kind']} {chess.square_name(s)}"


def pick(ps: list[dict]) -> dict | None:
    """U9: the passing change that closes most, unless another about another square is within NEAR."""
    if not ps:
        return None
    a = ps[0]
    key = lambda s: s["t"].get("s", s["t"].get("z", s["t"].get("p")))  # noqa: E731
    return None if any(key(b) != key(a) and a["close"] - b["close"] < NEAR for b in ps[1:]) else a


def quart(v: list[float]) -> str:
    if len(v) < 4:
        return str([round(x, 3) for x in v])
    q = st.quantiles(v, n=20)
    return f"5% {q[0]:+.3f}, 25% {q[4]:+.3f}, median {q[9]:+.3f}, 75% {q[14]:+.3f}, 95% {q[18]:+.3f} (n {len(v)})"


def main() -> int:
    rs = [r for r in C.rows(C.DATA / "facts.jsonl")]
    by = {r["id"]: r for r in rs}
    for r in rs:
        r["g"] = gap(r, by)
    out = [f"CAUSE-0 B, half A: {len(rs)} items; errors {sum('error' in r['f'] for r in rs)}; depth {C.DEPTH}"]
    sets = {"main": [r for r in rs if r["set"] == "main"], "his": [r for r in rs if r["set"] == "main" and r["corpus"] == "his"],
            "lichess": [r for r in rs if r["set"] == "main" and r["corpus"] == "lichess"]}
    for p in ("opening", "middlegame", "endgame"):
        sets[p] = [r for r in sets["main"] if r["phase"] == p]
    sets |= {"inacc": [r for r in rs if r["set"] == "inacc"], "wide": [r for r in rs if r["set"] == "wide"]}
    good = [r for r in rs if r["set"] == "good"]
    out.append("\n1. The reply that punishes (share1: of the gap gone when O's best reply is not allowed; denied: the same reply denied for three moves, both sides playing on)")
    for k, q in sets.items():
        w = [r for r in q if r["g"] is not None and r["f"]["without"] is not None]
        s1 = {r["id"]: min(1, max(0, close(r, r["f"]["without"], r["g"]))) for r in w}
        dn = {r["id"]: (r["f"]["walk_denied"] - r["f"]["walk"]) / r["g"] for r in w if r["f"]["walk"] is not None and r["f"]["walk_denied"] is not None}
        a, b = sum(v >= .5 for v in s1.values()), sum(dn.get(i, 0) >= .5 or s1[i] >= .5 for i in s1)
        out.append(f"  {k:10s} {len(q)} items, {len(q) - len(w)} with no gap of {C.NO_GAP} at depth {C.DEPTH}; share1 at least half: {C.rate(a, len(q))}; or denied at least half: {C.rate(b, len(q))}")
        out.append(f"             share1 {quart(list(s1.values()))}")
        if k == "main":
            out.append(f"             denied {quart(list(dn.values()))}")
            ob = [r for r in w if r["f"]["r1_on_best"] is not None]
            out.append(f"             the same reply after the best move: not legal {len(w) - len(ob)} of {len(w)}; else worse for O than after the mistake by {quart([(r['f']['r1_on_best'] - r['f']['bp']) / r['g'] for r in ob])} of the gap")
            out.append(f"             raw, in win probability: without r1 less with it {quart([r['f']['without'] - r['f']['bp'] for r in w])}")
    out.append(f"  good moves: raw, without r1 less with it {quart([r['f']['without'] - r['f']['bp'] for r in good if r['f'].get('without') is not None])}")
    out.append("\n2. What the moves changed (main: listed, used by one of O's three next moves, with an edit; the closures of the used ones, and their margins over the highest placebo)")
    kinds = defaultdict(list)
    lis = Counter()
    for r in sets["main"]:
        for t in r["f"].get("atoms", []):
            lis[(t["kind"], "listed")] += 1
            lis[(t["kind"], "used")] += t["used"] is not None
            lis[(t["kind"], "edits")] += t["used"] is not None and any(e.get("v") is not None for e in t["edits"])
        if r["g"] is not None:
            for s in scored(r, r["g"]):
                if s["t"]["used"] is not None:
                    kinds[s["t"]["kind"]].append(s)
    for k in sorted({k for k, _ in lis}, key=lambda k: -lis[(k, "used")]):
        v = kinds[k]
        out.append(f"  {k:10s} listed {lis[(k, 'listed')]}, used {lis[(k, 'used')]}, with an edit {lis[(k, 'edits')]}; closes: {quart([s['close'] for s in v])}; margin: {quart([s['margin'] for s in v if s['margin'] is not None])}")
    out.append("   the edits by class (used changes): " + ", ".join(f"{k} {n}" for k, n in Counter(e["cls"] for r in sets["main"] for t in r["f"].get("atoms", []) if t["used"] is not None for e in t["edits"]).most_common()))
    sq = defaultdict(list)
    for r in sets["main"]:
        for t in r["f"].get("atoms", []):
            for e in t["edits"]:
                if t["used"] is not None and e["cls"] in "ABC":
                    sq[t["kind"]].append((e["squares"], e["atoms"]))
    out.append("   what else they touch, median squares whose guards change and mean listed changes undone: " + ", ".join(f"{k} {st.median(a for a, _ in v):.0f}/{st.mean(b for _, b in v):.1f}" for k, v in sorted(sq.items())))
    for cls in "ABCT":
        v = [close(r, x, r["g"]) for r in sets["main"] if r["g"] is not None and "placebo" in r["f"]
             for x in ((r["f"].get("tempo_controls") or []) if cls == "T" else [e["v"] for e in r["f"]["placebo"].get(cls, []) if e["v"] is not None])]
        if v:
            out.append(f"   placebo edits, class {cls}: closes {quart(v)}; at least half: {C.rate(sum(x >= .5 for x in v), len(v))}")

    fold = {k: [r for r in sets["main"] if r["fold"] == k] for k in (0, 1)}

    def table(ms, gs, c, d):
        a = sum(bool(passing(r, r["g"], c, d)) for r in ms)
        b = sum(bool(passing(r, r["g"], c, d)) for r in gs)
        pl = [x for r in ms if (x := placebo_passes(r, r["g"], c, d)) is not None]
        return a, len(ms), b, len(gs), sum(pl), len(pl)

    out.append("\n3. The grid on the choosing half (c: closes at least; d: beats every placebo by at least): items with a passing change / good moves with one / placebos that pass")
    gf = {k: [r for r in good if by[r["donor"]]["fold"] == k] for k in (0, 1)}
    res = {}
    for c, d in GRID:
        a, n, b, m, p, q = res[(c, d)] = table(fold[0], gf[0], c, d)
        out.append(f"  c {c} d {d}: {C.rate(a, n)} / {C.rate(b, m)} / {C.rate(p, q)}")
    ok = [k for k, (a, n, b, m, p, q) in res.items() if b / m <= CONTROL_MOST and p / q <= CONTROL_MOST]
    best = max(ok, key=lambda k: (res[k][0], k)) if ok else min(res, key=lambda k: max(res[k][2] / res[k][3], res[k][4] / res[k][5]))
    out.append(f"  chosen: c {best[0]}, d {best[1]} ({'the most items among the pairs whose controls pass at most ' + str(CONTROL_MOST) if ok else 'no pair holds the controls: the lowest'})")
    a, n, b, m, p, q = table(fold[1], gf[1], *best)
    out.append(f"\n4. STOP RULE 1, read once on the judging half: items with a passing change {C.rate(a, n)}; good moves with one {C.rate(b, m)}; placebos that pass {C.rate(p, q)}")
    stop = a / n < SHARE_LEAST or b / m > CONTROL_STOP or p / q > CONTROL_STOP
    out.append(f"   {'STOP: write the report' if stop else 'go on'} (under {SHARE_LEAST} of the items, or over a third of a control)")
    a, n, b, m, p, q = table(sets["main"], good, *best)
    out.append(f"   the whole 400 beside it: {C.rate(a, n)}; {C.rate(b, m)}; {C.rate(p, q)}")
    for k, v in sets.items():
        if k != "main":
            got = [passing(r, r["g"], *best) for r in v]
            out.append(f"   {k:10s} {C.rate(sum(map(bool, got)), len(v))}; one clear cause (U9) {sum(pick(x) is not None for x in got)}")
    named = Counter(x["t"]["kind"] for x in (pick(passing(r, r["g"], *best)) for r in sets["main"]) if x)
    other = Counter(x[0]["t"]["kind"] for x in (passing(r, r["g"], *best) for r in good) if x)
    out.append("   by kind (main, the change named): " + ", ".join(f"{k} {v}" for k, v in named.most_common()))
    out.append("   by kind (good moves, the first that passes): " + ", ".join(f"{k} {v}" for k, v in other.most_common()))
    text = "\n".join(out)
    print(text)
    (C.SCRATCH / "judge.out").write_text(text + "\n")
    with open(C.SCRATCH / "judge.items.tsv", "w") as f:
        f.write("id\tgame\tply\tset\tcorpus\tphase\tfold\tgap\tshare1\tpassing (change closes/margin)\tnamed\n")
        for r in rs:
            ps = passing(r, r["g"], *best)
            s1 = close(r, r["f"].get("without"), r["g"]) if r["g"] else None
            f.write("\t".join([r["id"], r["key"], str(r["ply"]), r["set"], r["corpus"], r["phase"], str(r["fold"]), f"{r['g']:.3f}" if r["g"] else "none", "" if s1 is None else f"{s1:.2f}",
                               "; ".join(f"{name(s['t'])} {s['close']:.2f}/{s['margin']:.2f}" for s in ps), name(x["t"]) if (x := pick(ps)) else ""]) + "\n")
    json.dump({"c": best[0], "d": best[1], "stop": stop}, open(C.DATA / "chosen.json", "w"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

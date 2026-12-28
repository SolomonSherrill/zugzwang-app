"""SHIP-3 C2, C3: the markers' packs and their counts, CHAIN-1's tools on this run's fresh games (EXPLANATIONS.md "SHIP-3", V5 to V7). No engine.

    python tools/ship3/marks.py round NAME RUN [HOLD]     # RUN and HOLD: two judged runs of the fresh games, HOLD with C3's rules; what only HOLD says is its own group
    python tools/ship3/marks.py ties NAME
    python tools/ship3/marks.py count NAME                # review/scratch/ship3/marks.NAME.out

Near and chains: five of every kind that is on where the games give them, then by the seed until 30 (chains: every kind first, so the shares are of a sample with more rare kinds than the
app shows; each kind has its own line). A second sentence (C1: "too early", "the same idea") is always drawn, and counted apart too."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.chain1 import marks as M  # noqa: E402
from tools.ship3 import common as S  # noqa: E402

K = S.K
WANT, EACH = 30, 5


def draw(name: str, rows: list[dict], want: int, each: int) -> list[dict]:
    rows = sorted(rows, key=lambda r: K.order(name, r["key"], r["ply"]))
    got: list[dict] = []
    games: set[str] = set()

    def take(r) -> None:
        got.append(r)
        games.add(r["key"])
    for r in rows:
        if r["out"].get("why") in ("too early", "the same idea"):
            take(r)
    by = defaultdict(list)
    for r in rows:
        by[r["out"]["kind"]].append(r)
    for again in (False, True):
        for k in sorted(by):
            for r in by[k]:
                if sum(q["out"]["kind"] == k for q in got) < each and r not in got and (again or r["key"] not in games):
                    take(r)
    for again in (False, True):
        for r in rows:
            if len(got) < want and r not in got and (again or r["key"] not in games):
                take(r)
    return got


def pack(name: str, run: str, hold: str | None) -> int:
    every = {json.loads(x)["key"] for p in K.DATA.glob("silent.*.jsonl") for x in open(p)}
    now = M.said(run)
    items = []
    fresh = M.fresh(now, every)
    for g in ("near", "chain"):
        rows = [r for r in fresh if r["out"]["span"] == g]
        got = draw(name, rows, WANT, EACH)
        print(f"{g} ({run}): {sum(r['out']['span'] == g for r in now)} said, {len(rows)} fresh, {len(got)} drawn: {dict(Counter(r['out']['kind'] for r in got))}")
        items += [(g, r) for r in got]
    if hold:
        had = {(r["key"], r["ply"]) for r in now}
        rows = [r for r in M.said(hold) if (r["key"], r["ply"]) not in had]
        got = draw(name, M.fresh(rows, every), WANT, 0)
        print(f"C3 ({hold}): {len(rows)} said only there, {len(got)} drawn: {dict(Counter(r['out']['span'] + ' ' + r['out']['kind'] for r in got))}")
        items += [("C3", r) for r in got]
    items.sort(key=lambda q: K.order("shuffle", name, q[1]["key"], q[1]["ply"]))
    # drawn first, shown after
    with open(S.DRAWN, "a") as f:
        f.writelines(f"{r['key']}\t{r['ply']}\n" for _, r in items)
    kept = {}
    for p in K.DATA.glob("reads.*.jsonl"):
        for x in map(json.loads, open(p)):
            if "test" in x:
                kept[x["k"]] = x["test"]
    K.MARKS.mkdir(parents=True, exist_ok=True)
    key, n = [], -(-len(items) // M.BATCH)
    for p in range(n):
        out = []
        for i, (g, r) in enumerate(items[p * M.BATCH:(p + 1) * M.BATCH], p * M.BATCH + 1):
            out.append(M.block(i, r, kept))
            key.append([i, g, r["out"].get("why") or "-", r["key"], r["ply"], r["label"], r["out"]["role"], f"{r['out']['span']} {r['out']['kind']}", r["out"]["sentence"], r["fen"]])
        (K.MARKS / f"{name}.p{p + 1}.md").write_text("\n".join(out))
    (K.MARKS / f"{name}.key.json").write_text(json.dumps(key))
    (K.SCRATCH / f"marks.{name}.set.txt").write_text("".join("\t".join(map(str, q[:5])) + "\n" for q in key))
    print(f"{name}: {len(items)} items in {n} packs")
    return 0


def count(name: str) -> int:
    key, v = M.votes(name)
    X = []
    for i, g, why, k, ply, _, role, kind, text, fen in key:
        x = v[i]
        X.append({"i": i, "g": g, "why": why, "k": k, "ply": ply, "role": role, "kind": kind, "text": text, "fen": fen, "marks": x,
                  "true": sum(a["true"] for a in x) * 2 > len(x), "real": sum(a["real"] for a in x) * 2 > len(x), "simpler": sum(bool(a["simpler"]) for a in x) * 2 > len(x)})
    out = [f"== SHIP-3 {name}: two blind markers, a third on splits; bars: true {M.TRUE:.2f}, the real reason {M.REAL:.2f}",
           "group | true | of | share [Wilson 95 %] | the real reason | share | a simpler sentence would say it better"]

    def line(what, xs):
        if not xs:
            return
        n, k, m = len(xs), sum(x["true"] for x in xs), sum(x["real"] for x in xs)
        lo, hi = M.wilson(k, n)
        out.append(f"{what} | {k} | {n} | {k / n:.2f} [{lo:.2f}, {hi:.2f}]{'' if k / n >= M.TRUE else ' BELOW'} | {m} | {m / n:.2f}{'' if m / n >= M.REAL else ' BELOW'} | {sum(x['simpler'] for x in xs)}")
    for g in ("near", "chain", "C3"):
        line(g, [x for x in X if x["g"] == g])
        for kind, _ in Counter(x["kind"] for x in X if x["g"] == g).most_common():
            line(f"  {kind}", [x for x in X if x["g"] == g and x["kind"] == kind])
    for w in ("too early", "the same idea"):
        line(f"C1, {w} (counted above too)", [x for x in X if x["why"] == w])
    out += ["", "-- not true, or not the real reason, or a simpler sentence asked for by two"]
    for x in X:
        if not (x["true"] and x["real"]) or x["simpler"]:
            out.append(f"{x['i']}\t{x['g']}\t{x['role']}\t{x['kind']}\t{x['k']}\t{x['ply']}\t{x['text']}\t{x['fen']}\n" + "\n".join(
                f"    {a['said']} real:{'yes' if a['real'] else 'no'} on:{a['on']} near:{a['near']}{' simpler: ' + a['simpler'] if a['simpler'] else ''} - {a['note']}" for a in x["marks"]))
    (K.SCRATCH / f"marks.{name}.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit({"round": lambda: pack(a[1], a[2], a[3] if len(a) > 3 else None), "ties": lambda: M.ties(a[1]), "count": lambda: count(a[1])}[a[0]]())

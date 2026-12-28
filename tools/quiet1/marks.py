"""QUIET-1 D: the markers' sets, dossiers and tallies (EXPLANATIONS.md "QUIET-1", Q3, Q6, Q8). No engine.

    python tools/quiet1/marks.py tune [per=20]           # round A1: his half A, one family per item, any family that holds
    python tools/quiet1/marks.py build <round> [per=30]  # half B under the frozen rules, his and Lichess apart
    python tools/quiet1/marks.py split <round>
    python tools/quiet1/marks.py tally <round>

A marker's line: id<TAB>true yes|partly|no<TAB>the real reason yes|partly|no<TAB>the nearest cause yes|no<TAB>note.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.quiet1 import common as Q  # noqa: E402
from tools.quiet1 import verdict as V  # noqa: E402

DIR = Q.SCRATCH / "marks"
WORK = Q.DATA / "marks"
PART = 20


def line_san(fen: str, ucis: list[str], n: int = 8) -> str:
    b, out = chess.Board(fen), []
    for i, u in enumerate(ucis[:n]):
        m = chess.Move.from_uci(u)
        out.append((f"{b.fullmove_number}. " if b.turn else f"{b.fullmove_number}... " if i == 0 else "") + b.san(m))
        b.push(m)
    return " ".join(out)


def block(r: dict) -> str:
    b = chess.Board(r["fen"])
    out = [f"### {r['id']}", f"{'White' if b.turn else 'Black'} to move. FEN: {r['fen']}", "```", str(b), "```"]
    for name, line in (("better", r["a"]), ("played", r["b"])):
        a = b.copy(stack=False)
        a.push_uci(line[0])
        out += [f"The {name} move and the engine's line after it (Stockfish 18, depth 14): {line_san(r['fen'], line)}", f"The board right after the {name} move: {a.fen()}"]
    return "\n".join(out + [f"The played move costs {r['y'] * 100:.0f} points of winning chances in 100.", f"The claim: \"{r['claim']}\"", ""])


def load(corpus: str, h: str) -> list[dict]:
    return [r for r in Q.rows(Q.DATA / f"facts_{corpus}_{h}.jsonl") if r["kind"] == "bp" and not r["seen"] and "error" not in r["f"]]


def used(rnd: str) -> set[str]:
    out = set()
    for p in [*DIR.glob("*.set.txt"), Q.SCRATCH / "read.set.txt"]:
        if p.exists() and p.name != f"r{rnd}.set.txt":
            out |= {x.split("\t")[1] for x in open(p)}
    return out


def save(rnd: str, got: list[dict]) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    DIR.mkdir(parents=True, exist_ok=True)
    got.sort(key=lambda r: Q.sha(f"quiet1-mix:{rnd}:{r['key']}"))
    for i, r in enumerate(got, 1):
        r["id"] = f"{rnd}{i:03d}"
        r["claim"] = V.claim(r, r["fam"])
    (WORK / f"r{rnd}.key.json").write_text(json.dumps(got))
    (DIR / f"r{rnd}.set.txt").write_text("".join(f"{r['id']}\t{r['key']}\t{r['ply']}\t{r['corpus']}\t{r['phase']}\t{r['fam']}\t{r['claim']}\n" for r in got))
    n = -(-len(got) // PART)
    for q in range(n):
        (WORK / f"r{rnd}.p{q + 1}.txt").write_text("\n".join(block(r) for r in got[q::n]))
    print(f"round {rnd}: {len(got)} items in {n} parts; {dict(Counter((r['corpus'], r['fam']) for r in got))}")


def draw(rs: list[dict], rnd: str, per: int, fams, choose, taken: set[str]) -> list[dict]:
    """Up to *per* items a family, one per game, the rarest family first, in the round's hash order."""
    pool = defaultdict(list)
    for r in sorted(rs, key=lambda r: Q.sha(f"quiet1-item:{rnd}:{r['key']}:{r['ply']}")):
        for f in choose(r):
            pool[f].append(r)
    got = []
    for f in sorted(fams, key=lambda f: len(pool[f])):
        k = 0
        for r in pool[f]:
            if k < per and r["key"] not in taken:
                taken.add(r["key"])
                got.append({**r, "fam": f})
                k += 1
    return got


def tune(per: int = 20, rnd: str = "A") -> None:
    save(rnd, draw(load("his", "A"), rnd, per, V.FAMILIES, V.holds, used(rnd)))


def build(rnd: str, per: int = 30) -> None:
    taken, got = used(rnd), []
    for c in {"h": ("his",), "l": ("lichess",)}.get(rnd[-1], ("his", "lichess")):       # "1h" round 1 on his games, "1l" on Lichess
        got += draw(load(c, "B"), rnd, per, V.RULES["speaks"], lambda r: [v] if (v := V.verdict(r)) else [], taken)
    save(rnd, got)


def answers(rnd: str):
    key = {r["id"]: r for r in json.loads((WORK / f"r{rnd}.key.json").read_text())}
    ans: dict = defaultdict(dict)
    for p in sorted(DIR.glob(f"r{rnd}.m*.tsv")):
        for x in open(p):
            t = x.rstrip("\n").split("\t")
            if t[0] in key and len(t) >= 4:
                ans[t[0]][p.name.split(".")[1]] = [v.strip().lower() for v in t[1:4]] + [t[4] if len(t) > 4 else ""]
    return key, ans


def split(rnd: str) -> None:
    key, ans = answers(rnd)
    ids = [i for i in key if len({tuple(v == "yes" for v in ans[i][m][:2]) for m in ("m1", "m2") if m in ans[i]}) > 1 or not {"m1", "m2"} <= set(ans[i])]
    n = max(1, -(-len(ids) // 25))
    for q in range(n):
        (WORK / f"r{rnd}.split{q + 1}.txt").write_text("\n".join(block(key[i]) for i in ids[q::n]))
    print(f"round {rnd}: {len(ids)} of {len(key)} split, {n} parts")


def majority(vs: list, q: int) -> bool:
    return sum(v[q] == "yes" for v in vs) * 2 > len(vs)


def tally(rnd: str) -> None:
    key, ans = answers(rnd)
    res = {i: [majority(list(ans[i].values()), q) for q in range(3)] for i in key}
    out = [f"QUIET-1 markers, round {rnd}: {len(key)} items, two markers each, a third on splits ({sum(len(ans[i]) > 2 for i in key)}); bars per family: true 0.90, the real reason 0.80"]

    def row(name, ids):
        a, b = (sum(res[i][q] for i in ids) for q in (0, 1))
        ok = bool(ids) and a / len(ids) >= .9 and b / len(ids) >= .8
        return f"  {name:26s} true {Q.rate(a, len(ids))}  the real reason {Q.rate(b, len(ids))}  nearest cause {sum(res[i][2] for i in ids)}/{len(ids)}  {'PASS' if ok else 'below'}"
    for c in ("his", "lichess"):
        for f in V.FAMILIES:
            ids = [i for i, r in key.items() if r["corpus"] == c and r["fam"] == f]
            if ids:
                out.append(row(f"{c}, {f}", ids))
        ids = [i for i, r in key.items() if r["corpus"] == c]
        if ids:
            out.append(row(f"{c}, all", ids))
    for t, g in (("phase", lambda r: r["phase"]), ("points lost", lambda r: Q.band(r["y"])), ("family, both", lambda r: r["fam"])):
        out.append(f"by {t}:")
        by = defaultdict(list)
        for i, r in key.items():
            by[g(r)].append(i)
        out += [row(k, v) for k, v in sorted(by.items())]
    two = [(ans[i]["m1"], ans[i]["m2"]) for i in key if {"m1", "m2"} <= set(ans[i])]
    for q, n in enumerate(("true", "the real reason")):
        out.append(f"  the two markers agree on {n}: {Q.rate(sum((a[q] == 'yes') == (b[q] == 'yes') for a, b in two), len(two))}")
    print("\n".join(out))
    (DIR / f"r{rnd}.out").write_text("\n".join(out) + "\n")
    (DIR / f"r{rnd}.verdicts.tsv").write_text("".join(
        f"{i}\t{r['key']}\t{r['ply']}\t{r['corpus']}\t{r['phase']}\t{r['fam']}\t" + "\t".join("yes" if v else "no" for v in res[i]) + f"\t{r['claim']}\t"
        + " | ".join(f"{m}: {'/'.join(v[:3])} {v[3]}" for m, v in ans[i].items()) + "\n" for i, r in key.items()))


if __name__ == "__main__":
    a = sys.argv[1:]
    {"tune": lambda *x: tune(*map(int, x)), "build": lambda n, *x: build(n, *map(int, x)), "split": split, "tally": tally}[a[0]](*a[1:])

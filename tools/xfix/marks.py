"""EXPLAIN-FIX D: the markers' packs, their count, and the ten items of his text read (EXPLANATIONS.md "EXPLAIN-FIX", F13, F14). No engine.

    python tools/xfix/marks.py read STUDY                 # sets aside the ten items first: review/scratch/xfix/read.set.txt
    python tools/xfix/marks.py pack STUDY ROUND [FAMILY ...]   # 30 a family: .work/xp/EXPLAIN-FIX/marks/r<N>.p<K>.txt, the key beside them
    python tools/xfix/marks.py ties ROUND                 # the items its two markers split on: r<N>.tie.txt
    python tools/xfix/marks.py count ROUND                # review/scratch/xfix/marks.r<N>.out

Answers: r<N>.p<K>.m<J>.tsv and r<N>.tie.m3.tsv, "n TAB true|partly|false TAB real TAB on-its-move TAB nearest TAB right-gain TAB note".
Fresh: every (game, ply) an earlier run's set file, marks or read names is left out (`seen`), and every earlier round's of this run.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix.say import DATA, SCRATCH  # noqa: E402
from tools.xmap import common as C  # noqa: E402
from tools.xmap.marks import san_line, show, wilson  # noqa: E402

MARKS = DATA / "marks"
FAMILIES = ("engine_line", "rules", "why_now C", "why_now G", "good_parries", "effects")
PER, PACK, BAR = 30, 30, 0.90
TEXT = {".txt", ".tsv", ".out", ".md", ".json", ".html", ".jsonl", ".csv"}
KEY = re.compile(r"[A-Za-z0-9]{8,12}")
INT = re.compile(r"(?<![\w.])\d{1,3}(?![\w])")


def order(*k) -> str:
    return hashlib.sha1((":".join(map(str, ("xfix", *k)))).encode()).hexdigest()


def rows(study: str) -> list[dict]:
    return [json.loads(x) for s in study.split(",") for x in open(DATA / f"{s}.jsonl")]


def seen(keys: set[str]) -> dict[str, set[int]]:
    """Every (game, ply) named on a line of an earlier run's set files, marks and reads: any number on the line counts as a ply (too many
    left out, never too few)."""
    roots = [C.MAIN / "review" / "reads", *(C.MAIN / ".work").glob("*/marks"), *(C.MAIN / ".work").glob("*/*/marks"), *(C.MAIN / ".work").glob("*marks*"),
             *(C.MAIN / "review" / "scratch").glob("**/marks"), *(C.MAIN / "review" / "scratch").glob("**/*_marks")]
    files = {p for r in roots if r.is_dir() and "wt_" not in str(r) and "EXPLAIN-FIX" not in str(r) for p in r.rglob("*") if p.suffix in TEXT}
    for p in (C.MAIN / "review" / "scratch").rglob("*"):
        if p.suffix in TEXT and "xfix" not in p.parts and (p.name.endswith(".set.txt") or "mark" in p.name or "read" in p.name or "check" in p.name):
            files.add(p)
    out: dict = defaultdict(set)
    for p in sorted(files):
        if p.stat().st_size > 40_000_000:
            continue
        text = p.read_text(errors="ignore")
        if p.suffix in (".json", ".jsonl"):
            text = re.sub(r"[\[{]", "\n", text)
        for line in text.splitlines():
            ks = {k for k in KEY.findall(line) if k in keys}
            if ks:
                nums = {int(x) for x in INT.findall(line)}
                for k in ks:
                    out[k] |= nums
    print(f"seen: {len(files)} files, {sum(map(len, out.values()))} (game, number) pairs over {len(out)} games")
    return out


def family(r: dict, which: str = "") -> list[tuple[str, str]]:
    """The families of a row with the text each shows."""
    f, t = r[f"{which}families"], list(r[f"{which}texts"])
    out = []
    for i, name in enumerate(f):
        text = t[i] if name in ("why_now", "effects") or i == len(f) - 1 else t[i]
        if name == "effects":
            text = f"{san_line(r['fen'], [r['played']])} {t[-1]}."
        out.append((f"why_now {r['kind']}" if name == "why_now" else name, text))
    return out


def done(upto: int) -> set:
    out = set()
    for p in SCRATCH.glob("*.set.txt"):
        m = re.fullmatch(r"marks\.r(\d+)\.set\.txt", p.name)
        if p.name == "read.set.txt" or (m and int(m.group(1)) < upto):
            out |= {(q[-2], int(q[-1])) for q in (x.split("\t") for x in p.read_text().splitlines())}
    return out


def pack(study: str, rnd: int, fams) -> int:
    R = rows(study)
    out = done(rnd)
    old = {} if rnd == 6 else seen({r["key"] for r in R})      # round 6: COST-5's sentences in slots this run emptied, new whatever the position
    used = {k for k, _p in out}
    items, held = [], {}
    for name in fams or FAMILIES:
        got: list = []
        for corpus in ("his", "lichess"):
            best: dict = {}
            for r in R:
                if r["corpus"] != corpus or (corpus == "his" and r["half"] != "B") or r["ply"] in old.get(r["key"], ()) or (r["key"], r["ply"]) in out:
                    continue
                for f, text in family(r):
                    if f == name and (name != "effects" or re.search(r"\b(wins|takes|saves|threatens|forks)\b", text) or True):
                        o = order(f"r{rnd}", name, r["key"], r["ply"])
                        if r["key"] not in best or o < best[r["key"]][0]:
                            best[r["key"]] = (o, r, text)
            held[f"{name}, {corpus}"] = len(best)
            fresh = sorted(best.values(), key=lambda v: (v[1]["key"] in used, v[0]))
            got += [(name, r, t) for _o, r, t in fresh[:PER - len(got)]]
        items += got
    items.sort(key=lambda x: order("shuffle", rnd, x[0], x[1]["key"], x[1]["ply"]))
    MARKS.mkdir(parents=True, exist_ok=True)
    key = []
    for p in range(-(-len(items) // PACK)):
        txt = []
        for i, (name, r, t) in enumerate(items[p * PACK:(p + 1) * PACK], p * PACK + 1):
            txt.append(block(i, r, t))
            key.append([i, name, r["corpus"], r["key"], r["ply"], r["label"], r["rule"], t])
        (MARKS / f"r{rnd}.p{p + 1}.txt").write_text("\n".join(txt))
    (MARKS / f"r{rnd}.key.json").write_text(json.dumps(key))
    (SCRATCH / f"marks.r{rnd}.set.txt").write_text("".join(f"{k[0]}\t{k[1]}\t{k[2]}\t{k[3]}\t{k[4]}\n" for k in key))
    print(f"{len(items)} items in {-(-len(items) // PACK)} packs; games holding a fresh one: {held}")
    return 0


def block(i, r, t) -> str:
    who = '"You" in the sentence is ' + ("the mover." if r["whose"] in ("his", "mover") else "the other side, not the mover.")
    prev = {"fen": r["prev"][0], "played": r["prev"][1]} if r["prev"] else None
    return show(i, {**r, "pv": r["pv"][:16], "after": r["after"][:16]}, prev, t, who).replace("score after", " score after")


def answers(name: str) -> list[dict]:
    out = []
    for p in sorted(MARKS.glob(f"{name}.m*.tsv")):
        d = {}
        for s in p.read_text().splitlines():
            q = [x.strip() for x in s.split("\t")]
            if len(q) >= 6 and q[0].isdigit():
                d[int(q[0])] = {"true": q[1].lower(), "real": q[2].lower(), "on": q[3].lower(), "near": q[4].lower(), "gain": q[5].lower(), "note": q[6] if len(q) > 6 else ""}
        out.append(d)
    return out


def votes(rnd: int) -> tuple[list, dict]:
    key = json.loads((MARKS / f"r{rnd}.key.json").read_text())
    v = defaultdict(list)
    for p in range(1, -(-len(key) // PACK) + 1):
        for a in answers(f"r{rnd}.p{p}"):
            for i, x in a.items():
                v[i].append(x)
    for a in answers(f"r{rnd}.tie"):
        for i, x in a.items():
            v[i].append(x)
    return key, v


def yes(x: dict) -> bool:
    return x["true"] == "true" and x["gain"] != "no"


def ties(rnd: int) -> int:
    key, v = votes(rnd)
    packs = "\n".join((MARKS / f"r{rnd}.p{p}.txt").read_text() for p in range(1, -(-len(key) // PACK) + 1))
    blocks = {int(re.match(r"### (\d+)", b).group(1)): b for b in re.split(r"(?m)^(?=### \d+$)", packs) if b.startswith("###")}
    short = [k[0] for k in key if len(v[k[0]]) < 2]
    split = [k[0] for k in key if len(v[k[0]]) >= 2 and len({yes(x) for x in v[k[0]][:2]}) > 1]
    (MARKS / f"r{rnd}.tie.txt").write_text("\n".join(blocks[i] for i in split))
    print(f"round {rnd}: {len(split)} splits {split}; items short of two marks: {short}")
    return 1 if short else 0


def count(rnd: int) -> int:
    key, v = votes(rnd)
    fam, bad = defaultdict(list), []
    real = defaultdict(list)
    for i, name, corpus, k, ply, label, rule, t in key:
        x = v[i]
        n = sum(yes(a) for a in x)
        ok = n * 2 > len(x)
        fam[name].append(ok)
        real[name].append(sum(a["real"] == "yes" for a in x) * 2 > len(x))
        if not ok:
            bad.append(f"{i}\t{name}\t{corpus}\t{k}\t{ply}\t{label}\t{rule}\t{t}\n" + "\n".join(f"    {a['true']} gain:{a['gain']} on:{a['on']} near:{a['near']} - {a['note']}" for a in x))
    out = [f"== EXPLAIN-FIX D, round {rnd}: two markers, a third on splits; true = every part true and the gain or threat the right one; bar {BAR}"]
    for name in FAMILIES:
        if fam[name]:
            k, n = sum(fam[name]), len(fam[name])
            lo, hi = wilson(k, n)
            out.append(f"{name}: {k}/{n} true = {k / n:.2f} ({lo:.2f}-{hi:.2f}) {'MEETS' if k / n >= BAR else 'misses'}; the real reason {sum(real[name])}/{n}")
    out += ["", "-- not true --", *bad]
    (SCRATCH / f"marks.r{rnd}.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


def read(study: str) -> int:
    """Ten of half B whose sentence changed or went silent: two of each family in turn, one a game, seeded, none seen before."""
    R = [r for r in rows(study) if r["corpus"] == "his" and r["half"] == "B" and r["whose"] == "his"]
    old = seen({r["key"] for r in R})
    pick, games = [], set()
    pool: dict = defaultdict(list)
    for r in R:
        if r["ply"] in old.get(r["key"], ()):
            continue
        was, now = dict(family(r, "old_")), dict(family(r))
        for f, t in was.items():
            f2 = f if f in FAMILIES else next((x for x in FAMILIES if x.startswith(f)), None)
            if f2 and now.get(f) != t:
                pool[f2 if f != "why_now None" else "why_now C"].append((order("read", r["key"], r["ply"]), r, t, now.get(f), f))
    fixed = [(x.split("\t")[1], x.split("\t")[2], int(x.split("\t")[3])) for x in (SCRATCH / "read.set.txt").read_text().splitlines()] \
        if (SCRATCH / "read.set.txt").exists() else []
    if fixed:                                                        # the same ten, their sentences by the study given
        by = {(r["key"], r["ply"]): r for r in R}
        for f, k, p in fixed:
            r = by[k, p]
            was, now = dict(family(r, "old_")), dict(family(r))
            g = next(x for x in was if x == f or x.startswith(f.split()[0]))
            if was[g] != now.get(g):                                 # one that no longer changes (the effects, off) gives way to a rule's
                pick.append((f, r, was[g], now.get(g), g))
                games.add(k)
    marked = done(99)
    want = ["rules"] * (len(fixed) - len(pick)) if fixed else ["engine_line", "rules", "engine_line", "rules", "why_now G", "good_parries", "effects", "rules", "engine_line", "good_parries", "why_now C"]
    for n, f in enumerate(want):
        if len(pick) == 10:
            break
        cand = sorted((x for x in pool[f] if x[1]["key"] not in games and (x[1]["key"], x[1]["ply"]) not in marked), key=lambda x: x[0])
        # engine_line and rules take a renamed, a silent and a renamed or silent one in turn
        c = [x for x in cand if (x[3] is None) == (n in (1, 2, 8))] or cand
        if c:
            pick.append((f, *c[0][1:]))
            games.add(c[0][1]["key"])
    lines, sets = [], []
    link = (SCRATCH / "link.txt").read_text().strip()     # kept under review/: the public scan reads it as a game link
    for i, (f, r, was, now, _f) in enumerate(pick, 1):
        first = [t for _n, t in family(r)]
        lines.append(f"{i}. {link}{r['fen'].replace(' ', '_')}\n   move: {san_line(r['fen'], [r['played']])}\n   best line: {san_line(r['fen'], r['pv'], 12)}\n"
                     f"   after the move: {san_line(r['fen'], [r['played'], *r['after']], 13)}\n   before: {was}\n   after: {now or 'silent'}"
                     + (f" (the card now says: {first[0]})" if not now and first else ""))
        sets.append(f"{i}\t{f}\t{r['key']}\t{r['ply']}\n")
    (SCRATCH / "read.txt").write_text("\n\n".join(lines) + "\n")
    (SCRATCH / "read.set.txt").write_text("".join(sets))
    print("\n\n".join(lines), "\n", {k: len(x) for k, x in pool.items()})
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit({"read": lambda: read(a[1]), "pack": lambda: pack(a[1], int(a[2]), a[3:]), "ties": lambda: ties(int(a[1])), "count": lambda: count(int(a[1]))}[a[0]]())

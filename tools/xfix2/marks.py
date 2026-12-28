"""EXPLAIN-FIX-2: the markers' packs and their counts (EXPLANATIONS.md "EXPLAIN-FIX-2", X9, X10, X12, X13). No engine.

    python tools/xfix2/marks.py b A0                          # B: 20 old sentences a silencing reason and as many still shown: marks/b.p<K>.txt
    python tools/xfix2/marks.py checks STUDY NAME [N]         # X10: N (30) of what each check still silences, half B, the sentence it would have shown
    python tools/xfix2/marks.py shown STUDY NAME [FAMILY ...]  # E: 30 fresh a family
    python tools/xfix2/marks.py ties NAME | count NAME        # the splits; the counts: review/scratch/xfix2/marks.NAME.out

Answers: marks/NAME.p<K>.m<J>.tsv and NAME.tie.m3.tsv: "n TAB true|partly|false TAB real TAB on-its-move TAB nearest TAB right-gain TAB fault TAB note"; fault is what
alone is wrong where it is not true: none, count, allows or other.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xfix2 import common as X  # noqa: E402
from tools.xmap.marks import san_line, show, wilson  # noqa: E402

MARKS, SCRATCH = X.MARKS, X.SCRATCH
PACK, BAR = 40, 0.90
CARD = ("engine_line", "rules", "loss")
#: X9: the reasons that are one test in two families
SAME = {"the best line loses as much": "the best move loses it too", "the line wins more than it": "the line wins more than it (rules)",
        "the line wins more than the claim names": "the line wins more than the claim names (engine line)"}


def first(ts):
    return ts[0] if ts else None


def block(i, r, t) -> str:
    who = '"You" in the sentence is ' + ("the mover." if r["whose"] in ("his", "mover") else "the other side, not the mover.")
    prev = {"fen": r["prev"][0], "played": r["prev"][1]} if r["prev"] else None
    pre = {**r, "pv": r["pv"][:16], "after": r["after"][:16]}
    s = show(i, pre, prev, t, who)
    # both lines in full to 16 half-moves: a gain given back late has to be seen
    best, play = san_line(r["fen"], r["pv"], 16), san_line(r["fen"], [r["played"], *r["after"]], 17)
    s = re.sub(r"(?m)^(Engine's best line before the move: ).*?(   score )", lambda m: m.group(1) + best + m.group(2), s)
    return re.sub(r"(?m)^(The move played and the engine's best line after it: ).*?(   score after )", lambda m: m.group(1) + play + m.group(2), s)


def write(name: str, items: list) -> None:
    """items: (group, row, sentence)."""
    items.sort(key=lambda x: X.order("shuffle", name, x[0], x[1]["key"], x[1]["ply"]))
    MARKS.mkdir(parents=True, exist_ok=True)
    key = []
    for p in range(-(-len(items) // PACK)):
        txt = []
        for i, (g, r, t) in enumerate(items[p * PACK:(p + 1) * PACK], p * PACK + 1):
            txt.append(block(i, r, t))
            key.append([i, g, r["corpus"], r["key"], r["ply"], r["label"], r.get("old_rule") or r["rule"], t])
        (MARKS / f"{name}.p{p + 1}.txt").write_text("\n".join(txt))
    (MARKS / f"{name}.key.json").write_text(json.dumps(key))
    (SCRATCH / f"marks.{name}.set.txt").write_text("".join(f"{k[0]}\t{k[1]}\t{k[2]}\t{k[3]}\t{k[4]}\n" for k in key))
    print(f"{name}: {len(items)} items in {-(-len(items) // PACK)} packs: {dict(Counter(k[1] for k in key))}")


def draw(cands: list, name: str, group: str, n: int, used: set) -> list:
    """*n* of (row, sentence), seeded, one a game where there are games enough."""
    got, games = [], set()
    c = sorted(cands, key=lambda x: X.order(name, group, x[0]["key"], x[0]["ply"]))
    for again in (False, True):
        for r, t in c:
            k = (r["key"], r["ply"])
            if len(got) < n and k not in used and (again or r["key"] not in games):
                got.append((group, r, t))
                used.add(k)
                games.add(r["key"])
    return got


def fresh(R: list, name: str) -> list:
    # the keys of every game, not this study's alone: with a small study a whole population's list falls under X.POPULATION and all is "seen"
    old = X.seen({r["key"] for r in X.rows("A7", "B6")} | {r["key"] for r in R})
    mine = X.done(f"marks.{name}")
    return [r for r in R if r["ply"] not in old.get(r["key"], ()) and (r["key"], r["ply"]) not in mine]


def pack_b(study: str) -> int:
    R = [r for r in X.rows(study) if r["corpus"] == "his" and r["half"] == "A"]
    F = fresh(R, "b")
    by, pts, n = defaultdict(list), Counter(), Counter()
    shown = []
    for r in R:
        o = first(r["old_families"])
        if o in ("rules", "engine_line") and not r["card"] and r["silencer"]:
            g = SAME.get(r["silencer"], r["silencer"])
            n[g] += 1
            pts[g] += r["loss"] or 0
    for r in F:
        o = first(r["old_families"])
        if o in ("rules", "engine_line"):
            if not r["card"] and r["silencer"]:
                by[SAME.get(r["silencer"], r["silencer"])].append((r, r["old_texts"][0]))
            elif r["card"] == r["old_texts"][0]:
                shown.append((r, r["card"]))
    items, used = [], set()
    for g in sorted(by, key=lambda g: -n[g]):
        if n[g] >= 20:
            items += draw(by[g], "b", g, 20, used)
    items += draw(shown, "b", "still shown", len(items), used)
    (MARKS / "b.pop.json").write_text(json.dumps({g: [n[g], round(pts[g], 1), len(by[g])] for g in n}))
    write("b", items)
    return 0


def pack_checks(study: str, name: str, n: int = 30) -> int:
    """X10: what each check still silences on half B: the row's "would" (what the card said before EXPLAIN-FIX)."""
    R = [r for r in X.rows(study) if r["corpus"] == "his" and r["half"] == "B" and not r["card"] and first(r["old_families"]) in ("rules", "engine_line") and r["silencer"]]
    print({k: v for k, v in Counter(SAME.get(r["silencer"], r["silencer"]) for r in R).most_common()})
    by = defaultdict(list)
    for r in fresh(R, name):
        by[SAME.get(r["silencer"], r["silencer"])].append((r, r["old_texts"][0]))
    items, used = [], set()
    for g in sorted(by):
        items += draw(by[g], name, g, n, used)
    write(name, items)
    return 0


def family(r: dict) -> list[tuple[str, str]]:
    out = []
    for f, t in zip(r["families"], r["texts"]):
        if f in ("effects", "compared"):
            continue
        out.append(("why_now " + r["kind"] if f == "why_now" and r["kind"] else f, t))
    return out


def group_of(r: dict, f: str) -> str:
    if f != "loss":
        return f
    return {"settled": "the settled loss", "missed": "the settled miss"}.get(r["form"], "the plain loss")


def pack_shown(study: str, name: str, fams: list[str], n: int = 30, least: int = 12) -> int:
    """E: *n* a family, his half B first; at least *least* of them the new wordings (the row's "reword"; X12)."""
    R = X.rows(*study.split(","))
    F = fresh([r for r in R if r["families"] and (r["corpus"] == "lichess" or r["half"] == "B" or "M5" in r["families"])], name)     # (M5: too few in half B)
    items, used = [], set()
    for want in fams:
        got: list = []
        for corpus in ("his", "lichess"):
            c = [(r, t) for r in F if r["corpus"] == corpus for f, t in family(r) if group_of(r, f) == want]
            new = [x for x in c if x[0]["reword"] or " now mate" in x[1]]
            print(f"{want}, {corpus}: {len(c)} fresh, {len(new)} in a new wording")
            if len([x for x in got if x[1]["reword"]]) < least:
                got += draw(new, name, want, min(least, n - len(got)), used)
            got += draw(c, name, want, n - len(got), used)
        items += got
    write(name, items)
    return 0


def answers(name: str) -> list[dict]:
    out = []
    for p in sorted(MARKS.glob(f"{name}.m*.tsv")):
        d = {}
        for s in p.read_text().splitlines():
            q = [x.strip() for x in s.split("\t")]
            if len(q) >= 7 and q[0].isdigit():
                d[int(q[0])] = {"true": q[1].lower(), "real": q[2].lower(), "on": q[3].lower(), "near": q[4].lower(), "gain": q[5].lower(), "fault": q[6].lower(),
                                "note": q[7] if len(q) > 7 else ""}
        out.append(d)
    return out


def votes(name: str) -> tuple[list, dict]:
    key = json.loads((MARKS / f"{name}.key.json").read_text())
    v = defaultdict(list)
    for p in range(1, -(-len(key) // PACK) + 1):
        for a in answers(f"{name}.p{p}"):
            for i, x in a.items():
                v[i].append(x)
    for a in answers(f"{name}.tie"):
        for i, x in a.items():
            v[i].append(x)
    return key, v


def yes(x: dict) -> bool:
    return x["true"] == "true" and x["gain"] != "no"


def ties(name: str) -> int:
    key, v = votes(name)
    packs = "\n".join((MARKS / f"{name}.p{p}.txt").read_text() for p in range(1, -(-len(key) // PACK) + 1))
    blocks = {int(re.match(r"### (\d+)", b).group(1)): b for b in re.split(r"(?m)^(?=### \d+$)", packs) if b.startswith("###")}
    short = [k[0] for k in key if len(v[k[0]]) < 2]
    split = [k[0] for k in key if len(v[k[0]]) >= 2 and len({yes(x) for x in v[k[0]][:2]}) > 1]
    (MARKS / f"{name}.tie.txt").write_text("\n".join(blocks[i] for i in split))
    print(f"{name}: {len(split)} splits {split}; items short of two marks: {short}")
    return 1 if short else 0


def verdicts(name: str) -> dict:
    key, v = votes(name)
    out = {}
    for i, g, corpus, k, ply, label, rule, t in key:
        x = v[i]
        no = [a["fault"] for a in x if not yes(a)]
        out[k, ply] = {"i": i, "group": g, "true": sum(map(yes, x)) * 2 > len(x), "real": sum(a["real"] == "yes" for a in x) * 2 > len(x),
                       "fault": Counter(no).most_common(1)[0][0] if no else None, "text": t, "notes": [a["note"] for a in x], "label": label, "rule": rule,
                       "corpus": corpus, "marks": x}
    return out


def count(name: str) -> int:
    V = verdicts(name)
    pop = json.loads((MARKS / "b.pop.json").read_text()) if name == "b" else {}
    fam = defaultdict(list)
    for x in V.values():
        fam[x["group"]].append(x)
    out = [f"== EXPLAIN-FIX-2 {name}: two blind markers, a third on splits; true = every part true and the gain or threat the right one",
           "group | " + ("moves, points on half A | " if pop else "") + "true | of | share [Wilson 95 %] | the real reason | not true: only the count | only \"allows\" | other"]
    for g in sorted(fam, key=lambda g: (-pop.get(g, [0])[0], g)):
        xs = fam[g]
        k, n = sum(x["true"] for x in xs), len(xs)
        lo, hi = wilson(k, n)
        f = Counter(x["fault"] if x["fault"] in ("count", "allows") else "other" for x in xs if not x["true"])
        out.append(f"{g} | " + (f"{pop[g][0]}, {pop[g][1]} | " if g in pop else "- | " if pop else "")
                   + f"{k} | {n} | {k / n:.2f} [{lo:.2f}, {hi:.2f}]{' MEETS' if k / n >= BAR else ''} | {sum(x['real'] for x in xs)} | {f['count']} | {f['allows']} | {f['other']}")
    out += ["", "-- not true --"]
    for (k, ply), x in sorted(V.items(), key=lambda kv: (kv[1]["group"], kv[1]["i"])):
        if not x["true"]:
            out.append(f"{x['i']}\t{x['group']}\t{x['corpus']}\t{k}\t{ply}\t{x['label']}\t{x['rule']}\t{x['text']}\n"
                       + "\n".join(f"    {a['true']} gain:{a['gain']} on:{a['on']} near:{a['near']} fault:{a['fault']} - {a['note']}" for a in x["marks"]))
    (SCRATCH / f"marks.{name}.out").write_text("\n".join(out) + "\n")
    print("\n".join(out[:2 + len(fam)]))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit({"b": lambda: pack_b(a[1]), "checks": lambda: pack_checks(a[1], a[2], int(a[3]) if len(a) > 3 else 30),
                      "shown": lambda: pack_shown(a[1], a[2], a[3:]), "ties": lambda: ties(a[1]), "count": lambda: count(a[1])}[a[0]]())

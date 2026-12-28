"""CHAIN-1 E: the markers' packs and their counts (EXPLANATIONS.md "CHAIN-1", H9 to H12). No engine: every search shown is from the run's own files.

    python tools/chain1/marks.py round NAME CORPUS:GROUP:RUN:N ...   # N fresh of a judged run: his:near:b4:30 lichess:chain:lb4:30; a corpus "… with a card" is counted apart
    python tools/chain1/marks.py ties NAME                      # the items the two markers split on
    python tools/chain1/marks.py count NAME                     # review/scratch/chain1/marks.NAME.out

A marker's line: n TAB true|partly|false TAB real yes|no TAB on its move yes|no TAB nearest yes|no TAB simpler no|a sentence TAB note.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.chain1 import common as K  # noqa: E402
from tools.xmap.marks import wilson  # noqa: E402

BATCH = 40
TRUE, REAL = 0.90, 0.80


def said(name: str) -> list[dict]:
    return [r for p in sorted(K.DATA.glob(f"said.{name}.[0-9].jsonl")) for r in map(json.loads, open(p)) if "sentence" in r["out"]]


def seen(keys: set[str]) -> dict[str, set[int]]:
    """Every (game, ply) an earlier marker, checker or reader was given, on the folders of `tools/xfix2/common.seen`, read more exactly: on a line that names
    several games a ply counts only beside its game ("game:ply"; there any number counted for every game of the line, and all 81 of his half B were "seen"),
    and a list of more than 400 lines outside a marks or reads folder is what a measurement ran over, not what anyone was shown."""
    main = K.C.MAIN
    work, scratch = main / ".work", main / "review" / "scratch"
    roots = [main / "review" / "reads", work / "design" / "reads", *work.glob("*/marks"), *work.glob("*/*/marks"), *work.glob("*marks*"), *scratch.glob("**/marks"),
             *scratch.glob("**/*_marks"), K.MARKS, K.SCRATCH]
    files = {p for r in roots if r.is_dir() and "wt_" not in str(r).replace(str(K.SCRATCH), "") for p in r.rglob("*") if p.suffix in K.X.TEXT}
    files |= {p for p in scratch.rglob("*") if p.suffix in K.X.TEXT and (p.name.endswith(".set.txt") or any(w in p.name for w in ("mark", "read", "check")))}
    out, n, left = defaultdict(set), 0, 0
    for p in sorted(files):
        if p.stat().st_size > 40_000_000:
            continue
        text = p.read_text(errors="ignore")
        if p.suffix in (".json", ".jsonl"):
            text = re.sub(r"[\[{]", "\n", text)
        lines = text.splitlines()
        if len(lines) > 400 and not any("mark" in q or q == "reads" for q in p.parts[:-1]) and not any(w in p.name for w in ("mark", "read", "check")):
            left += 1
            continue
        n += 1
        for s in lines:
            ks = {k for k in K.X.KEY.findall(s) if k in keys}
            if len(ks) == 1:
                k = next(iter(ks))
                out[k] |= {int(x) for x in K.X.INT.findall(s.replace(k, " "))}
            else:
                for k in ks:
                    out[k] |= {int(x) for x in re.findall(re.escape(k) + r"\W{1,4}(?:ply\W{1,3})?(\d{1,3})(?!\d)", s)}
    print(f"seen: {n} files read, {left} populations left out, {sum(map(len, out.values()))} (game, number) pairs")
    return out


def fresh(R: list[dict], every: set[str]) -> list[dict]:
    """Not in an earlier marker round, checker, read or run's drawn file, this run's own rounds included."""
    old = seen(every | {r["key"] for r in R})
    for p in K.DRAWN.glob("*.txt"):
        for x in p.read_text().splitlines():
            q = x.split("\t")
            if len(q) >= 2 and q[-1].isdigit():
                old[q[-2]].add(int(q[-1]))
    return [r for r in R if r["ply"] not in old.get(r["key"], ())]


def score(s) -> str:
    cp, mate = (s["cp"], s["mate"]) if isinstance(s, dict) else s
    return f"mate in {mate}" if mate is not None and mate > 0 else f"mated in {-mate}" if mate is not None else "?" if cp is None else f"{cp / 100:+.2f}"


def block(n: int, r: dict, kept: dict) -> str:
    from zugzwang.core.why_now import verdict as V
    b0, u = chess.Board(r["fen"]), chess.Move.from_uci(r["uci"])
    b1 = b0.copy(stack=False)
    b1.push(u)
    dots = "." if b0.turn else "..."
    o = r["out"]
    t = [f"## Item {n}", "", f"He plays {'White' if b0.turn else 'Black'}. His move: {b0.fullmove_number}{dots}{b0.san(u)} (labelled a {r['label']}; his score {score(r['sb'])} before it, "
         f"{score(r['sa'])} after it, in pawns)."]
    if r.get("prev"):
        t.append(f"The move just before it: {K.san_line(r['prev'][0], [r['prev'][1]])}")
    t += ["", f"The board before his move: {b0.fen()}", "", "```", str(b0), "```", "", f"The engine's best line after his move: {K.san_line(r['fen'], [r['uci'], *r['after']], 15)}", "",
          f"The engine's best line had he played its best move: {K.san_line(r['fen'], r['pv'], 14)}", ""]
    if o["role"] == "lost":
        x = chess.Move.from_uci(r["after"][0])
        t.append(f"The reply {b1.fullmove_number}{'.' if b1.turn else '...'}{b1.san(x)}, tried by the engine (scores from the opponent's side):")
        for what, b in (("after his move", b1), ("had he passed", V.null_board(r["fen"])), ("after the engine's best move for him", None)):
            if b is None:
                b = b0.copy(stack=False)
                b.push_uci(r["best"])
            s = kept.get(f"{b.fen()}|{x.uci()}|14")
            t.append(f"- {what}: " + ("not tried, or not a legal move there" if s is None else f"{score(s)}, with the line {K.san_line(b.fen(), s['pv'], 8)}"))
        t.append("")
    start = b1 if o["role"] == "lost" else b0
    won = [K.san_line(start.fen(), [(r["after"] if o["role"] == "lost" else r["pv"])[0], *(m for m in q if m not in ("mate", "more"))], 8)
           + (" (and mates)" if q[-1] == "mate" else " (and wins more)" if q[-1] == "more" else "") for q in o["branches"]]
    if won:
        t += ["Against the best answers to that first move, the engine's way to the piece: " + "; ".join(won), ""]
    t += [f'The sentence to judge: "{o["sentence"]}"', ""]
    return "\n".join(t)


def group(r: dict) -> str:
    return r["out"]["span"]


def pack(name: str, specs: list[str]) -> int:
    every = {json.loads(x)["key"] for p in K.DATA.glob("silent.*.jsonl") for x in open(p)}
    items = []
    for corpus, g, run, n in (s.split(":") for s in specs):
        rows = [r for r in said(run) if group(r) == g]
        c = sorted(fresh(rows, every), key=lambda r: K.order(name, r["key"], r["ply"]))
        got, games = [], set()
        for again in (False, True):
            for r in c:
                if len(got) < int(n) and (r["key"] not in games or again) and r not in got:
                    got.append(r)
                    games.add(r["key"])
        print(f"{corpus}, {g} ({run}): {len(rows)} said, {len(c)} fresh, {len(got)} drawn")
        items += [(corpus, g, r) for r in got]
    items.sort(key=lambda q: K.order("shuffle", name, q[2]["key"], q[2]["ply"]))
    # drawn first, shown after (the prompt's "Fresh items")
    with open(K.DRAWN / "CHAIN-1.txt", "a") as f:
        f.writelines(f"{r['key']}\t{r['ply']}\n" for _, _, r in items)
    kept = {}
    for p in K.DATA.glob("reads.*.jsonl"):
        for x in map(json.loads, open(p)):
            if "test" in x:
                kept[x["k"]] = x["test"]
    K.MARKS.mkdir(parents=True, exist_ok=True)
    key = []
    for p in range(-(-len(items) // BATCH)):
        out = []
        for i, (corpus, g, r) in enumerate(items[p * BATCH:(p + 1) * BATCH], p * BATCH + 1):
            out.append(block(i, r, kept))
            key.append([i, g, corpus, r["key"], r["ply"], r["label"], r["out"]["role"], r["out"]["kind"], r["out"]["sentence"], r["fen"]])
        (K.MARKS / f"{name}.p{p + 1}.md").write_text("\n".join(out))
    (K.MARKS / f"{name}.key.json").write_text(json.dumps(key))
    (K.SCRATCH / f"marks.{name}.set.txt").write_text("".join("\t".join(map(str, q[:5])) + "\n" for q in key))
    print(f"{name}: {len(items)} items in {-(-len(items) // BATCH)} packs")
    return 0


def votes(name: str) -> tuple[list, dict]:
    key, v = json.loads((K.MARKS / f"{name}.key.json").read_text()), defaultdict(list)
    for p in sorted(K.MARKS.glob(f"{name}.p*.m[12].tsv")) + sorted(K.MARKS.glob(f"{name}.tie.m3.tsv")):
        for s in p.read_text().splitlines():
            q = [x.strip() for x in s.split("\t")]
            if len(q) >= 6 and q[0].isdigit():
                v[int(q[0])].append({"true": q[1].lower() == "true", "said": q[1].lower(), "real": q[2].lower() == "yes", "on": q[3].lower(), "near": q[4].lower(),
                                     "simpler": q[5] if q[5].lower() not in ("no", "none", "-", "") else "", "note": q[6] if len(q) > 6 else ""})
    return key, v


def ties(name: str) -> int:
    key, v = votes(name)
    text = "\n".join(p.read_text() for p in sorted(K.MARKS.glob(f"{name}.p*.md")))
    blocks = {int(b.split()[2]): b for b in re.split(r"(?m)^(?=## Item \d+$)", text) if b.startswith("## Item")}
    short = [q[0] for q in key if len(v[q[0]]) < 2]
    split = [q[0] for q in key if len(v[q[0]]) >= 2 and (v[q[0]][0]["true"], v[q[0]][0]["real"]) != (v[q[0]][1]["true"], v[q[0]][1]["real"])]
    (K.MARKS / f"{name}.tie.md").write_text("\n".join(blocks[i] for i in split))
    print(f"{name}: {len(split)} splits {split}; items short of two marks: {short}")
    return 1 if short else 0


def count(name: str) -> int:
    key, v = votes(name)
    rows = []
    for i, g, corpus, k, ply, _, role, kind, text, fen in key:
        x = v[i]
        rows.append({"i": i, "g": g, "c": corpus, "k": k, "ply": ply, "role": role, "kind": kind, "text": text, "fen": fen, "marks": x,
                     "true": sum(a["true"] for a in x) * 2 > len(x), "real": sum(a["real"] for a in x) * 2 > len(x), "simpler": sum(bool(a["simpler"]) for a in x) * 2 > len(x)})
    out = [f"== CHAIN-1 {name}: two blind markers, a third on splits; bars: true {TRUE:.2f}, the real reason {REAL:.2f}",
           "group | true | of | share [Wilson 95 %] | the real reason | share | a simpler sentence would say it better"]

    def line(what, xs):
        n, k, m = len(xs), sum(x["true"] for x in xs), sum(x["real"] for x in xs)
        lo, hi = wilson(k, n)
        out.append(f"{what} | {k} | {n} | {k / n:.2f} [{lo:.2f}, {hi:.2f}]{'' if k / n >= TRUE else ' BELOW'} | {m} | {m / n:.2f}{'' if m / n >= REAL else ' BELOW'} | {sum(x['simpler'] for x in xs)}")
    for g in ("near", "chain"):
        for corpus in sorted({x["c"] for x in rows}):
            xs = [x for x in rows if x["g"] == g and x["c"] == corpus]
            if xs:
                line(f"{g}, {corpus}", xs)
        xs = [x for x in rows if x["g"] == g]
        if xs:
            line(f"{g}, all", xs)
    out.append("-- by kind")
    by = Counter((x["g"], x["role"], x["kind"]) for x in rows)
    for q, _ in by.most_common():
        line(" ".join(q), [x for x in rows if (x["g"], x["role"], x["kind"]) == q])
    out += ["", "-- not true, or not the real reason, or a simpler sentence asked for by two"]
    for x in rows:
        if not (x["true"] and x["real"]) or x["simpler"]:
            out.append(f"{x['i']}\t{x['g']}\t{x['role']}\t{x['kind']}\t{x['c']}\t{x['k']}\t{x['ply']}\t{x['text']}\t{x['fen']}\n" + "\n".join(
                f"    {a['said']} real:{'yes' if a['real'] else 'no'} on:{a['on']} near:{a['near']}{' simpler: ' + a['simpler'] if a['simpler'] else ''} - {a['note']}" for a in x["marks"]))
    (K.SCRATCH / f"marks.{name}.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit({"round": lambda: pack(a[1], a[2:]), "ties": lambda: ties(a[1]), "count": lambda: count(a[1])}[a[0]]())

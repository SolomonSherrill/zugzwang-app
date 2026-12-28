"""CONCEPTS-0 C1 and C5: the markers' items and tallies (EXPLANATIONS.md "CONCEPTS-0", Q, K). No engine.

    .venv/bin/python tools/concepts0/marks.py quiet <round>         # 30 half-A items of the quiet definition, and 6 that are not quiet
    .venv/bin/python tools/concepts0/marks.py quiet-tally <round>
    .venv/bin/python tools/concepts0/marks.py build <round> [parts]  # 30 per phase per corpus, half B, one per game
    .venv/bin/python tools/concepts0/marks.py split <round>          # the items the two markers split on, for a third
    .venv/bin/python tools/concepts0/marks.py tally <round>

The items a marker sees carry an id and never the corpus, the points lost, the shares or the model. Set aside first: his read's 20 (read.py) and every game
an earlier round used. Answers: review/scratch/concepts0/marks/r<round>.m<marker>.p<part>.tsv (id, true, reason, nearest, note).
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402
from tools.concepts0.l1 import board_text  # noqa: E402

DIR = C.SCRATCH / "marks"
WORK = C.DATA / "marks"
PHASES = ("opening", "middlegame", "endgame")
PER = 30


def san_line(fen: str, ucis: list[str]) -> str:
    b, out = chess.Board(fen), []
    for i, u in enumerate(ucis):
        m = chess.Move.from_uci(u)
        n = f"{b.fullmove_number}." if b.turn else (f"{b.fullmove_number}..." if i == 0 else "")
        out.append(n + b.san(m))
        b.push(m)
    return " ".join(out)


def after(fen: str, ucis: list[str]) -> chess.Board:
    b = chess.Board(fen)
    for u in ucis:
        b.push_uci(u)
    return b


def load(corpus: str) -> list[dict]:
    return [json.loads(x) for x in open(C.DATA / f"reasons_{corpus}.jsonl")]


def used_games(before: int) -> set[str]:
    out = set()
    for p in DIR.glob("r*.set.txt"):
        if int(p.name[1:].split(".")[0]) < before:
            out |= {line.split("\t")[1] for line in open(p)}
    return out


def read_games() -> set[str]:
    p = C.SCRATCH / "read.set.txt"
    return {line.split("\t")[1] for line in open(p)} if p.exists() else set()


def pairs_text(r: dict) -> str:
    b = chess.Board(r["fen"])
    who = "White" if b.turn else "Black"
    txt = [f"{who} to move. FEN: {r['fen']}", board_text(b), "",
           f"The better move's line (Stockfish 18, depth 14): {san_line(r['fen'], r['a'])}",
           f"The played move's line (Stockfish 18, depth 14): {san_line(r['fen'], r['b'])}", ""]
    for name, line in (("the better move's line", r["a"]), ("the played move's line", r["b"])):
        z = after(r["fen"], line)
        txt += [f"The board at the end of {name} (FEN {z.fen()}):", board_text(z), ""]
    return "\n".join(txt)


def claim_text(r: dict) -> str:
    c = r["r"]
    defs = {**{n: v[2] for n, v in D.NEW.items()}}
    if c["concept"] not in defs:
        from tools.eval0.concept_marks import DEFS
        defs |= DEFS
    d = defs.get(c["concept"], "")
    s = c["side"].capitalize()
    return (f"The claim: \"{c['claim']}\"\n"
            f"What is counted, for {s}: {c['concept']}" + (f" ({d})" if d else "") + ".\n"
            f"  before the move: {c['before'][0]:g} ({c['before'][1]})\n  at the end of the better move's line: {c['first'][0]:g} ({c['first'][1]})\n"
            f"  at the end of the played move's line: {c['second'][0]:g} ({c['second'][1]})\n")


def ends_still(fen: str, line: list[str]) -> bool:
    """No capture in the line's last two plies (round 1's planted items were cut in the middle of a trade)."""
    b, last = chess.Board(fen), -9
    for i, u in enumerate(line):
        last = i if b.is_capture(chess.Move.from_uci(u)) else last
        b.push_uci(u)
    return last < len(line) - 2


def quiet(rnd: int = 1) -> None:
    """Round rnd's 30 seeded half-A bp pairs that passed Q (15 per corpus) and 6 that a planted check of the markers needs: pairs whose played line wins or loses material."""
    rows = []
    for corpus in ("his", "lichess"):
        rs = [json.loads(x) for x in open(C.DATA / f"pairs_{corpus}.jsonl")]
        rs = [r for r in rs if r["half"] == 0 and r["kind"] == "bp" and r["y"] >= 0.05 and (corpus == "lichess" or r["his"])]
        old = {line.split("\t")[1] for q in range(1, rnd) for line in open(DIR / f"quiet{q}.set.txt")}
        rs = [r for r in rs if r["key"] not in old]
        rs.sort(key=lambda r: C.sha(f"concepts0-quiet:{r['key']}:{r['ply']}"))
        rows += [dict(r, loud=False, corpus=corpus) for r in rs[:15]]
    from tools.concepts0.pairs import balance
    loud = 0
    for x in open(C.DATA / "lichess_analysed.jsonl"):
        if not x.endswith("\n"):           # the analysis may still be writing
            break
        g = json.loads(x)
        if g.get("error") or g["half"] or loud >= 6 or C.digest("concepts0-loud:" + g["id"])[0] % 4:
            continue
        for i, m in enumerate(g["plies"][:-1]):
            b = chess.Board(m["fen_before"])
            line = [m["played_uci"], *g["plies"][i + 1]["pv_uci"].split()][:8]
            best = (m["pv_uci"] or "").split()[:8]
            if m["is_book"] or b.is_check() or len(line) < 8 or len(best) < 8 or b.is_capture(chess.Move.from_uci(line[0])) or best[0] == line[0]:
                continue
            if rnd > 1 and (g["id"] in old or not ends_still(b.fen(), line) or not ends_still(b.fen(), best)):
                continue
            if balance(after(b.fen(), line), b.turn) - balance(b, b.turn) <= -3 and balance(after(b.fen(), best), b.turn) == balance(b, b.turn):
                rows.append(dict(key=g["id"], ply=m["ply"], fen=m["fen_before"], a=best, b=line, loud=True, corpus="lichess"))
                loud += 1
                break
    rows.sort(key=lambda r: C.sha("concepts0-quiet-mix:" + r["key"]))
    WORK.mkdir(parents=True, exist_ok=True)
    DIR.mkdir(parents=True, exist_ok=True)
    txt = []
    for i, r in enumerate(rows, 1):
        r["id"] = f"Q{i:02d}"
        txt.append(f"### {r['id']}\n{pairs_text(r)}")
    (WORK / f"quiet{rnd}.key.json").write_text(json.dumps(rows))
    (WORK / f"quiet{rnd}.txt").write_text("\n".join(txt))
    (DIR / f"quiet{rnd}.set.txt").write_text("".join(f"{r['id']}\t{r['key']}\t{r['ply']}\n" for r in rows))
    print(f"quiet: {len(rows)} items, {loud} of them not quiet on purpose")


def quiet_tally(rnd: int = 1) -> None:
    key = {r["id"]: r for r in json.loads((WORK / f"quiet{rnd}.key.json").read_text())}
    ans = {t[0]: t[1:] for t in (x.rstrip("\n").split("\t") for x in open(DIR / f"quiet{rnd}.m1.tsv")) if t[0] in key}
    good = [i for i, r in key.items() if not r["loud"]]
    out = [f"CONCEPTS-0 the quiet definition, round {rnd}, a marker on {len(good)} half-A items: quiet {C.rate(sum(ans[i][0] == 'yes' for i in good), len(good))}; "
           f"planted not-quiet items caught {sum(ans[i][0] == 'no' for i, r in key.items() if r['loud'])}/{sum(r['loud'] for r in key.values())}"]
    out += [f"  {i} {key[i]['key']} ply {key[i]['ply']}{' (planted)' if key[i]['loud'] else ''}: {ans[i][0]}: {ans[i][1] if len(ans[i]) > 1 else ''}" for i in key if ans[i][0] != ("no" if key[i]["loud"] else "yes")]
    print("\n".join(out))
    (DIR / f"quiet{rnd}.out").write_text("\n".join(out) + "\n")


def build(rnd: int, parts: int = 6) -> None:
    skip = used_games(rnd) | read_games()
    got, short = [], []
    for corpus in ("his", "lichess"):
        rows = [r for r in load(corpus) if r["set"] == "M" and r["half"] == 1 and "concept" in r["r"] and r["key"] not in skip]
        rows.sort(key=lambda r: C.sha(f"concepts0-item:{rnd}:{r['key']}:{r['ply']}"))
        seen: set[str] = set()
        for ph in PHASES:
            k = 0
            for r in rows:
                if k < PER and r["phase"] == ph and r["key"] not in seen:
                    seen.add(r["key"])
                    got.append({**r, "corpus": corpus})
                    k += 1
            if k < PER:
                short.append(f"{corpus} {ph}: {k}")
    got.sort(key=lambda r: C.sha(f"concepts0-mix:{rnd}:{r['key']}"))
    WORK.mkdir(parents=True, exist_ok=True)
    DIR.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(got, 1):
        r["id"] = f"R{rnd}{i:03d}"
    (WORK / f"r{rnd}.key.json").write_text(json.dumps(got))
    (DIR / f"r{rnd}.set.txt").write_text("".join(f"{r['id']}\t{r['key']}\t{r['ply']}\t{r['corpus']}\t{r['phase']}\t{r['r']['concept']}\t{r['r']['claim']}\n" for r in got))
    for q in range(parts):
        (WORK / f"r{rnd}.part{q + 1}.txt").write_text("\n".join(f"### {r['id']}\n{pairs_text(r)}\n{claim_text(r)}" for r in got[q::parts]))
    print(f"round {rnd}: {len(got)} items in {parts} parts; short: {short or 'none'}; {len(skip)} games set aside")


def answers(rnd: int) -> tuple[dict, dict]:
    key = {r["id"]: r for r in json.loads((WORK / f"r{rnd}.key.json").read_text())}
    ans: dict[str, dict[str, list[str]]] = defaultdict(dict)
    for p in sorted(DIR.glob(f"r{rnd}.m*.tsv")):
        who = p.name.split(".")[1]
        for x in open(p):
            t = x.rstrip("\n").split("\t")
            if t[0] in key and len(t) >= 4:
                ans[t[0]][who] = [v.strip().lower() for v in t[1:4]] + [t[4] if len(t) > 4 else ""]
    return key, ans


def split(rnd: int) -> None:
    key, ans = answers(rnd)
    ids = [i for i in key if len({tuple(v == "yes" for v in ans[i][m][:3]) for m in ("m1", "m2")}) > 1]
    n = max(1, -(-len(ids) // 30))
    for q in range(n):
        (WORK / f"r{rnd}.split{q + 1}.txt").write_text("\n".join(f"### {i}\n{pairs_text(key[i])}\n{claim_text(key[i])}" for i in ids[q::n]))
    print(f"round {rnd}: {len(ids)} of {len(key)} split between the two markers, {n} parts")


def tally(rnd: int) -> None:
    key, ans = answers(rnd)
    res = {}
    for i in key:
        vs = list(ans[i].values())
        res[i] = [sum(v[q] == "yes" for v in vs) * 2 > len(vs) for q in range(3)]
    out = [f"CONCEPTS-0 markers, round {rnd}: {len(key)} items, two markers each, a third on splits ({sum(len(ans[i]) > 2 for i in key)}); bars: true 0.90, the real reason 0.80"]

    def row(name, ids):
        return f"  {name:28s} n {len(ids):3d}  true {C.rate(sum(res[i][0] for i in ids), len(ids))}  the real reason {C.rate(sum(res[i][1] for i in ids), len(ids))}  the nearest cause {C.rate(sum(res[i][2] for i in ids), len(ids))}"
    for corpus in ("his", "lichess"):
        for ph in PHASES:
            ids = [i for i, r in key.items() if r["corpus"] == corpus and r["phase"] == ph]
            t, q = (sum(res[i][k] for i in ids) / max(1, len(ids)) for k in (0, 1))
            out.append(row(f"{corpus}, {ph}", ids) + f"  {'PASS' if t >= 0.9 and q >= 0.8 else 'below'}")
        out.append(row(f"{corpus}, all", [i for i, r in key.items() if r["corpus"] == corpus]))
    out.append(row("all", list(key)))
    partly = Counter(v[1] for i in key for v in ans[i].values())
    out.append(f"  every marker's answer to the real reason: {dict(partly)}")
    m1 = [(ans[i]["m1"], ans[i]["m2"]) for i in key if {"m1", "m2"} <= set(ans[i])]
    for q, n in enumerate(("true", "reason", "nearest")):
        out.append(f"  the two markers agree on {n}: {C.rate(sum((a[q] == 'yes') == (b[q] == 'yes') for a, b in m1), len(m1))}")
    for title, f in (("concept", lambda r: r["r"]["concept"]), ("lead", lambda r: r["r"]["lead"]), ("route", lambda r: "right after" if r["r"]["immediate"] else "the moved piece"),
                     ("points lost", lambda r: "0.05-0.10" if r["y"] < 0.1 else "0.10-0.20" if r["y"] < 0.2 else "0.20-"),
                     ("captures", lambda r: "none on either line" if r["nocap"] else "an even trade")):
        by = defaultdict(list)
        for i, r in key.items():
            by[f(r)].append(i)
        out.append(f"by {title}:")
        out += [row(k, v) for k, v in sorted(by.items(), key=lambda kv: -len(kv[1]))]
    text = "\n".join(out)
    print(text)
    (DIR / f"r{rnd}.out").write_text(text + "\n")
    (DIR / f"r{rnd}.verdicts.tsv").write_text("".join(f"{i}\t{r['key']}\t{r['ply']}\t{r['corpus']}\t{r['phase']}\t{r['r']['concept']}\t" + "\t".join("yes" if v else "no" for v in res[i]) + "\t" + r["r"]["claim"] + "\t" + " | ".join(f"{m}: {'/'.join(v[:3])} {v[3]}" for m, v in ans[i].items()) + "\n" for i, r in key.items()))


if __name__ == "__main__":
    a = sys.argv[1:]
    {"quiet": quiet, "quiet-tally": quiet_tally, "build": build, "split": split, "tally": tally}[a[0]](*map(int, a[1:]))

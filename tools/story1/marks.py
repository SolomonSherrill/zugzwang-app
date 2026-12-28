"""STORY-1 E: the markers' packs on half B and their counts (U11, U12'). No engine.

    python tools/story1/marks.py aside            # his read's new games, set aside before the first round: .work/xp/STORY-1/aside.json
    python tools/story1/marks.py pack r1          # 30 of his and 30 from Lichess that get a character: marks/r1.p1.which.txt, r1.p1.true.txt ...
    python tools/story1/marks.py ties r1          # the third marker's pack (p9): what the two split on
    python tools/story1/marks.py count r1         # review/scratch/story1/marks.r1.out
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0.marks_story import sans  # noqa: E402
from tools.story1 import common as S  # noqa: E402
from tools.story1 import tell as T  # noqa: E402
from tools.story1 import words as W  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402

PACK, EACH, LEAST_OF = 30, 30, 3
ASIDE = S.DATA / "aside.json"
QS = (("true", "every clause true", "0.90"), ("kind", "describes the kind of game", "0.80"), ("decided", "says how it was decided", "0.80"), ("better", "preferred to STORY-0's story", "0.70"))
WANT = (("bit by bit", lambda r: "bit by bit" in r["text"]), ("back and forth", lambda r: "both ways" in r["kinds"] and "let go" not in r["kinds"]), ("king", lambda r: "king" in r["kinds"]),
        ("ending", lambda r: "ending" in r["kinds"] and "pawn" not in r["kinds"]), ("pawn", lambda r: "pawn" in r["kinds"]))


def fresh() -> list[dict]:
    """Half B's games told with a character, none of whose moves was seen."""
    K = S.kinds()
    R = [{**r, "ways": K[r["corpus"], r["key"]]["ways"]} for r in T.read_all() if r["half"] == "B" and r["kinds"] and r["n"] >= 40]
    return S.fresh(R, {r["key"]: set(r["moves"]) for r in R})


def aside() -> None:
    got: dict = {}
    for name, f in WANT:
        C = sorted((r for r in fresh() if r["corpus"] == "his" and f(r) and r["key"] not in {k for v in got.values() for k in v}), key=lambda r: str(r["played_at"]), reverse=True)
        got[name] = [r["key"] for r in C[:2]]
    ASIDE.write_text(json.dumps(got, indent=1))
    S.draw([(k, -1) for v in got.values() for k in v])
    print(got)


def pack(name: str) -> None:
    F, rows = fresh(), []
    for corpus in ("his", "lichess"):
        C = sorted((r for r in F if r["corpus"] == corpus), key=lambda r: S.sha(name, r["key"]))
        print(corpus, len(C), "fresh by leading character:", dict(Counter(r["kinds"][0] for r in C)))
        got: list = []
        for k in (*ST.BASE, "both ways", "king", "ending", "pawn"):
            have = {r["key"] for r in got}
            got += [r for r in C if k in r["kinds"] and r["key"] not in have][: max(0, LEAST_OF - sum(k in r["kinds"] for r in got))]
        have = {r["key"] for r in got}
        rows += got + [r for r in C if r["key"] not in have][: (EACH if corpus == "his" else 2 * EACH - len(rows)) - len(got)]          # his fresh games run out: Lichess fills the round
    rows.sort(key=lambda r: S.sha("order", name, r["key"]))
    G = S.games([(r["corpus"], r["key"]) for r in rows])
    out, key = defaultdict(list), []
    for i, r in enumerate(rows, 1):
        g, p = G[r["corpus"], r["key"]], 1 + (i - 1) // PACK
        head = W.game_text(i, g).replace("\n", f"\nThe reader ('you') played {g.you.capitalize()}. ", 1)
        first = int(S.sha("ab", name, r["key"])[0], 16) & 1
        if r["old"]:
            a, b = (r["text"], r["old"]) if first else (r["old"], r["text"])
            out[p, "which"].append(f"{head}\nTEXT A: {a}\nTEXT B: {b}\n")
        t, by = [head], {m.ply: m for m in g.plies}
        for q in r["moves"]:
            m, nxt = by[q], by.get(q + 1)
            t.append(f"At {ST.numbered(ST.chess.Board(m.fen_before), ST.chess.Move.from_uci(m.played_uci))}: position before it {m.fen_before}\n   the engine's best line there: {sans(m.fen_before, (m.pv_uci or '').split())}\n"
                     f"   the engine's best line after it: {sans(nxt.fen_before, (nxt.pv_uci or '').split()) if nxt else '(the game ended)'}")
        t.append(f"STORY: {r['text']}\nIts clauses:")
        t += [f"  ({chr(97 + j)}) {c[0].lstrip(',;: ')}" for j, c in enumerate(r["clauses"])]
        out[p, "true"].append("\n".join(t) + "\n")
        key.append({"i": i, "pack": p, "story": None if not r["old"] else "A" if first else "B", **{k: r[k] for k in ("corpus", "key", "kinds", "text", "old", "clauses", "moves", "silent", "words")}})
    for (p, what), v in out.items():
        (S.MARKS / f"{name}.p{p}.{what}.txt").write_text("\n".join(v))
    (S.MARKS / f"{name}.key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    (S.SCRATCH / f"marks.{name}.set.txt").write_text("".join(f"{k['i']}\t{k['corpus']}\t{k['key']}\t{','.join(map(str, k['moves']))}\n" for k in key))
    S.draw([(k["key"], q) for k in key for q in k["moves"] or [0]])
    print(name, len(key), "stories; with STORY-0's beside", sum(bool(k["old"]) for k in key), "; characters", dict(Counter(x for k in key for x in k["kinds"])), {k: len(v) for k, v in out.items()})


def read(name: str) -> dict:
    out: dict = defaultdict(lambda: defaultdict(dict))
    for f in sorted(S.MARKS.glob(f"{name}.m*.p*.which.txt")):
        for line in f.read_text().splitlines():
            if m := re.match(r"\s*(\d+)\s*[:|]\s*(A|B|neither)\b\s*\|?\s*(.*)", line, re.I):
                out[int(m[1])][f.name.split(".")[1]].update(which=m[2].upper() if len(m[2]) == 1 else "neither", why=m[3])
    for f in sorted(S.MARKS.glob(f"{name}.m*.p*.true.txt")):
        for line in f.read_text().splitlines():
            if m := re.match(r"\s*(\d+)\s*[:|]\s*false\s*:\s*([a-p, ]*|none)\s*\|\s*kind\s*:\s*(yes|partly|no)\s*\|\s*decided\s*:\s*(yes|partly|no)\s*\|?\s*(.*)", line, re.I):
                out[int(m[1])][f.name.split(".")[1]].update(false=[] if m[2].strip().lower() in ("none", "") else re.findall(r"[a-p]", m[2]), kind=m[3].lower(), decided=m[4].lower(), note=m[5])
    return out


def votes(k: dict, m: dict) -> dict:
    return {"true": [not x["false"] for x in m.values() if "false" in x], "kind": [x["kind"] == "yes" for x in m.values() if "kind" in x],
            "decided": [x["decided"] == "yes" for x in m.values() if "decided" in x], "better": [x["which"] == k["story"] for x in m.values() if "which" in x] if k["story"] else []}


def ties(name: str) -> None:
    key, A = json.loads((S.MARKS / f"{name}.key.json").read_text()), read(name)
    two = {k["i"]: votes(k, {w: x for w, x in A[k["i"]].items() if w in ("m1", "m2")}) for k in key}
    split = {"which": [i for i, v in two.items() if len(set(v["better"])) > 1], "true": [i for i, v in two.items() if any(len(set(v[q])) > 1 for q in ("true", "kind", "decided"))]}
    for what, items in split.items():
        parts = {}
        for p in sorted({k["pack"] for k in key}):
            for chunk in re.split(r"(?m)^(?=### GAME \d+$)", (S.MARKS / f"{name}.p{p}.{what}.txt").read_text()):
                if m := re.match(r"### GAME (\d+)", chunk):
                    parts[int(m[1])] = chunk
        (S.MARKS / f"{name}.p9.{what}.txt").write_text("".join(parts[i] for i in items))
        print(name, what, len(items), "split:", items)


def count(name: str) -> None:
    key, A = json.loads((S.MARKS / f"{name}.key.json").read_text()), read(name)
    main = lambda i: {w: x for w, x in A[i].items() if w in ("m1", "m2", "m3")}                     # noqa: E731
    L = [f"STORY-1 E, {name}: {len(key)} stories of half B with a character, two markers each and a third on splits"]
    bad = [k["i"] for k in key if sum("false" in x for x in main(k["i"]).values()) < 2 or k["story"] and sum("which" in x for x in main(k["i"]).values()) < 2]
    if bad:
        L.append(f"NOT ANSWERED TWICE: {bad}")
    res = {k["i"]: {q: (2 * sum(v) > len(v)) if v else None for q, v in votes(k, main(k["i"])).items()} for k in key}

    def line(rows, q):
        x = [res[k["i"]][q] for k in rows if res[k["i"]][q] is not None]
        return S.rate(sum(x), len(x)) if x else "none"
    for q, text, bar in QS:
        L.append(f"{text + ' (bar ' + bar + ')':<48}" + "  ".join(f"{c}: {line([k for k in key if c == 'all' or k['corpus'] == c], q)}" for c in ("all", "his", "lichess")))
    n = sum(len(k["clauses"]) for k in key)
    wrong = sum(1 for k in key for j in range(len(k["clauses"])) if sum(chr(97 + j) in x.get("false", []) for x in main(k["i"]).values()) >= 2)
    L.append(f"clauses two markers called false: {wrong} of {n}")
    for w in sorted({w for m in A.values() for w in m} - {"m1", "m2", "m3"}):
        r = [votes(k, {w: A[k["i"]][w]}) for k in key if w in A[k["i"]]]
        L.append(f"the marker without the earlier findings ({w}, {len(r)} stories): " + ", ".join(f"{q} {sum(x[q][0] for x in r if x[q])}/{sum(bool(x[q]) for x in r)}" for q, _t, _b in QS))
    L += ["", f"{'character':<12}{'stories':>8}  " + "".join(f"{q:<26}" for q, _t, _b in QS)]
    for c in (*ST.BASE, "both ways", "king", "ending", "pawn"):
        g = [k for k in key if c in k["kinds"]]
        if g:
            L.append(f"{c:<12}{len(g):>8}  " + "".join(f"{line(g, q):<26}" for q, _t, _b in QS))
    L += ["", "every story that missed a question, with the markers' words"]
    for k in key:
        r = res[k["i"]]
        if False in r.values():
            L += [f"{k['i']} [{', '.join(k['kinds'])}] {k['corpus']} {k['key']}: missed {', '.join(q for q in r if r[q] is False)}", f"   new: {k['text']}", f"   old: {k['old']}"]
            for w, x in A[k["i"]].items():
                fl = "; ".join(f"({c}) {k['clauses'][ord(c) - 97][0].lstrip(',;: ')}" for c in x.get("false", []) if ord(c) - 97 < len(k["clauses"]))
                L.append(f"   {w}: {'-' if 'which' not in x else 'new' if x['which'] == k['story'] else 'old' if x['which'] != 'neither' else 'neither'} ({x.get('why', '')}); kind {x.get('kind')}, decided {x.get('decided')}; false: {fl or 'none'}; {x.get('note', '')}")
    (S.SCRATCH / f"marks.{name}.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    aside() if sys.argv[1] == "aside" else {"pack": pack, "ties": ties, "count": count}[sys.argv[1]](sys.argv[2])

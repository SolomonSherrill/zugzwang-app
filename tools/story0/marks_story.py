"""STORY-0 E: the markers' packs on half B and their counts (T11, T12). No engine.

    python tools/story0/marks_story.py pack r1             # 30 of his and 30 from Lichess: .work/xp/STORY-0/marks/r1.p1.which.txt, r1.p1.true.txt ...
    python tools/story0/marks_story.py ties r1             # the third marker's pack: what the two split on
    python tools/story0/marks_story.py count r1            # review/scratch/story0/marks.r1.out
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0 import common as S  # noqa: E402
from tools.story0 import marks_moments as M  # noqa: E402
from tools.story0 import picks as P  # noqa: E402
from tools.story0 import tell as T  # noqa: E402

import chess  # noqa: E402

PACK = 30


def sans(fen: str, ucis, n: int = 10) -> str:
    b, out = chess.Board(fen), []
    for u in list(ucis)[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append((f"{b.fullmove_number}." if b.turn else f"{b.fullmove_number}..." if not out else "") + b.san(m))
        b.push(m)
    return " ".join(out) or "(not stored)"


def his_game(key: str) -> S.Game:
    global _RUNS
    if not _RUNS:
        _RUNS.update({(f"friends:{x[2]}" if x[3] == "friends" else str(x[2])): x for x in S.runs()})
    return S.his(_RUNS[key])


_RUNS: dict = {}


def fresh_stories(half: str = "B", keep: set = frozenset()) -> list[dict]:
    games = {(r["corpus"], r["key"]): r for r in M.games()}
    old, mine = S.drawn({k for _c, k in games}), S.mine()
    out = []
    for r in T.read_all():
        g = games[r["corpus"], r["key"]]
        if r["half"] != half or g["error"] or r["kind"] == P.KINDS[0] or r["key"] in mine and r["key"] not in keep:
            continue
        seen = {i for w in g["ways"].values() for i in w} | set(r["moves"])
        if seen & old.get(r["key"], set()) and r["key"] not in keep:
            continue
        out.append({**r, "headline": " ".join(g["headline"]), "seen": sorted(seen)})
    return out


def pack(name: str) -> None:
    F = fresh_stories()
    rows = []
    for corpus in ("his", "lichess"):
        C = [r for r in F if r["corpus"] == corpus]
        print(corpus, "fresh by kind:", dict(Counter(r["kind"] for r in C)))
        got = []
        for k in P.KINDS[1:]:
            got += sorted((r for r in C if r["kind"] == k), key=lambda r: S.sha(name, r["key"]))[:3]
        have = {r["key"] for r in got}
        got += sorted((r for r in C if r["key"] not in have), key=lambda r: S.sha(name, r["key"]))[: 30 - len(got)]
        rows += got
    rows.sort(key=lambda r: S.sha("order", name, r["key"]))
    li = {r["key"] for r in rows if r["corpus"] == "lichess"}
    G = {g.key: g for g in S.lichess() if g.key in li}
    key = []
    out: dict = defaultdict(list)
    for i, r in enumerate(rows, 1):
        g = his_game(r["key"]) if r["corpus"] == "his" else G[r["key"]]
        p = 1 + (i - 1) // PACK
        story_first = int(S.sha("ab", name, r["key"])[0], 16) & 1
        a, b = (r["text"], r["headline"]) if story_first else (r["headline"], r["text"])
        head = f"### {i}\nThe reader ('you') played {g.you.capitalize()}. Result: {g.result}. {M.how(g)}\n{M.moves_text(g)}\n"
        out[p, "which"].append(f"{head}\nTEXT A: {a}\nTEXT B: {b}\n")
        t = [head]
        by = {m.ply: m for m in g.plies}
        for q in r["moves"]:
            m = by[q]
            nxt = by.get(q + 1)
            t.append(f"At {r['cards'][str(q)]['move']}: position before it {m.fen_before}\n   the engine's best line there: {sans(m.fen_before, (m.pv_uci or '').split())}\n"
                     f"   the engine's best line after {r['cards'][str(q)]['move']}: {sans(nxt.fen_before, (nxt.pv_uci or '').split()) if nxt else '(the game ended)'}")
        t.append(f"STORY: {r['text']}\nIts clauses:")
        t += [f"  ({chr(97 + j)}) {c[0].lstrip(',; ')}" for j, c in enumerate(r["clauses"])]
        out[p, "true"].append("\n".join(t) + "\n")
        key.append({"i": i, "pack": p, "story": "A" if story_first else "B", **{k: r[k] for k in ("corpus", "key", "kind", "text", "headline", "clauses", "moves", "silent", "cards", "words")}})
    for (p, what), v in out.items():
        (S.MARKS / f"{name}.p{p}.{what}.txt").write_text("\n".join(v))
    (S.MARKS / f"{name}.key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    (S.SCRATCH / f"marks.{name}.set.txt").write_text("".join(f"{k['i']}\t{k['corpus']}\t{k['key']}\t{','.join(map(str, k['moves']))}\n" for k in key))
    S.draw([(r["key"], q) for r in rows for q in r["seen"] or [0]])
    print(name, len(key), "stories; kinds", dict(Counter(k["kind"] for k in key)), "packs", len(out) // 2, "clauses", sum(len(k["clauses"]) for k in key))


def read(name: str) -> dict[int, dict[str, dict]]:
    """item -> marker -> {which, false, decided, note}: from <name>.<marker>.p<k>.which.txt and .true.txt"""
    out: dict = defaultdict(lambda: defaultdict(dict))
    for f in sorted(S.MARKS.glob(f"{name}.m*.p*.which.txt")):
        who = f.name.split(".")[1]
        for line in f.read_text().splitlines():
            if m := re.match(r"\s*(\d+)\s*[:|]\s*(A|B|neither)\b\s*\|?\s*(.*)", line, re.I):
                out[int(m[1])][who].update(which=m[2].upper() if len(m[2]) == 1 else "neither", why=m[3])
    for f in sorted(S.MARKS.glob(f"{name}.m*.p*.true.txt")):
        who = f.name.split(".")[1]
        for line in f.read_text().splitlines():
            if m := re.match(r"\s*(\d+)\s*[:|]\s*false\s*:\s*([a-l, ]*|none)\s*\|\s*decided\s*:\s*(yes|partly|no)\s*\|?\s*(.*)", line, re.I):
                out[int(m[1])][who].update(false=[] if m[2].strip().lower() in ("none", "") else re.findall(r"[a-l]", m[2]), decided=m[3].lower(), note=m[4])
    return out


def votes(k: dict, m: dict) -> dict:
    """Each question's answers by marker: True counts for the story."""
    return {"true": [not x["false"] for x in m.values() if "false" in x], "decided": [x["decided"] == "yes" for x in m.values() if "decided" in x],
            "better": [x["which"] == k["story"] for x in m.values() if "which" in x]}


def main_two(m: dict) -> dict:
    return {w: x for w, x in m.items() if w in ("m1", "m2", "m3")}


def ties(name: str) -> list[int]:
    key = json.loads((S.MARKS / f"{name}.key.json").read_text())
    A = read(name)
    split = [k["i"] for k in key if any(len(set(v)) > 1 for v in votes(k, {w: x for w, x in A[k["i"]].items() if w in ("m1", "m2")}).values())]
    for what in ("which", "true"):
        parts = {}
        for p in sorted({k["pack"] for k in key}):
            for chunk in re.split(r"(?m)^(?=### \d+$)", (S.MARKS / f"{name}.p{p}.{what}.txt").read_text()):
                if m := re.match(r"### (\d+)", chunk):
                    parts[int(m[1])] = chunk
        (S.MARKS / f"{name}.p9.{what}.txt").write_text("".join(parts[i] for i in split))
    print(name, len(split), "stories split:", split)
    return split


def count(name: str) -> None:
    key = json.loads((S.MARKS / f"{name}.key.json").read_text())
    A = read(name)
    maj = lambda v: sum(v) * 2 > len(v)                     # noqa: E731
    L = [f"STORY-0 E, {name}: {len(key)} stories of half B, two markers each and a third on splits"]
    bad = [k["i"] for k in key if len([w for w in main_two(A[k["i"]]).values() if "false" in w and "which" in w]) < 2]
    if bad:
        L.append(f"NOT ANSWERED TWICE: {bad}")
    res = {}
    for k in key:
        v = votes(k, main_two(A[k["i"]]))
        res[k["i"]] = {q: bool(x) and maj(x) for q, x in v.items()}
    for q, text, bar in (("true", "every clause true", "0.90"), ("decided", "says what decided the game", "0.80"), ("better", "preferred to today's headline", "0.70")):
        L.append(f"{text + ' (bar ' + bar + ')':<48}" + "  ".join(f"{c}: {S.rate(sum(res[k['i']][q] for k in key if c == 'all' or k['corpus'] == c), sum(1 for k in key if c == 'all' or k['corpus'] == c))}"
                                                                        for c in ("all", "his", "lichess")))
    extra = sorted({w for m in A.values() for w in m} - {"m1", "m2", "m3"})
    for w in extra:
        r = [votes(k, {w: A[k["i"]][w]}) for k in key if w in A[k["i"]]]
        n = [k for k in key if w in A[k["i"]]]
        L.append(f"the marker without the earlier findings ({w}, {len(n)} stories): " + ", ".join(f"{q} {sum(x[q][0] for x in r if x[q])}/{sum(bool(x[q]) for x in r)} (the two or three: {sum(res[k['i']][q] for k in n)}/{len(n)})" for q in ("true", "decided", "better")))
    named = [k for k in key if k["moves"]]
    L.append(f"stories where a decisive move has no reason to give: {sum(bool(k['silent']) for k in key)} of {len(named)} that name a move ({len(key)} in all)")
    for flag, text in ((True, "with a move without a reason"), (False, "every named move with its reason")):
        g = [k for k in named if bool(k["silent"]) == flag]
        L.append(f"  {text}: " + ", ".join(f"{q} {sum(res[k['i']][q] for k in g)}/{len(g)}" for q in ("true", "decided", "better")))
    g = [k for k in key if not k["moves"]]
    L.append("  no move named: " + ", ".join(f"{q} {sum(res[k['i']][q] for k in g)}/{len(g)}" for q in ("true", "decided", "better")))
    L += ["", f"{'kind':<26}{'stories':>8}{'true':>6}{'decided':>9}{'better':>8}"]
    for kd in P.KINDS:
        g = [k for k in key if k["kind"] == kd]
        if g:
            L.append(f"{kd:<26}{len(g):>8}" + "".join(f"{sum(res[k['i']][q] for k in g):>{w}}" for q, w in (("true", 6), ("decided", 9), ("better", 8))))
    L += ["", "every story that missed a question, with the markers' words"]
    for k in key:
        r = res[k["i"]]
        if not all(r.values()):
            L.append(f"{k['i']} [{k['kind']}] {k['corpus']} {k['key']}: missed {', '.join(q for q in r if not r[q])}")
            L.append(f"   story:    {k['text']}")
            L.append(f"   headline: {k['headline']}")
            for w, x in A[k["i"]].items():
                fl = "; ".join(f"({c}) {k['clauses'][ord(c) - 97][0].lstrip(',; ')}" for c in x.get("false", []) if ord(c) - 97 < len(k["clauses"]))
                L.append(f"   {w}: {'story' if x.get('which') == k['story'] else 'headline' if x.get('which') in ('A', 'B') else 'neither'} ({x.get('why', '')}); decided {x.get('decided')}; false: {fl or 'none'}; {x.get('note', '')}")
    (S.SCRATCH / f"marks.{name}.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"pack": pack, "ties": ties, "count": count}[sys.argv[1]](sys.argv[2])

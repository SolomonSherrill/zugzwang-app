"""STORY-0 D: the stories of a set of games, each deciding move's card made as the app makes it (compose, explain_brilliant, SHIP-2's texts of what a move allowed). No engine.

    python tools/story0/tell.py all            # every game of both corpora: .work/xp/STORY-0/stories.jsonl and review/scratch/story0/stories.out
    python tools/story0/tell.py sample A 30    # a seeded sample to read
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0 import common as S  # noqa: E402

from zugzwang.core import explain_brilliant as EB  # noqa: E402
from zugzwang.core import story as ST  # noqa: E402
from zugzwang.core.compose import explain_ply_full  # noqa: E402
from zugzwang.core.explain import stored_ply_row  # noqa: E402

OUT = S.DATA / "stories.jsonl"


@lru_cache(1)
def allowed() -> dict:
    """SHIP-2's texts of what his bad moves allowed (half B): (game, half-move) -> (the text, in the card's place)."""
    out = {}
    for p in ("c8.0", "c8.1"):
        for x in open(S.XP / "SHIP-2" / f"{p}.jsonl"):
            r = json.loads(x)
            if r["sentence"] or r["line"]:
                out[r["key"], r["ply"]] = (r["sentence"], bool(r["instead"]), r["line"])
    return out


def cards(g: S.Game, plies) -> dict[int, dict]:
    """{ply: {text, source}} as Review shows it: the card's sentence, or what the move allowed where that takes its place or speaks alone."""
    rows = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci or "", "lines": m.lines or [], "hard_only_move": m.hard_only_move} for m in g.plies}
    by = {m.ply: m for m in g.plies}
    out = {}
    for i in plies:
        full = explain_ply_full(rows, i, g.you, final_lines=g.final_lines)
        source, text = full.shown_claims[0] if full.shown_claims else (None, None)
        shine = EB.of(by, i, g.final_lines, g.you)
        if shine is not None and (shine.kind == "M" or not text):
            source, text = "brilliant", shine.text
        a = allowed().get((g.key, i)) if g.corpus == "his" and g.half == "B" else None
        if a and a[0] and (a[1] or not text):
            source, text = "allowed", a[0]
        elif a and a[2] and not text:
            source, text = "allowed line", a[2]
        out[i] = {"text": text and str(text), "source": source}
    return out


def tell(g: S.Game) -> dict | None:
    v = ST.View(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination)
    picks = ST.deciding(v)
    c = cards(g, picks)
    s = ST.story(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination, you=g.you, cards={i: x["text"] for i, x in c.items()})
    if s is None:
        return None
    return {"corpus": g.corpus, "key": g.key, "half": g.half, "you": g.you, "result": g.result, "termination": g.termination, "played_at": g.played_at, "n": v.n, "picks": picks,
            "text": s.text, "sentences": list(s.sentences), "clauses": [[x.text, x.field, x.ply] for x in s.clauses], "moves": list(s.moves), "silent": list(s.silent),
            "words": ST.words(s), "cards": {str(i): {**x, "label": g.plies[i].classification, "loss": round(v.loss(i), 4), "whose": "his" if v.mover(i) == g.you else "opponent",
                                                    "fitted": bool(ST.reason(x["text"], v, i, g.you)), "move": v.label(i)} for i, x in c.items()}}


def _his(row):
    g = S.his(row)
    return tell(g) if g and g.plies else None


def read_all() -> list[dict]:
    return [json.loads(x) for x in open(OUT)]


def main_all() -> None:
    with ProcessPoolExecutor(5) as ex:
        out = [r for r in ex.map(_his, S.runs(), chunksize=16) if r] + [r for r in ex.map(tell, S.lichess(), chunksize=4) if r]
    kinds = {(r["corpus"], r["key"]): r["kind"] for r in map(json.loads, open(S.DATA / "games.jsonl"))}
    for r in out:
        r["kind"] = kinds[r["corpus"], r["key"]]
    with open(OUT, "w") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    L = ["STORY-0 D: the stories"]
    for corpus in ("his", "lichess"):
        G = [(k, kd) for (c, k), kd in kinds.items() if c == corpus]
        told = {r["key"] for r in out if r["corpus"] == corpus}
        L.append(f"{corpus}: games told {S.rate(sum(k in told for k, _ in G), len(G))}; by kind " + ", ".join(f"{kd} {sum(k in told for k, x in G if x == kd)}/{sum(x == kd for _, x in G)}" for kd in dict.fromkeys(x for _, x in G)))
    for corpus in ("his", "lichess"):
        R = [r for r in out if r["corpus"] == corpus]
        m = [(r, i) for r in R for i in r["moves"]]
        L.append(f"{corpus}: {len(R)} games with a story; naming a move {sum(bool(r['moves']) for r in R)}; words, longest {max(r['words'] for r in R)}, median {sorted(r['words'] for r in R)[len(R) // 2]}; "
                 f"sentences {dict(sorted(Counter(len(r['sentences']) for r in R).items()))}")
        no = [(r, i) for r, i in m if i in r["silent"]]
        L.append(f"  moves named {len(m)}, without a reason {S.rate(len(no), len(m))}; stories where a named move has none {S.rate(sum(bool(r['silent']) for r in R), sum(bool(r['moves']) for r in R))}")
        L.append("  why none: " + str(dict(Counter("the card is silent" if not r["cards"][str(i)]["text"] else "only a pawn" if "pawn" in r["cards"][str(i)]["text"] and not ST._PIECE.search(r["cards"][str(i)]["text"]) else "no form for the card's sentence" for r, i in no))))
    (S.SCRATCH / "stories.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    odd = Counter(re.sub(r"\b[a-h][1-8]\b|\d+\.+\S+|\b(?:O-O(?:-O)?|[KQRBN][\w+#=]+|[a-h]x\S+)", "_", x["text"]) for r in out for i, x in r["cards"].items() if x["text"] and not x["fitted"])
    print("sentences with no form (or only a pawn):")
    for t, k in odd.most_common(25):
        print("  ", k, t)


def sample(half: str, n: int, corpus: str = "his") -> None:
    R = sorted((r for r in read_all() if r["half"] == half and r["corpus"] == corpus), key=lambda r: S.sha("read", r["key"]))
    per = Counter()
    skip = int(sys.argv[sys.argv.index("--skip") + 1]) if "--skip" in sys.argv else 0
    for r in R[skip:]:
        if per[r["kind"]] < max(1, n // 10):
            per[r["kind"]] += 1
            print(f"[{r['kind']}] {r['key']} you {r['you']} {r['result']} ({r['words']} words)\n   {r['text']}")
            for i in r["moves"]:
                x = r["cards"][str(i)]
                print(f"      {x['move']} {x['label']} {x['loss']} [{x['source']}] {x['text']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main_all() if a[0] == "all" else sample(a[1], int(a[2]))

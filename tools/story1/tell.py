"""STORY-1 D: every game told both ways, STORY-0's story and this run's, each move's card made as the app makes it (tools/story0/tell.py's). No engine.

    python tools/story1/tell.py all              # .work/xp/STORY-1/told.jsonl and review/scratch/story1/told.out
    python tools/story1/tell.py sample A 30      # a seeded sample to read; --kind "one side", --corpus lichess, --skip N
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story0 import tell as T0  # noqa: E402
from tools.story1 import common as S  # noqa: E402

from zugzwang.core import story as ST  # noqa: E402

OUT = S.DATA / "told.jsonl"


def tell(g: S.Game) -> dict | None:
    kw = {"game_plies": g.game_plies, "result": g.result, "termination": g.termination}
    c = T0.cards(g, ST.named(g.plies, **kw))
    texts = {i: x["text"] for i, x in c.items()}
    old = ST.story(g.plies, **kw, you=g.you, cards=texts)
    new, kinds = ST.telling(g.plies, **kw, you=g.you, cards=texts, clocks=g.clocks)
    v = ST.View(g.plies, **kw)
    if not v.complete:
        return None
    base = next((k for k in ST.BASE if k in ST.kinds(ST.Shape(v, g.clocks))), None)
    return {"base": base, "corpus": g.corpus, "key": g.key, "half": g.half, "you": g.you, "result": g.result, "termination": g.termination, "played_at": g.played_at, "n": v.n, "old": old and old.text,
            "old_moves": list(old.moves) if old else [], "text": new and new.text, "kinds": list(kinds), "sentences": list(new.sentences) if new else [],
            "clauses": [[x.text, x.field, x.ply] for x in new.clauses] if new else [], "moves": list(new.moves) if new else [], "silent": list(new.silent) if new else [], "words": ST.words(new) if new else 0,
            "cards": {str(i): {**x, "label": g.plies[i].classification, "loss": round(v.loss(i), 4), "move": v.label(i)} for i, x in c.items()}}


def _his(row):
    g = S.his(row)
    return tell(g) if g and g.plies else None


def read_all() -> list[dict]:
    return [json.loads(x) for x in open(OUT)]


def main_all() -> None:
    with ProcessPoolExecutor(5) as ex:
        out = [r for r in ex.map(_his, S.runs(), chunksize=16) if r] + [r for r in ex.map(tell, S.lichess(), chunksize=4) if r]
    K = S.kinds()
    for r in out:
        r["kind"] = K[r["corpus"], r["key"]]["kind"]
    with open(OUT, "w") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    L = ["STORY-1 D: the stories"]
    for corpus in ("his", "lichess"):
        R = [r for r in out if r["corpus"] == corpus]
        ch = [r for r in R if r["kinds"]]
        L.append(f"{corpus}: {len(R)} games; with a character {S.rate(len(ch), len(R))}; STORY-0's text and no character {sum(bool(r['text']) and not r['kinds'] for r in R)}; silent {sum(not r['text'] for r in R)}")
        L.append(f"  STORY-0 was silent on {sum(not r['old'] for r in R)}; of those now told {sum(not r['old'] and bool(r['text']) for r in R)}; by STORY-0's kind: "
                 + ", ".join(f"{k} {v}" for k, v in Counter(r["kind"] for r in R if not r["old"] and r["text"]).most_common()) + "; still silent: " + ", ".join(f"{k} {v}" for k, v in Counter(r["kind"] for r in R if not r["text"]).most_common()))
        L.append("  characters said: " + ", ".join(f"{k} {v}" for k, v in Counter(k for r in ch for k in r["kinds"]).most_common()) + "; leading: " + ", ".join(f"{k} {v}" for k, v in Counter(r["kinds"][0] for r in ch).most_common()))
        L.append(f"  words, longest {max(r['words'] for r in ch)}, median {sorted(r['words'] for r in ch)[len(ch) // 2]}; sentences {dict(sorted(Counter(len(r['sentences']) for r in ch).items()))}")
        L.append("  a character held and its moves could not be told: " + ", ".join(f"{k} {v}" for k, v in Counter(r["base"] for r in R if r["base"] and not r["kinds"]).most_common()) + f"; no character held: {sum(not r['base'] for r in R)}")
        op = Counter(" ".join(re.sub(r"\d+\.+\S+|\d+", "_", r["text"]).split()[:4]) for r in ch)
        L.append("  openings: " + "; ".join(f"{k!r} {v}" for k, v in op.most_common(12)))
    (S.SCRATCH / "told.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


def some(names: list[str]) -> None:
    """The named rounds' games told again, into .work/xp/STORY-1/some.json: a quick look at a change of words."""
    want = [(k["corpus"], k["key"]) for n in names for k in json.loads((S.MARKS / f"{n}.key.json").read_text())]
    out = [tell(g) for g in S.games(want).values()]
    (S.DATA / "some.json").write_text(json.dumps([r for r in out if r]))
    print(len(out), "games")


def sample(half: str, n: int) -> None:
    arg = lambda k, d=None: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d          # noqa: E731
    R = sorted((r for r in read_all() if r["half"] == half and r["corpus"] == arg("--corpus", "his") and r["kinds"] and (not arg("--has") or arg("--has") in r["text"]) and (not arg("--kind") or arg("--kind") in r["kinds"])), key=lambda r: S.sha("read", r["key"]))
    k = int(arg("--skip", 0))
    per: Counter = Counter()
    for r in R[k:]:
        if sum(per.values()) < n and (arg("--kind") or arg("--has") or per[tuple(r["kinds"])] < max(1, n // 12)):
            per[tuple(r["kinds"])] += 1
            print(f"[{', '.join(r['kinds'])}] {r['key']} you {r['you']} {r['result']} {r['termination']} ({r['words']} words)\n   NEW {r['text']}\n   OLD {r['old']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main_all() if a[0] == "all" else some(a[1:]) if a[0] == "some" else sample(a[1], int(a[2]))

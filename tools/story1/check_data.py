"""STORY-1 E: what a fresh checker reads: half A's stories with every position, stored evaluation, clock and clause. No engine.

    python tools/story1/check_data.py c1       # .work/xp/STORY-1/check/c1.jsonl (a script's) and c1.sample.txt (to read); review/scratch/story1/check-c1.set.txt
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.story1 import common as S  # noqa: E402
from tools.story1 import tell as T  # noqa: E402
from tools.story1 import words as W  # noqa: E402

import chess  # noqa: E402


def main(name: str, each: int = 12) -> None:
    out = S.DATA / "check"
    out.mkdir(exist_ok=True)
    R = [r for r in T.read_all() if r["half"] == "A" and r["kinds"]]
    G = S.games([(r["corpus"], r["key"]) for r in R])
    with open(out / f"{name}.jsonl", "w") as f:
        for r in R:
            g = G[r["corpus"], r["key"]]
            b = chess.Board(g.plies[0].fen_before)
            fens, sans = [b.fen()], []
            for m in g.plies:
                u = chess.Move.from_uci(m.played_uci)
                sans.append(b.san(u))
                b.push(u)
                fens.append(b.fen())
            ev = [{"best_cp": m.score_before_cp if hasattr(m, "score_before_cp") else None, "after_cp": m.score_after_cp, "after_mate": m.score_after_mate, "mover_white": i % 2 == (0 if " w " in fens[0] else 1)} for i, m in enumerate(g.plies)]
            f.write(json.dumps({"key": r["key"], "you": r["you"], "result": r["result"], "termination": r["termination"], "kinds": r["kinds"], "story": r["text"], "sentences": r["sentences"], "clauses": r["clauses"], "sans": sans, "fens": fens,
                                "evals": ev, "clocks": list(g.clocks)}, ensure_ascii=False) + "\n")
    per: dict = {}
    pick = []
    for r in sorted(R, key=lambda r: S.sha("check", name, r["key"])):
        k = (r["corpus"], r["kinds"][0])
        if per.get(k, 0) < each:
            per[k] = per.get(k, 0) + 1
            pick.append(r)
    txt = []
    for i, r in enumerate(pick, 1):
        g = G[r["corpus"], r["key"]]
        txt.append(W.game_text(i, g).replace("\n", f"\nThe reader ('you') played {g.you.capitalize()}. ", 1) + f"STORY: {r['text']}\n")
    (out / f"{name}.sample.txt").write_text("\n".join(txt))
    (S.SCRATCH / f"check-{name}.set.txt").write_text("".join(f"{i}\t{r['corpus']}\t{r['key']}\t{','.join(map(str, r['moves']))}\n" for i, r in enumerate(pick, 1)))
    print(len(R), "stories;", len(pick), "to read")


if __name__ == "__main__":
    main(sys.argv[1])

"""STORY-0 G: over all his games, who gets a story and which named moves have no reason to give: the next explanation run's list. No engine.

    python tools/story0/gaps.py        # review/scratch/story0/gaps.out and gaps.set.txt
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.story0 import common as S  # noqa: E402
from tools.story0 import marks_story as MS  # noqa: E402
from tools.story0 import picks as P  # noqa: E402
from tools.story0 import tell as T  # noqa: E402
from zugzwang.core.divider import divide, phase_at  # noqa: E402


def table(title: str, c: dict, order=None) -> list[str]:
    out = ["", f"{title:<26}{'named':>7}{'no reason':>11}{'share':>8}"]
    for k in order or sorted(c, key=lambda k: -c[k][0]):
        if k in c:
            n, no = c[k]
            out.append(f"{k:<26}{n:>7}{no:>11}{no / n:>8.2f}")
    return out


def main() -> None:
    told = [r for r in T.read_all() if r["corpus"] == "his"]
    games = [r for r in map(json.loads, open(S.DATA / "games.jsonl")) if r["corpus"] == "his"]
    by = {k: defaultdict(lambda: [0, 0]) for k in ("label", "kind", "phase", "whose", "label and phase")}
    sets, source = [], Counter()
    for r in told:
        if not r["moves"]:
            continue
        g = MS.his_game(r["key"])
        middle, end = divide([m.fen_before.split(" ", 1)[0] for m in g.plies])
        for i in r["moves"]:
            c, no = r["cards"][str(i)], i in r["silent"]
            ph = phase_at(i, middle, end)
            for name, k in (("label", c["label"]), ("kind", r["kind"]), ("phase", ph), ("whose", c["whose"]), ("label and phase", f"{c['label']}, {ph}")):
                by[name][k][0] += 1
                by[name][k][1] += no
            source["no reason" if no else c["source"]] += 1
            if no:
                sets.append(f"{r['key']}\t{i}\t{c['move']}\t{c['label']}\t{r['kind']}\t{ph}\t{c['loss']}")
    n = sum(v[0] for v in by["label"].values())
    L = [f"STORY-0 G: his {len(games)} games; a story for {S.rate(len(told), len(games))}; naming a move {sum(bool(r['moves']) for r in told)}; words, median {sorted(r['words'] for r in told)[len(told) // 2]}, most {max(r['words'] for r in told)}",
         f"moves named {n}, with no reason to give {S.rate(len(sets), n)}; stories that name a move with none {S.rate(sum(bool(r['silent']) for r in told), sum(bool(r['moves']) for r in told))}",
         "where the reasons come from: " + ", ".join(f"{k} {v}" for k, v in source.most_common())]
    kinds = Counter(r["kind"] for r in games)
    has = Counter(r["kind"] for r in told)
    L += ["", f"{'kind':<26}{'games':>7}{'a story':>9}{'share':>8}"] + [f"{k:<26}{kinds[k]:>7}{has[k]:>9}{has[k] / kinds[k]:>8.2f}" for k in P.KINDS if kinds[k]]
    for name, c in by.items():
        L += table(name, c)
    (S.SCRATCH / "gaps.out").write_text("\n".join(L) + "\n")
    (S.SCRATCH / "gaps.set.txt").write_text("game\tply\tmove\tlabel\tkind\tphase\tpoints lost\n" + "\n".join(sorted(sets)) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()

"""CONCEPTS-0 C5, after round 1: could a rule that only silences reach the bar, and what did the markers call the real reasons? No engine.

    .venv/bin/python tools/concepts0/after.py      # review/scratch/concepts0/marks/r1.after.out

In sample: each rule is read on the round's own items, so its figure is optimistic. The word search is rough: an item counts for a group when more than half of its
markers' notes match the group's pattern (printed), and may count for several.
"""
from __future__ import annotations

import re
import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import marks as M  # noqa: E402

WORDS = {
    "tempo or time": r"tempo|wast|loses? time|lost time|slow|driven|chase|hits? the|retreat",
    "develops or frees a piece": r"develop|frees?\b|opens? the [a-h][1-8] bishop|castl",
    "the centre or a pawn break": r"centre|break|strikes",
    "the king": r"king|attack on|mate",
    "stops something": r"\bstops?\b|prevent|denie|den(y|ying)|keeps? .* (out|from)|does not let|before (Black|White)",
}


def main() -> int:
    key, ans = M.answers(1)
    real = {i: sum(v[1] == "yes" for v in ans[i].values()) * 2 > len(ans[i]) for i in key}
    f = {}
    for i, r in key.items():
        b = chess.Board(r["fen"])
        a, z = chess.Move.from_uci(r["a"][0]), chess.Move.from_uci(r["b"][0])
        pa, pz = b.piece_type_at(a.from_square) == chess.PAWN, b.piece_type_at(z.from_square) == chess.PAWN
        f[i] = dict(space=r["r"]["concept"] == "space", push=pa and chess.square_file(a.to_square) in (3, 4) and chess.square_rank(a.to_square) == (3 if b.turn else 4),
                    other=pz and chess.square_file(z.to_square) in (2, 3, 4, 5), explains=r["r"]["explains"], share=r["r"]["share"])
    out = ["CONCEPTS-0 after round 1, in sample: the real reason under rules that only silence"]
    for name, rule in (("every item", lambda _x: True), ("space", lambda x: x["space"]), ("space, the better move a d- or e-pawn to its side's fourth rank", lambda x: x["space"] and x["push"]),
                       ("  and the played move not a pawn move to files c to f", lambda x: x["space"] and x["push"] and not x["other"]),
                       ("the leading share 0.5 or more", lambda x: x["share"] >= 0.5), ("the model predicts 0.2 or more of the gap", lambda x: x["explains"] >= 0.2),
                       ("the model predicts 0.3 or more of the gap", lambda x: x["explains"] >= 0.3)):
        ids = [i for i in key if rule(f[i])]
        out.append(f"  {name}: {C.rate(sum(real[i] for i in ids), len(ids))}")
    no = [i for i in key if not real[i]]
    out.append(f"the markers' notes on the {len(no)} items that were not the real reason:")
    for name, pat in WORDS.items():
        k = sum(sum(bool(re.search(pat, v[3], re.I)) for v in ans[i].values()) * 2 > len(ans[i]) for i in no)
        out.append(f"  {name}: {k}   /{pat}/")
    print("\n".join(out))
    (M.DIR / "r1.after.out").write_text("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

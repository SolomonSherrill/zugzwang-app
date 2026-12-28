"""STORY-0: what the app shows is the same before and after: on 300 of his games by seed, every card's sentences, the report and its headline, as one digest per game. No engine.

    python tools/story0/parity.py dump OUT          # run in each tree (PYTHONPATH its root); its own zugzwang is the one imported
    python tools/story0/parity.py compare THEN NOW  # review/scratch/story0/parity.out
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

TREE = os.environ.get("STORY0_TREE")
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)
if TREE:
    sys.path.insert(0, TREE)

import zugzwang  # noqa: E402
from zugzwang.core import game_report as R  # noqa: E402
from zugzwang.core.compose import explain_ply_full  # noqa: E402
from zugzwang.core.explain import stored_ply_row  # noqa: E402


def one(row) -> tuple | None:
    from tools.story0 import common as S
    g = S.his(row)
    if g is None or not g.plies:
        return None
    rows = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci or "", "lines": m.lines or [], "hard_only_move": m.hard_only_move} for m in g.plies}
    full = [(i, explain_ply_full(rows, i, g.you, final_lines=g.final_lines)) for i in sorted(rows)]
    cards = [[i, [list(map(str, c)) for c in f.shown_claims], list(map(str, f.sentences)), [str(d) for d in f.descriptions]] for i, f in full]
    try:
        report = R.build_report(g.plies, game_plies=g.game_plies, result=g.result, termination=g.termination, player_color=g.you, depth=g.depth)
        said = [R.headline(report), report]
    except KeyError as e:                    # the fault on main this run reports and does not mend (game_report.dropped_piece)
        said = ["no report", repr(e)]
    text = json.dumps([cards, said], sort_keys=True, default=str, ensure_ascii=False)
    return g.key, len(cards), sum(bool(c[1]) for c in cards), hashlib.sha256(text.encode()).hexdigest()


def dump(out: str) -> None:
    from tools.story0 import common as S
    rows = sorted(S.runs(), key=lambda r: S.sha("parity", r[2]))[:300]
    with ProcessPoolExecutor(5) as ex:
        got = [x for x in ex.map(one, rows, chunksize=5) if x]
    with open(out, "w") as f:
        json.dump({"tree": os.path.dirname(os.path.dirname(os.path.abspath(zugzwang.__file__))), "games": got}, f)
    print(len(got), "games from", os.path.dirname(zugzwang.__file__))


def compare(a: str, b: str) -> int:
    from tools.story0 import common as S
    x, y = json.load(open(a)), json.load(open(b))
    A, B = {g[0]: g for g in x["games"]}, {g[0]: g for g in y["games"]}
    diff = [k for k in A if A[k] != B.get(k)] + [k for k in B if k not in A]
    text = (f"STORY-0: every card, the report and the headline on {len(B)} of his games by seed, main's tree against this one: {len(diff)} games differ\n"
            f"moves {sum(g[1] for g in B.values())}, cards that speak {sum(g[2] for g in B.values())}\nthe games: {' '.join(sorted(B))}\n")
    (S.SCRATCH / "parity.out").write_text(text)
    print(text[:300], *diff[:10])
    return bool(diff)


if __name__ == "__main__":
    sys.exit(dump(sys.argv[2]) if sys.argv[1] == "dump" else compare(*sys.argv[2:4]))

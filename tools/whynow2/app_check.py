"""WHY-NOW-2 E: the app's reading (`zugzwang/core/why_now/item.read_item`, from `Database`'s rows as the sidecar loads them) against the
population (`.work/whynow2/population.jsonl`) and the sentences D's markers read (`items.jsonl` replayed). No engine.

    python tools/whynow2/app_check.py            # review/scratch/whynow2/e_app_check.out
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.whynow2 import common as C  # noqa: E402


def main() -> int:
    C.refuse_live(C.COPY)
    os.environ["ZUGZWANG_DB"] = str(C.COPY)
    from tools.why0 import common as W
    from tools.whynow2.replay import replay
    from zugzwang.core.database import Database
    from zugzwang.core.why_now import item as IT
    pop = {}
    for s in open(C.DATA / "population.jsonl"):
        x = json.loads(s)
        if "out" not in x and "error" not in x and not x.get("no_side"):
            pop[(x["key"], x["ply"], x["kind"])] = x
    tested = {(x["key"], x["ply"], x["kind"]): x for x in map(json.loads, open(C.DATA / "items.jsonl"))}
    db = Database(C.COPY)
    n = Counter()
    bad = []
    games = {}
    for run_id, gid, ext, source, _ in W.owner_runs(C.COPY):
        games[f"friends:{ext}" if source == "friends" else str(ext)] = (gid, run_id)
    seen = set()
    for key, (gid, run_id) in sorted(games.items()):
        run = db.load_review_run(int(gid), run_id)
        by_ply = {ma.ply: ma for ma in db.load_move_analyses(run.id)}
        rec = db.get_game(int(gid))
        for ply in by_ply:
            it = IT.read_item(by_ply, ply, run.final_lines, rec.player_color, frozenset({"G", "C"}))
            if it is None:
                continue
            k = (key, ply, it["kind"])
            seen.add(k)
            p = pop.get(k)
            if p is None:
                n["app item not in the population"] += 1
                bad.append(f"extra {k}")
                continue
            same = all(it[f] == p[f] for f in ("fen", "uci", "prev_fen", "prev_uci", "line", "tactic", "gain", "sc"))
            n["item equal to the population's" if same else "item differs"] += 1
            if not same:
                bad.append(f"differs {k}")
            t = tested.get(k)
            if t is not None and "error" not in t:
                r = replay({**t, "stored_mate": it["stored_mate"]})
                if r is not None and r.get("sentence"):
                    n["said"] += 1
    n["population items the app did not read"] = len(set(pop) - seen)
    bad += [f"missed {k}" for k in sorted(set(pop) - seen)][:20]
    with open(C.SCRATCH / "e_app_check.out", "w") as f:
        print(f"== WHY-NOW-2 E: item.read_item on the copy ({C.COPY.name}) against population.jsonl ({len(pop)} items with a tactic)", file=f)
        for k in sorted(n):
            print(f"  {k}: {n[k]}", file=f)
        for b in bad[:50]:
            print("  " + b, file=f)
    print(open(C.SCRATCH / "e_app_check.out").read())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

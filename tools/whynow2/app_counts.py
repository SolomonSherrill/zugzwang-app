"""WHY-NOW-2 E (Y7, "counted"): on every move where "why it works now" speaks (the items D's markers read, replayed with today's rules), what
it replaces in Review's card, as the app does it: today's card from the sidecar's own `explain_move` on the copy (its source; "no card" where
there is none, and then a claim's source as the frontend falls back to it), whether the grey "what the move does" line is hidden there, and,
for a missed chance, whether today's card line starts with the missed move (its marks drawn on the line's first step) or not (the sentence
alone). No engine. Each item by game key, ply and kind (the measurement house rule).

`--cost` (checker E, round 1: the cost layer's sentence shares the slot in dev builds): also what COST-3's `move_cost` says on each of these
moves, asked of the sidecar's own CostRunner as the app asks it (its own engine, "Cost engine": run the command under nice 5, the engine
from $ZUGZWANG_STOCKFISH), so how often the cost's sentence is replaced and its good-and-bad line hidden is counted.

    python tools/whynow2/app_counts.py           # review/scratch/whynow2/e_app_counts.out
    ZUGZWANG_STOCKFISH=<stockfish> nice -n 5 python tools/whynow2/app_counts.py --cost    # review/scratch/whynow2/e_app_cost.out
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.whynow2 import common as C  # noqa: E402

#: the labels Review's card shows no "what the move does" line on (desktop/src/lib/ui/moveQuality.ts NO_EFFECTS_LINE)
NO_EFFECTS_LINE = frozenset({"mistake", "miss", "blunder"})


def main() -> int:
    cost = "--cost" in sys.argv[1:]
    C.refuse_live(C.COPY)
    os.environ["ZUGZWANG_DB"] = str(C.COPY)
    from tools.why0 import common as W
    from tools.whynow2.replay import replay
    from zugzwang.core.database import Database
    from zugzwang.core.why_now import item as IT
    spec = importlib.util.spec_from_file_location("zugzwang_sidecar_main_whynow2_counts", ROOT / "sidecar" / "main.py")
    sidecar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sidecar)
    db = Database(C.COPY)
    srv = object.__new__(sidecar.Server)
    srv._db = db
    srv._db_path = C.COPY
    events: dict = {}
    if cost:
        import threading
        import time
        from features import cost as FC
        got = threading.Event()
        wall0, load0 = time.monotonic(), os.getloadavg()
        grey_by: dict = {}
        srv._cost = FC.CostRunner(emit=lambda name, data: (events.__setitem__(data["key"], data), got.set()))
        asked: dict = {}
    tested = {(x["key"], x["ply"], x["kind"]): x for x in map(json.loads, open(C.DATA / "items.jsonl"))}
    games = {}
    for _run_id, gid, ext, source, _ in W.owner_runs(C.COPY):
        games[f"friends:{ext}" if source == "friends" else str(ext)] = (gid, _run_id)
    n: Counter = Counter()
    rows = []
    for key, (gid, run_id) in sorted(games.items()):
        run = db.load_review_run(int(gid), run_id)
        by_ply = {ma.ply: ma for ma in db.load_move_analyses(run.id)}
        rec = db.get_game(int(gid))
        for ply in sorted(by_ply):
            it = IT.read_item(by_ply, ply, run.final_lines, rec.player_color, frozenset({"G", "C"}))
            if it is None:
                continue
            t = tested.get((key, ply, it["kind"]))
            if t is None or "error" in t:
                continue
            r = replay({**t, "stored_mate": it["stored_mate"]})
            if not (r and r.get("sentence")):
                continue
            ex = srv.rpc_explain_move(int(gid), ply, run.id)
            card = ex.get("card")
            src = card["source"] if card else (f"no card (claim: {ex['claims'][0]['source']})" if ex.get("claims") else "no card")
            label = by_ply[ply].classification
            grey = bool(ex.get("effects_line")) and label not in NO_EFFECTS_LINE
            kind = it["kind"]
            n[f"{kind} said"] += 1
            n[f"{kind} replaces: {src}"] += 1
            if grey:
                n[f"{kind} grey line hidden"] += 1
            if card and card.get("grey"):
                n[f"{kind} card's own grey line hidden"] += 1
            if kind == "C":
                line = (card or {}).get("line") or {}
                drawn = line.get("root") == "before" and (line.get("ucis") or [None])[0] == it["uci"]
                n["C marks on today's card line (it starts with the missed move)" if drawn else "C marks on the missed move's own line (it takes the card's)"] += 1
            rows.append(f"  {key} ply {ply} {kind}: {src}")
            if cost:
                k = f"{key}:{ply}:{kind}"
                grey_by[k] = grey
                asked[k] = srv.rpc_move_cost(int(gid), ply, k, run.id)
    if cost:
        t0 = time.monotonic()
        while any(a.get("pending") and k not in events for k, a in asked.items()) and time.monotonic() - t0 < 3600:
            got.wait(5)
            got.clear()
        srv._cost.shutdown()
        m: Counter = Counter()
        lines = []
        for k, a in asked.items():
            r = events.get(k, a)
            kind = k.rsplit(":", 1)[1]
            state = ("pending, no answer in an hour" if r.get("pending") else "error" if r.get("error") else "none" if r.get("none") else "answered")
            m[f"{kind} cost {state}"] += 1
            if state == "answered":
                if r.get("sentence"):
                    m[f"{kind} cost sentence replaced"] += 1
                if r.get("line"):
                    m[f"{kind} cost good-and-bad line hidden"] += 1
            # the grey line's slot in a dev build (MoveCard: lineWithCost): the cost's line where it has one, else the effects line
            if (state == "answered" and r.get("line")) or grey_by.get(k):
                m[f"{kind} the grey line's slot hidden in a dev build (the cost's line, else the effects line)"] += 1
            lines.append(f"  {k}: {state}; sentence {'yes' if r.get('sentence') else 'no'}; line {'yes' if r.get('line') else 'no'}")
        with open(C.SCRATCH / "e_app_cost.out", "w") as f:
            print(f"== WHY-NOW-2 E: the cost layer (COST-3's move_cost, the sidecar's CostRunner) on the moves where the sentence speaks, on the "
                  f"copy ({C.COPY.name}); {time.monotonic() - t0:.0f} s waiting for the searches, {time.monotonic() - wall0:.0f} s in all; load "
                  f"(1, 5, 15 min) {tuple(round(x, 2) for x in load0)} at the start, {tuple(round(x, 2) for x in os.getloadavg())} at the end", file=f)
            for k in sorted(m):
                print(f"  {k}: {m[k]}", file=f)
            print("== the items (game key:ply:kind)", file=f)
            for s in lines:
                print(s, file=f)
        print(open(C.SCRATCH / "e_app_cost.out").read()[:1500])
        return 0
    with open(C.SCRATCH / "e_app_counts.out", "w") as f:
        print(f"== WHY-NOW-2 E: what the sentence replaces in Review's card, on the copy ({C.COPY.name}); today's rules (D's fix on)", file=f)
        for k in sorted(n):
            print(f"  {k}: {n[k]}", file=f)
        print("== the items", file=f)
        for s in rows:
            print(s, file=f)
    print("\n".join(open(C.SCRATCH / "e_app_counts.out").read().split("\n")[:40]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

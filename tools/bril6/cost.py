"""BRIL-6 C5: a review's time before and after, on 20 of his games by sha1("bril6-cost:" + key) (20 plies or more, the newest standard run). The
app's own loop and engine, depth 14, one engine, one process; "before" is this code with the three switches off (version 15's labels:
tools/bril5/parity.py). The two orders alternate. Refuses to run while a gate holds the lock.

    python tools/bril6/cost.py      -> review/scratch/bril6/cost.out"""
from __future__ import annotations

import json
import sqlite3
import statistics as st
import sys
import time

from kit import B5, OUT, WORK, now, switches

from zugzwang.core import labelling as L
from zugzwang.core.analysis import analyze_game_plies

LOCK = B5.MAIN / ".work/locks/gate"


def gating() -> bool:
    """A gate holds the lock (this run's own hold for the timing is not one)."""
    o = LOCK / "owner"
    return LOCK.exists() and "review timing" not in (o.read_text() if o.exists() else "")


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(q * (len(xs) - 1)))]


def review(eng, pgn, ratings, on):
    switches(on)
    t, n, labels = time.monotonic(), 0, {}
    for ev in analyze_game_plies(eng, pgn, 14, ratings=ratings):
        if ev[0] == "ply":
            n = max(n, ev[1] + 1)
            labels[ev[3].ply] = ev[3]
        assert ev[0] not in ("error", "engine_died"), ev
    dt = time.monotonic() - t
    deep = sum((1 if m.verify_depth else 0) + len(__import__("json").loads(m.declined_json or "{}")) + len(__import__("json").loads(m.deep_json or "{}")) for m in labels.values())
    return dt, n, deep, {p: m.classification for p, m in labels.items()}


def main():
    con = sqlite3.connect(f"file:{B5.COPY}?mode=ro&immutable=1", uri=True)
    games = con.execute("SELECT external_id, pgn, source FROM games g WHERE external_id IS NOT NULL AND move_count >= 20 AND EXISTS "
                        "(SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id AND r.completed_at IS NOT NULL)").fetchall()
    games.sort(key=lambda g: B5.order("bril6-cost", g[0]))
    eng, rows, out = B5.engine(), [], [f"BRIL-6 C5 ({now()}): 20 of his games, depth 14, one engine; before: the switches off; after: on. Seconds, depth-22 searches, plies"]
    keep = WORK / "cost.jsonl"                      # a game timed is kept: a gate stops the run, the next one goes on
    kept = {r["key"]: r for r in map(json.loads, keep.read_text().splitlines())} if keep.exists() else {}
    for i, (key, pgn, src) in enumerate(games[:20]):
        if key in kept:
            rows.append(tuple(kept[key]["row"]))
            out.append(kept[key]["line"])
            continue
        if gating():
            eng.quit()
            sys.exit(f"a gate is running: no timing; {len(rows)} of 20 games timed")
        ratings = L.game_ratings(src, pgn)
        got = {on: review(eng, pgn, ratings, on) for on in ((False, True) if i % 2 else (True, False))}
        a, b = got[False], got[True]
        rows.append((a[0], b[0]))
        diff = {p: (v, b[3][p]) for p, v in a[3].items() if b[3][p] != v}
        out.append(f"{key}: {a[1]} plies; {a[0]:.1f} s, {a[2]} -> {b[0]:.1f} s, {b[2]} ({100 * (b[0] / a[0] - 1):+.1f} %)" + (f"; labels {diff}" if diff else ""))
        print(out[-1], flush=True)
        if not gating():
            with keep.open("a") as f:
                f.write(json.dumps({"key": key, "row": rows[-1], "line": out[-1]}) + "\n")
        else:
            rows.pop(), out.pop()
    if len(rows) < 20:
        eng.quit()
        sys.exit(f"a gate ran beside the last game: run again; {len(rows)} of 20 games timed")
    eng.quit()
    A, B = [r[0] for r in rows], [r[1] for r in rows]
    out += [f"median {st.median(A):.1f} -> {st.median(B):.1f} s ({100 * (st.median(B) / st.median(A) - 1):+.1f} %); 95th percentile {pct(A, .95):.1f} -> {pct(B, .95):.1f} s; "
            f"all {sum(A):.0f} -> {sum(B):.0f} s ({100 * (sum(B) / sum(A) - 1):+.1f} %); median of each game's own change "
            f"{100 * (st.median(b / a for a, b in rows) - 1):+.1f} %"]
    print(out[-1])
    (OUT / "cost.out").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()

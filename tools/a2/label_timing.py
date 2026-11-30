"""ANALYSIS-2 C's timing (BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2: labels on dragged moves and in Analysis"): how long
a label takes to appear, and a brilliant check to finish, with the screen's live lines running. A headless sidecar
(sidecar/main.py, as the smoke test drives it) on a copy of the newest backup, in a temp data folder.

- **Review, a dragged move**: a seeded sample of game positions from complete depth-14 runs; the move dragged is the
  stored second line's first move. Review asks for the live lines of the position after it (`analyze_fen`, depth 18)
  and for the label (`label_line`) at once, as the screen does; timed from the request to the label's event.
- **Review, a brilliant check**: the copy's stored brilliants re-labelled through the same path (the game's own move,
  from the stored row); those that ask for a depth-22 check are timed to the final label, the live lines running.
- **Analysis, a move played at the end of a line**: the line before it labelled first (as stepping through it does);
  then the analysis board's live lines (to depth 24, Settings' default) and the label asked for at once.

Every item is keyed by platform game id + ply. Usage:
    .venv/bin/python tools/a2/label_timing.py <copy.db> <out-prefix> [--n 40] [--brilliants 12] [--seed 20261130]
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sidecar"))

import chess  # noqa: E402

from smoke_test import Client  # noqa: E402


def wait_label(c: Client, cursor: int, key: str, index: int, final: bool, timeout: float = 180.0):
    """(seconds, label, checking, new cursor) for the first move_labels event of *key* with *index* labelled (not
    checking when *final*)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with c._cond:
            c._cond.wait_for(lambda: len(c.events) > cursor, timeout=0.5)
            evs = c.events[cursor:]
            cursor = len(c.events)
        for m in evs:
            d = m.get("data") or {}
            if m.get("event") != "move_labels" or d.get("key") != key:
                continue
            if d.get("error"):
                raise RuntimeError(d["error"])
            for la in d["labels"]:
                if la["index"] == index and (not final or not la["checking"]):
                    return time.monotonic(), la["label"], la["checking"], cursor
    raise TimeoutError(key)


def pct(xs: list[float], p: float) -> float:
    """The nearest-rank percentile: the ceil(p x n)-th smallest (p95 of 12 is the largest)."""
    import math
    xs = sorted(xs)
    return xs[max(0, min(len(xs) - 1, math.ceil(p * len(xs)) - 1))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--brilliants", type=int, default=12)
    ap.add_argument("--seed", type=int, default=20261130)
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    runs = dict(con.execute(
        "SELECT game_id, max(id) FROM analysis_runs WHERE completed_at IS NOT NULL AND engine_name='Stockfish' "
        "AND depth=14 GROUP BY game_id").fetchall())
    rows = con.execute(
        "SELECT r.game_id, m.ply, g.source, g.external_id, m.lines_json, m.played_uci, m.classification "
        "FROM move_analyses m JOIN analysis_runs r ON r.id = m.run_id JOIN games g ON g.id = r.game_id "
        "WHERE r.id IN (%s) AND g.external_id IS NOT NULL" % ",".join(map(str, runs.values()))).fetchall()
    rng = random.Random(a.seed)
    # Review drags the stored second line's move; Analysis plays the third line's, from other games' positions, so
    # neither half finds the other's searches in the label worker's cache
    drag, third = [], []
    used: set[int] = set()
    for r in rng.sample(rows, len(rows)):
        lines = json.loads(r[4] or "[]")
        if r[0] in used:
            continue
        if len(drag) < a.n and len(lines) > 1 and lines[1].get("uci") and lines[1]["uci"][0] != r[5]:
            drag.append((r, lines[1]["uci"][0]))
            used.add(r[0])
        elif len(third) < max(10, a.n // 2) and len(lines) > 2 and lines[2].get("uci") and lines[2]["uci"][0] != r[5]:
            third.append((r, lines[2]["uci"][0]))
            used.add(r[0])
        if len(drag) == a.n and len(third) >= max(10, a.n // 2):
            break
    brill = [r for r in rows if r[6] == "brilliant"]
    brill = rng.sample(brill, len(brill))
    pgn_moves: dict[int, tuple[str, list[str]]] = {}

    def line_of(game_id: int) -> tuple[str, list[str]]:
        if game_id not in pgn_moves:
            (fen0,) = con.execute("SELECT fen_before FROM move_analyses WHERE run_id=? AND ply=0",
                                  (runs[game_id],)).fetchone()
            ucis = [u for (u,) in con.execute("SELECT played_uci FROM move_analyses WHERE run_id=? ORDER BY ply",
                                              (runs[game_id],))]
            pgn_moves[game_id] = (fen0, ucis)
        return pgn_moves[game_id]

    tmp = Path(tempfile.mkdtemp()) / "timing.db"
    shutil.copy(a.db, tmp)
    c = Client(tmp)
    out = open(a.out + ".out", "w")
    p = lambda *x: (print(*x), print(*x, file=out))   # noqa: E731
    try:
        assert c.wait_event("ready", timeout=60)["ok"]
        c.request("set_active_screen", {"screen": "review"})
        p(f"ANALYSIS-2 C timing on {a.db} (seed {a.seed}); a headless sidecar, Stockfish as the app finds it")
        # ── Review: dragged moves ──
        t_review = []
        for (r, uci) in drag:
            gid, ply, src, ext = r[0], r[1], r[2], r[3]
            fen0, ucis = line_of(gid)
            b = chess.Board(fen0)
            for u in ucis[:ply]:
                b.push_uci(u)
            b.push_uci(uci)
            cur = len(c.events)
            key = f"t-r-{gid}-{ply}"
            t0 = time.monotonic()
            c.request("analyze_fen", {"fen": b.fen()})
            c.request("label_line", {"key": key, "startFen": fen0, "moves": ucis[:ply] + [uci], "fromIndex": ply,
                                     "screen": "review", "gameId": gid})
            t1, lab, chk, cur = wait_label(c, cur, key, ply, final=False)
            t_review.append(t1 - t0)
            p(f"  review {src} {ext} ply {ply} {uci}: {lab}{' (checking)' if chk else ''} in {t1 - t0:.2f} s")
        p(f"Review, a dragged move's label, live lines running: n {len(t_review)}, p50 {pct(t_review, .5):.2f} s, "
          f"p95 {pct(t_review, .95):.2f} s, max {max(t_review):.2f} s")
        # ── Review: brilliant checks ──
        t_first, t_final, n = [], [], 0
        checked_brill = []
        for r in brill:
            if n >= a.brilliants:
                break
            gid, ply, src, ext = r[0], r[1], r[2], r[3]
            fen0, ucis = line_of(gid)
            b = chess.Board(fen0)
            for u in ucis[:ply + 1]:
                b.push_uci(u)
            cur = len(c.events)
            key = f"t-b-{gid}-{ply}"
            t0 = time.monotonic()
            c.request("analyze_fen", {"fen": b.fen()})
            c.request("label_line", {"key": key, "startFen": fen0, "moves": ucis[:ply + 1], "fromIndex": ply,
                                     "screen": "review", "gameId": gid})
            t1, lab, chk, cur = wait_label(c, cur, key, ply, final=False)
            if not chk:
                p(f"  brilliant {src} {ext} ply {ply}: {lab} at once, no check asked ({t1 - t0:.2f} s)")
                continue
            t2, lab2, _chk, cur = wait_label(c, cur, key, ply, final=True, timeout=600)
            n += 1
            checked_brill.append(r)
            t_first.append(t1 - t0)
            t_final.append(t2 - t0)
            p(f"  brilliant {src} {ext} ply {ply}: {lab} (checking) in {t1 - t0:.2f} s, then {lab2} in {t2 - t0:.1f} s")
        if t_final:
            p(f"Review, a brilliant check to finish (request to final label), live lines running: n {len(t_final)}, "
              f"p50 {pct(t_final, .5):.1f} s, p95 {pct(t_final, .95):.1f} s, max {max(t_final):.1f} s")
        # ── Analysis: a fresh sidecar, so no search or check of the Review half is in its caches ──
        c.close()
        tmp2 = Path(tempfile.mkdtemp()) / "timing.db"
        shutil.copy(a.db, tmp2)
        c = Client(tmp2)
        assert c.wait_event("ready", timeout=60)["ok"]
        c.request("set_active_screen", {"screen": "analysis"})
        t_an = []
        for (r, uci) in third:
            gid, ply, src, ext = r[0], r[1], r[2], r[3]
            fen0, ucis = line_of(gid)
            lo = max(0, ply - 6)                     # the analysis board opened six moves before
            b = chess.Board(fen0)
            for u in ucis[:lo]:
                b.push_uci(u)
            start = b.fen()
            prefix = ucis[lo:ply]
            key = f"t-a-{gid}-{ply}"
            cur = len(c.events)
            if prefix:
                c.request("label_line", {"key": key + "-p", "startFen": start, "moves": prefix, "fromIndex": 0,
                                         "screen": "analysis"})
                _t, _l, _c, cur = wait_label(c, cur, key + "-p", len(prefix) - 1, final=False, timeout=300)
            for u in prefix:
                b.push_uci(u)
            b.push_uci(uci)
            t0 = time.monotonic()
            c.request("analysis_live", {"fen": b.fen(), "maxDepth": 24})
            c.request("label_line", {"key": key, "startFen": start, "moves": prefix + [uci],
                                     "fromIndex": 0, "screen": "analysis"})
            t1, lab, chk, cur = wait_label(c, cur, key, len(prefix), final=False)
            t_an.append(t1 - t0)
            p(f"  analysis {src} {ext} ply {ply} {uci}: {lab} in {t1 - t0:.2f} s")
        c.request("analysis_live_stop")
        p(f"Analysis, a move's label, live lines to depth 24 running: n {len(t_an)}, p50 {pct(t_an, .5):.2f} s, "
          f"p95 {pct(t_an, .95):.2f} s, max {max(t_an):.2f} s")
        # ── Analysis: brilliant checks, behind the live lines (to depth 24) ──
        t_af = []
        for r in checked_brill:
            gid, ply, src, ext = r[0], r[1], r[2], r[3]
            fen0, ucis = line_of(gid)
            lo = max(0, ply - 6)
            b = chess.Board(fen0)
            for u in ucis[:lo]:
                b.push_uci(u)
            start = b.fen()
            line = ucis[lo:ply + 1]
            for u in line:
                b.push_uci(u)
            key = f"t-ab-{gid}-{ply}"
            cur = len(c.events)
            t0 = time.monotonic()
            c.request("analysis_live", {"fen": b.fen(), "maxDepth": 24})
            c.request("label_line", {"key": key, "startFen": start, "moves": line, "fromIndex": 0, "screen": "analysis"})
            t1, lab1, chk1, cur = wait_label(c, cur, key, len(line) - 1, final=False, timeout=300)
            if not chk1:
                p(f"  analysis brilliant {src} {ext} ply {ply}: {lab1} at once, no check asked here ({t1 - t0:.2f} s; "
                  f"not counted)")
                continue
            t2, lab2, _chk, cur = wait_label(c, cur, key, len(line) - 1, final=True, timeout=900)
            t_af.append(t2 - t0)
            p(f"  analysis brilliant {src} {ext} ply {ply}: {lab1} (checking), then {lab2} in {t2 - t0:.1f} s")
        c.request("analysis_live_stop")
        if t_af:
            p(f"Analysis, a brilliant check to finish (request to final label), live lines to depth 24 running first: "
              f"n {len(t_af)}, p50 {pct(t_af, .5):.1f} s, p95 {pct(t_af, .95):.1f} s, max {max(t_af):.1f} s")
    finally:
        out.close()
        c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

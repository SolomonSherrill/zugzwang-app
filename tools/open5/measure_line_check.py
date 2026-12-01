#!/usr/bin/env python3
"""OPEN-5 F1: how long Learn and Test wait for the picked line's engine check (DESIGN.md "OPEN-5"), measured on a copy.

    .venv/bin/python tools/open5/measure_line_check.py --db COPY --trainer-book STANDARD.bin --elite-book ELITE.bin \
        --explorer-dir DIR [--families 10] [--lines 3] [--out review/scratch/open5/line_check.out]

The set drawn: the trainer's families in the lobby's order (the most played first), the first --families with lines, each in
its default colour, and its --lines most played lines; keyed by family, colour, ECO and name in the output (no game is read).
Each line is checked as the sidecar's `trainer_check_line` does it: a Stockfish 18 process started for it (one thread, Hash 64)
and quit after, timed with the search; `TL.fill` over that line alone at depth 14 (`TL.ENGINE_DEPTH`), rebuilding it between rounds
with the copy's saved move choices and kept lines (as the sidecar's `trainer_choices` and `_t2_keep`); from **nothing judged
yet** (a fresh store per line: the longest a first pick waits); one line at a time, the opening's own check paused as the
sidecar pauses it. The machine's load averages are recorded at the start and the end. The sources are the app's with the Lichess 2000+ files installed and
the chain's engine step on (the fuller case: more positions). Reported: per line the positions searched and the seconds; the
median, p90 and the longest.
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402
import chess.engine  # noqa: E402
import chess.polyglot  # noqa: E402

import zugzwang.config as C  # noqa: E402
from zugzwang.core import explorer as E  # noqa: E402
from zugzwang.core import trainer_lines as T  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402
from zugzwang.core.openings import build_family_index  # noqa: E402


def p90(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))] if xs else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--trainer-book", required=True)
    ap.add_argument("--elite-book", required=True)
    ap.add_argument("--explorer-dir", required=True)
    ap.add_argument("--stockfish", default=str(Path(__file__).resolve().parents[2] / "stockfish" / "stockfish-macos-m1-apple-silicon"))
    ap.add_argument("--families", type=int, default=10)
    ap.add_argument("--lines", type=int, default=3)
    ap.add_argument("--out", default="review/scratch/open5/line_check.out")
    a = ap.parse_args()
    place = E.place_user(E.user_ratings(Path(a.db)))
    out = Path(a.explorer_dir)
    lvl = T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex") for b in place["bands"]])
    strong = T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex") for b in T.STRONG_BANDS])
    src = T.Sources(elite=T.BookStats(chess.polyglot.open_reader(a.elite_book)), level=lvl, strong=strong, engine_fallback=True)
    idx = build_family_index(chess.polyglot.open_reader(a.trainer_book), C.OPENINGS_ECO_DIR)
    idx = sorted(idx, key=lambda f: -f.total_weight)
    probe = chess.engine.SimpleEngine.popen_uci(a.stockfish)
    eng_name = probe.id.get("name", "?")
    probe.quit()
    db = Database(Path(a.db))
    sched = db.all_line_schedules()
    load0 = os.getloadavg()
    rows = []
    t_all = time.time()
    fams = 0
    for f in idx:
        if fams >= a.families:
            break
        col = T.names_color(f.names)
        cname = "white" if col == chess.WHITE else "black"
        choices = db.trainer_choices(f.name, cname)
        names = {(e, n) for e, n, _f, _p in f.names}
        keep = {(e, n) for (e, n, c) in sched if c == cname and (e, n) in names}
        lines = T.build(f.names, col, src, None, choices, keep)[0]
        if not lines:
            continue
        fams += 1
        for L in lines[:a.lines]:
            key = L.key

            def the_line(ch, key=key, f=f, col=col, choices=choices, keep=keep):
                return [x for x in T.build(f.names, col, src, ch, choices, keep)[0] if x.key == key or key in x.also]
            checks = T.Checks()
            t0 = time.monotonic()
            eng = chess.engine.SimpleEngine.popen_uci(a.stockfish)
            eng.configure({"Threads": 1, "Hash": 64})
            n = T.fill(eng, the_line, col, src, checks)
            eng.quit()
            s = time.monotonic() - t0
            rows.append((f.name, "white" if col == chess.WHITE else "black", key[0], key[1], len(L.uci), n, s))
            print(f"{f.name} | {rows[-1][1]} | {key[0]} {key[1]} | {len(L.uci)} plies | {n} positions | {s:.1f} s", flush=True)
    db.close()
    load1 = os.getloadavg()
    secs = [r[6] for r in rows]
    lines_out = [
        f"# OPEN-5 F1, measured {time.strftime('%Y-%m-%d')}: tools/open5/measure_line_check.py on a backup-API copy of the newest backup",
        f"# ({Path(a.db).name}), the hosted Standard and elite-10 books, ANALYSIS-1's explorer files (placement {place['label']};",
        f"# the strong bands {list(T.STRONG_BANDS)}); {eng_name}, one thread, Hash 64, depth {T.ENGINE_DEPTH}; each line from nothing judged,",
        f"# one at a time, an engine started per line (timed); the copy's saved choices and kept lines. Load averages (1, 5, 15 min):",
        f"# at the start {load0[0]:.2f}, {load0[1]:.2f}, {load0[2]:.2f}; at the end {load1[0]:.2f}, {load1[1]:.2f}, {load1[2]:.2f} (other runs beside it).",
        f"# The set: the {a.families} most played families with lines (the lobby's order), each in its default colour,",
        f"# and each one's {a.lines} most played lines. Total {time.time() - t_all:.0f} s.",
        "family | colour | ECO name | plies | positions searched | seconds",
        *[f"{r[0]} | {r[1]} | {r[2]} {r[3]} | {r[4]} | {r[5]} | {r[6]:.1f}" for r in rows],
        "",
        f"lines: {len(rows)}; the wait, seconds: median {statistics.median(secs):.1f}, p90 {p90(secs):.1f}, longest {max(secs):.1f}"
        f" ({rows[secs.index(max(secs))][0]}, {rows[secs.index(max(secs))][3]}); positions per line: median "
        f"{statistics.median([r[5] for r in rows])}, longest {max(r[5] for r in rows)}",
    ]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(lines_out) + "\n")
    print(lines_out[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

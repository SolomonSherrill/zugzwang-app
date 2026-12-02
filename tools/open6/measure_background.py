#!/usr/bin/env python3
"""OPEN-6 D4: the background check measured on a copy (DESIGN.md "OPEN-6" D4): the time to check the Ruy Lopez's lines, and
the picked line's wait after the background check (median, p90, the longest), with the machine's load.

    .venv/bin/python tools/open6/measure_background.py --backup BACKUP.db --trainer-book STANDARD.bin --elite-book ELITE.bin \
        --explorer-dir DIR [--out review/scratch/open6/background.out]

A backup-API copy of BACKUP (read only) in a temporary folder; the trainer's sources as the app builds them (OPEN-5's
measure_line_check.py: the hosted Standard and elite-10 books, the explorer files of the placement and the strong bands, the
chain's engine step on); Stockfish 18, one thread, Hash 64, depth 14 (`TL.ENGINE_DEPTH`), as the sidecar's checks.
1. The Ruy Lopez as White: every line judged from nothing (one engine), timed.
2. The background check as `trainer_background` runs it: the openings it checks on the copy (`_bg_targets`: the repertoire's
   saved openings, then every opening with a scheduled line, in that line's colour), from nothing judged, one engine, timed per
   opening.
3. Then every line of those openings picked, as `trainer_check_line` does it: what is left to judge after the background
   check, judged on an engine started for it (timed with the search), or nothing (the time to find that out): the wait.
The set: keyed by family, colour, ECO and name (no game is read).
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import statistics
import sys
import tempfile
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

SF = Path(__file__).resolve().parents[2] / "stockfish" / "stockfish-macos-m1-apple-silicon"


def p90(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))] if xs else None


def engine(path):
    e = chess.engine.SimpleEngine.popen_uci(path)
    e.configure({"Threads": 1, "Hash": 64})
    return e


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup", required=True)
    ap.add_argument("--trainer-book", required=True)
    ap.add_argument("--elite-book", required=True)
    ap.add_argument("--explorer-dir", required=True)
    ap.add_argument("--stockfish", default=str(SF))
    ap.add_argument("--out", default="review/scratch/open6/background.out")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="o6bg"))
    copy = tmp / "copy.db"
    src_db = sqlite3.connect(f"file:{a.backup}?mode=ro", uri=True)
    dst = sqlite3.connect(copy)
    src_db.backup(dst)
    dst.close()
    src_db.close()
    place = E.place_user(E.user_ratings(copy))
    out = Path(a.explorer_dir)
    lvl = T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex") for b in place["bands"]])
    strong = T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex") for b in T.STRONG_BANDS])
    src = T.Sources(elite=T.BookStats(chess.polyglot.open_reader(a.elite_book)), level=lvl, strong=strong, engine_fallback=True)
    idx = build_family_index(chess.polyglot.open_reader(a.trainer_book), C.OPENINGS_ECO_DIR)
    by_name = {f.name: f for f in idx}
    probe = chess.engine.SimpleEngine.popen_uci(a.stockfish)
    eng_name = probe.id.get("name", "?")
    probe.quit()
    db = Database(copy)
    sched = db.all_line_schedules()
    # the background check's openings, in its order (sidecar _bg_targets)
    targets: list[tuple[str, str]] = []
    for r in db.repertoire_rows():
        if r["saved"] and r["family"] in by_name and (r["family"], r["color"]) not in targets:
            targets.append((r["family"], r["color"]))
    where: dict = {}
    for f in idx:
        for e, n, _f, _p in f.names:
            where.setdefault((e, n), f.name)
    for (e, n, c) in sched:
        fam = where.get((e, n))
        if fam and (fam, c) not in targets:
            targets.append((fam, c))

    def inputs(fam_name, cname):
        f = by_name[fam_name]
        col = chess.WHITE if cname == "white" else chess.BLACK
        choices = db.trainer_choices(fam_name, cname)
        names = {(e, n) for e, n, _f, _p in f.names}
        keep = {(e, n) for (e, n, c) in sched if c == cname and (e, n) in names}
        return f, col, choices, keep

    load0 = os.getloadavg()
    t_all = time.time()
    # 1. the Ruy Lopez as White, from nothing judged
    f, col, choices, keep = inputs("Ruy Lopez", "white")
    ruy_lines = T.build(f.names, col, src, None, choices, keep)[0]
    checks = T.Checks()
    t0 = time.monotonic()
    eng = engine(a.stockfish)
    ruy_n = T.fill(eng, lambda ch: T.build(f.names, col, src, ch, choices, keep)[0], col, src, checks)
    eng.quit()
    ruy_s = time.monotonic() - t0
    print(f"Ruy Lopez as White: {len(ruy_lines)} lines, {ruy_n} positions, {ruy_s:.1f} s", flush=True)
    # 2. the background check over its openings, from nothing judged
    bg = T.Checks()
    bg_rows = []
    t0 = time.monotonic()
    eng = engine(a.stockfish)
    for fam_name, cname in targets:
        f, col, choices, keep = inputs(fam_name, cname)
        t1 = time.monotonic()
        n = T.fill(eng, lambda ch, f=f, col=col, choices=choices, keep=keep: T.build(f.names, col, src, ch, choices, keep)[0],
                   col, src, bg)
        bg_rows.append((fam_name, cname, n, time.monotonic() - t1))
        print(f"background: {fam_name} as {cname}: {n} positions, {bg_rows[-1][3]:.1f} s", flush=True)
    eng.quit()
    bg_s = time.monotonic() - t0
    # 3. every line of those openings picked after it
    waits = []
    for fam_name, cname in targets:
        f, col, choices, keep = inputs(fam_name, cname)
        for L in T.build(f.names, col, src, bg, choices, keep)[0]:
            key = L.key

            def the_line(ch, key=key, f=f, col=col, choices=choices, keep=keep):
                return [x for x in T.build(f.names, col, src, ch, choices, keep)[0] if x.key == key or key in x.also]
            mine = T.Checks(dict(bg.data))
            t1 = time.monotonic()
            n = 0
            if T.needed(the_line(mine), col, src, mine):
                eng = engine(a.stockfish)
                n = T.fill(eng, the_line, col, src, mine)
                eng.quit()
            waits.append((fam_name, cname, key[0], key[1], n, time.monotonic() - t1))
    db.close()
    load1 = os.getloadavg()
    shutil.rmtree(tmp, ignore_errors=True)
    secs = [w[5] for w in waits]
    longest = waits[secs.index(max(secs))]
    lines_out = [
        f"# OPEN-6 D4, measured {time.strftime('%Y-%m-%d')}: tools/open6/measure_background.py on a backup-API copy of {Path(a.backup).name}",
        f"# (read only); the hosted Standard and elite-10 books, the explorer files (placement {place['label']}; the strong bands",
        f"# {list(T.STRONG_BANDS)}); {eng_name}, one thread, Hash 64, depth {T.ENGINE_DEPTH}. The machine: {os.cpu_count()} cores; load",
        f"# averages (1, 5, 15 min) at the start {load0[0]:.2f}, {load0[1]:.2f}, {load0[2]:.2f}; at the end {load1[0]:.2f}, {load1[1]:.2f},",
        f"# {load1[2]:.2f} (other runs beside it). Total {time.time() - t_all:.0f} s.",
        "",
        "## 1. The Ruy Lopez as White, every line judged from nothing (one engine)",
        f"lines {len(ruy_lines)}; positions searched {ruy_n}; {ruy_s:.1f} s",
        "",
        f"## 2. The background check from nothing judged: {len(targets)} openings (the copy's repertoire, then its scheduled lines)",
        "family | colour | positions searched | seconds",
        *[f"{r[0]} | {r[1]} | {r[2]} | {r[3]:.1f}" for r in bg_rows],
        f"total: {sum(r[2] for r in bg_rows)} positions, {bg_s:.1f} s",
        "",
        "## 3. Each of those openings' lines picked after it: what was left to judge, and the wait",
        "family | colour | ECO name | positions left | seconds",
        *[f"{w[0]} | {w[1]} | {w[2]} {w[3]} | {w[4]} | {w[5]:.2f}" for w in waits],
        "",
        f"lines picked: {len(waits)}; with anything left to judge: {sum(1 for w in waits if w[4])}; the wait, seconds: median "
        f"{statistics.median(secs):.2f}, p90 {p90(secs):.2f}, longest {max(secs):.2f} ({longest[0]}, {longest[3]}, {longest[4]} positions)",
    ]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(lines_out) + "\n")
    print(lines_out[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

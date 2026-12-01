"""TRAINER-2 B3, B7, B8 and C: the extended lines measured on a copy (DESIGN.md "TRAINER-2").

    .venv/bin/python tools/trainer2/measure_lines.py --db COPY --trainer-book STANDARD.bin --elite-book ELITE.bin \
        --explorer-dir DIR [--workers 4] [--engine] [--out review/scratch/trainer2/lines.out]

Reads only the files named (a copy of the newest backup for the placement and the schedule; the hosted Standard and elite
books; ANALYSIS-1's built explorer files). The set drawn is every family of the trainer's index and its ECO names, keyed
by ECO + name + colour in the output (no game is read). With --engine, Stockfish (depth 14, one thread per worker)
judges every position the lines need, before the chain (the elite book only) and after it (Lichess 2000+, then the
engine's best move).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402
import chess.polyglot  # noqa: E402

import zugzwang.config as C  # noqa: E402
from zugzwang.core import explorer as E  # noqa: E402
from zugzwang.core import trainer_lines as T  # noqa: E402
from zugzwang.core.openings import build_family_index  # noqa: E402

COLS = {"white": chess.WHITE, "black": chess.BLACK}


def p90(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))] if xs else None


def sources(a, place, strong: bool, fallback: bool):
    eli = chess.polyglot.open_reader(a.elite_book)
    out = Path(a.explorer_dir)
    lvl = T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex") for b in place["bands"]])
    st = (T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex") for b in T.STRONG_BANDS])
          if strong else None)
    return T.Sources(elite=T.BookStats(eli), level=lvl, strong=st, engine_fallback=fallback)


def _family(a):
    std = chess.polyglot.open_reader(a.trainer_book)
    return build_family_index(std, C.OPENINGS_ECO_DIR)


def _engine_job(job):
    """One family and colour with the engine: before and after the chain."""
    import chess.engine
    a, place, fam_name, color = job
    fam = next(f for f in _family(a) if f.name == fam_name)
    col = COLS[color]
    eng = chess.engine.SimpleEngine.popen_uci(a.stockfish)
    eng.configure({"Threads": 1, "Hash": 64})
    out = {"family": fam_name, "color": color}
    checks = T.Checks()
    t0 = time.time()
    for tag, strong, fb in (("before", False, False), ("after", True, True)):
        src = sources(a, place, strong, fb)
        T.fill(eng, lambda ch: T.build(fam.names, col, src, ch)[0], col, src, checks)
        lines, _cov = T.build(fam.names, col, src, checks)
        user_thin = []
        by_src: dict[str, int] = {}
        for L in lines:
            n = len(L.uci)
            if L.stop == "thin" and ((n % 2 == 0) == (col == chess.WHITE)):    # the user was to move
                user_thin.append(f"{L.eco} {L.name}")
            for s in L.steps[L.named:]:
                if s["side"] == "you":
                    by_src[s["source"]] = by_src.get(s["source"], 0) + 1
        out[tag] = {"lines": len(lines), "user_thin": user_thin, "user_plies_by_source": by_src,
                    "plies": [len(L.uci) for L in lines],
                    "replaced": sum(1 for L in lines for s in L.steps if s.get("replaced")),
                    "badges": [(f"{L.eco} {L.name}", L.mistake_ply()) for L in lines if L.mistake_ply() is not None]}
    out["positions"] = len(checks.data)
    out["seconds"] = round(time.time() - t0, 1)
    eng.quit()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--trainer-book", required=True)
    ap.add_argument("--elite-book", required=True)
    ap.add_argument("--explorer-dir", required=True)
    ap.add_argument("--stockfish", default=str(Path(__file__).resolve().parents[2] / "stockfish"
                                               / "stockfish-macos-m1-apple-silicon"))
    ap.add_argument("--engine", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--families", nargs="*")
    ap.add_argument("--json", default=None)
    ap.add_argument("--default-only", action="store_true",
                    help="the engine pass on each opening's default colour only (the side whose move ends its names' start)")
    a = ap.parse_args()
    place = E.place_user(E.user_ratings(Path(a.db)))
    print(f"placement: {place['label']} (bands {place['bands']}, {place['source']})")
    print(f"thresholds: CAP_PLIES {T.CAP_PLIES}, ELITE_MIN {T.ELITE_MIN}, LEVEL_MIN {T.LEVEL_MIN}, STRONG_MIN "
          f"{T.STRONG_MIN}, MIN_LINE_SHARE {T.MIN_LINE_SHARE}, LINES_VERSION {T.LINES_VERSION}")
    t0 = time.time()
    idx = _family(a)
    if a.families:
        idx = [f for f in idx if f.name in a.families]
    print(f"families: {len(idx)} (the trainer's index, {time.time() - t0:.1f} s)")

    # B3: lines per opening before and after merging, plies per line; the threshold swept
    src = sources(a, place, False, False)
    rows = []
    t0 = time.time()
    for f in idx:
        for color, col in COLS.items():
            m = src.memo()
            raw = T.raw_lines(f.names, col, m)
            merged = T.merge(raw)
            rep = T.merge(T.repertoire(raw, col, m, None, {}))
            kept, _cov = T.build(f.names, col, src)
            rows.append((f.name, color, len(f.names), len(f.lines), f"{len(merged)} ({len(rep)} the user's)", len(kept),
                         [len(L.uci) for L in kept], T.names_color(f.names) == col))
    print(f"\nB3, without the engine ({time.time() - t0:.1f} s for every family, both colours):")
    print("family | colour | ECO names | curated before (lines today) | distinct after merging | shown (>= 0.5 %) | "
          "plies median | plies p90 | default colour")
    for r in rows:
        print(f"{r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | "
              f"{statistics.median(r[6]) if r[6] else '-'} | {p90(r[6]) or '-'} | {'yes' if r[7] else ''}")
    dflt = [r for r in rows if r[7]]
    allp = [p for r in dflt for p in r[6]]
    print(f"\nIn each family's default colour ({len(dflt)} families): names {sum(r[2] for r in dflt)}, curated today "
          f"{sum(r[3] for r in dflt)}, distinct after merging {sum(int(str(r[4]).split()[0]) for r in dflt)}, shown {sum(r[5] for r in dflt)}; "
          f"plies per shown line median {statistics.median(allp)}, p90 {p90(allp)} (n {len(allp)}); today's lines "
          f"(the names' own plies) median {statistics.median([len(T._parse(p)) for f in idx for _e, _n, _f, p in f.lines])}")

    print("\nThe threshold swept (default colours, shown lines, without the engine):")
    for em, lm in ((20, 10), (50, 20), (100, 40), (200, 80)):
        T.ELITE_MIN, T.LEVEL_MIN = em, lm
        ps = []
        for f in idx:
            for color, col in COLS.items():
                kept, _ = T.build(f.names, col, src)
                if kept and T.names_color(f.names) == col:
                    ps += [len(L.uci) for L in kept]
        print(f"  ELITE_MIN {em}, LEVEL_MIN {lm}: lines {len(ps)}, plies median {statistics.median(ps)}, p90 {p90(ps)}, "
              f"at the cap {sum(1 for p in ps if p >= T.CAP_PLIES)}")
    T.ELITE_MIN, T.LEVEL_MIN = 50, 20

    ruy = next((f for f in idx if f.name == "Ruy Lopez"), None)
    if ruy is not None:
        kept, cov = T.build(ruy.names, chess.WHITE, src)
        print(f"\nThe Ruy Lopez as White ({len(kept)} lines; the mockup: 25 lines, the Berlin to move 10), root after "
              f"{cov.root} plies:")
        for L in kept:
            print(f"  {100 * L.weight:5.1f}%  {L.eco} {L.name} | {len(L.uci)} plies (to move {(len(L.uci) + 1) // 2}), "
                  f"stop {L.stop} | also {[n for _e, n in L.also]} | {' '.join(L.san)}")

    if a.engine:
        jobs = [(a, place, f.name, c) for f in idx for c, col in COLS.items()
                if not a.default_only or T.names_color(f.names) == col]
        print(f"\nWith the engine: {len(jobs)} jobs ({'each opening in its default colour' if a.default_only else 'both colours'}) "
              f"on {a.workers} workers")
        t0 = time.time()
        res = []
        with get_context("spawn").Pool(a.workers) as pool:
            for k, r in enumerate(pool.imap_unordered(_engine_job, jobs)):
                res.append(r)
                print(f"  [{k + 1}/{len(jobs)}] {r['family']} {r['color']}: {r['positions']} positions, {r['seconds']} s",
                      flush=True)
        print(f"engine pass: {time.time() - t0:.0f} s")
        res.sort(key=lambda r: (r["family"], r["color"]))
        if a.json:
            Path(a.json).write_text(json.dumps(res))
        print("\nB7: lines stopping because the user's moves ran out (before: the elite book only; after: the chain), "
              "and the user's extension plies by source after the chain:")
        print("family | colour | lines before | stopped early before | lines after | stopped early after | "
              "after: user plies by source | moves replaced by the engine check")
        for r in res:
            print(f"{r['family']} | {r['color']} | {r['before']['lines']} | {len(r['before']['user_thin'])} | "
                  f"{r['after']['lines']} | {len(r['after']['user_thin'])} | {r['after']['user_plies_by_source']} | "
                  f"{r['after']['replaced']}")
        tot = {k: sum(len(r[k]['user_thin']) for r in res) for k in ('before', 'after')}
        srcs: dict[str, int] = {}
        for r in res:
            for k, v in r["after"]["user_plies_by_source"].items():
                srcs[k] = srcs.get(k, 0) + v
        print(f"totals: stopped early before {tot['before']}, after {tot['after']}; user plies by source after {srcs}")
        print("\nB8: lines with a badge (the most common reply at the user's level is a mistake), per opening and colour:")
        for r in res:
            if r["after"]["badges"]:
                print(f"  {r['family']} | {r['color']} | {len(r['after']['badges'])} of {r['after']['lines']} | "
                      + "; ".join(f"{n} (ply {p + 1})" for n, p in r["after"]["badges"]))
        print(f"total lines with a badge: {sum(len(r['after']['badges']) for r in res)} of "
              f"{sum(r['after']['lines'] for r in res)}")
        allp = [p for r in res for p in r["after"]["plies"]]
        print(f"plies per line after the chain (both colours): median {statistics.median(allp)}, p90 {p90(allp)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

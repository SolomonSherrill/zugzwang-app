"""ANALYSIS-2 C's agreement check (BRILLIANT.md / CLASSIFICATION.md "ANALYSIS-2: labels on dragged moves and in Analysis"):
a seeded sample of game plies from a copy of the newest backup, each game's own move labelled again through the
dragged-move path (`core/move_labels.label_line`: the position before from the game's stored row, the position after
searched afresh at depth 14 in a new game, brilliant's depth-22 searches run fresh on candidates), against the label the
current classifier gives the stored rows (`labelling.label_game`, the relabel every path uses), by label.

Every item is keyed by platform game id + ply. Usage:
    ZUGZWANG_DB=<copy> .venv/bin/python tools/a2/label_agreement.py <copy.db> <out-prefix> [--n 300] [--seed 20261130] [--jobs 4]
Writes <out-prefix>.out (the table and every disagreement) and <out-prefix>.tsv (every item).
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import random
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

_DB = None
_ENGINE = None
_BOOK = None


def _init(db_path: str) -> None:
    global _DB, _ENGINE, _BOOK
    from zugzwang.core.analysis import configure_engine_for_analysis
    from zugzwang.core.database import Database
    from zugzwang.core.engine_locator import find_stockfish, popen_engine
    from zugzwang.core.openings import OpeningsBook
    _DB = Database(Path(db_path), read_only=True)
    _ENGINE = popen_engine(find_stockfish())
    configure_engine_for_analysis(_ENGINE)
    _BOOK = OpeningsBook()


def _work(item):
    from zugzwang.core import brilliant_backfill as BB
    from zugzwang.core import labelling
    from zugzwang.core import move_labels as ML
    run_id, ply, src, ext = item
    plies, final, ratings = BB.load_run(_DB, run_id)
    relab = labelling.label_game(plies, final, ratings=ratings)
    stored_now = relab[ply].classification
    moves = [p.played_uci for p in plies[:ply + 1]]
    start = plies[0].fen_before
    t0 = time.perf_counter()
    after_lines = ML.search_position(_ENGINE, ML.positions(start, moves)[-1])
    t_search = time.perf_counter() - t0

    def before(j, fen):
        if j == ply:
            return ML.before_from_row(plies[ply])
        if j == ply + 1:
            return {"lines": after_lines}
        return None

    checks: dict = {}
    t_check = 0.0
    for _round in range(8):
        needs = ML.Needs()
        out = ML.label_line(start, moves, ply, before, book_probe=_BOOK.is_book_move,
                            book_open=ML.book_open_after(relab, ply), ratings=ratings, checks=checks,
                            needs=needs, rows_before=relab[:ply])
        if not needs.items:
            break
        t1 = time.perf_counter()
        for k in needs.items:
            if k[:3] in checks:                     # asked twice in one round: searched once
                continue
            if k[0] == "verify":
                r = ML.verification_search(_ENGINE, k[1], k[2])
                checks[k] = r if r is not None else ML.FAILED
            elif k[0] == "deep":                    # BRIL-6: a position D or M asks about
                r = ML.position_search(_ENGINE, k[1])
                checks[k] = r if r is not None else ML.FAILED
            else:
                r = ML.declined_search(_ENGINE, k[1], k[2], k[3])
                checks[k[:3]] = r if r is not None else ML.FAILED
        t_check += time.perf_counter() - t1
    lab = out[0].label if out else None
    # the explanation, when the labels differ: the same path with the stored after-score (ply+1's stored search, or the
    # run's final lines) and the stored depth-22 searches; then with the game's next moves too (J1 reads ply+2)
    why = None
    if lab != stored_now:
        stored_checks = {}
        m = plies[ply]
        if m.verify_depth is not None:
            stored_checks[("verify", m.fen_before, m.played_uci)] = (m.verify_cp, m.verify_mate)
        if getattr(m, "declined_json", None):
            stored_checks[("declined", m.fen_before, m.played_uci)] = __import__("json").loads(m.declined_json)
        for fen, got in __import__("json").loads(getattr(m, "deep_json", None) or "{}").items():
            stored_checks[("deep", fen, "")] = (got[0], got[1])

        def before_stored(j, fen):
            if j < len(plies):
                return ML.before_from_row(plies[j])
            return {"lines": final}
        o1 = ML.label_line(start, moves, ply, before_stored, book_probe=lambda b, mv: plies[ply].is_book,
                           book_open=ML.book_open_after(relab, ply), ratings=ratings, checks=stored_checks,
                           rows_before=relab[:ply])
        full = [p.played_uci for p in plies]
        o2 = ML.label_line(start, full, ply, before_stored, book_probe=lambda b, mv: plies[ply].is_book,
                           book_open=ML.book_open_after(relab, ply), ratings=ratings, checks=stored_checks,
                           rows_before=relab[:ply], label_to=ply + 1)
        l1 = o1[0].label if o1 else None
        l2 = o2[0].label if o2 else None
        if l1 == stored_now and _BOOK.is_book_move(__import__("chess").Board(m.fen_before),
                                                   __import__("chess").Move.from_uci(m.played_uci)) == m.is_book:
            why = "noise: the fresh depth-14 search of the position after (or the depth-22 check) differs"
        elif l1 == stored_now:
            why = "book: the book in use differs from the one the game was analysed with"
        elif l2 == stored_now:
            why = "J1: the stored label reads the mover's next move, which a dragged move does not have"
        else:
            why = f"UNEXPLAINED (stored after-score gives {l1}, with the game's next moves {l2})"
    nxt = plies[ply + 1] if ply + 1 < len(plies) else None
    stored_next = (nxt.score_before_cp, nxt.score_before_mate) if nxt else (
        (final[0].get("cp"), final[0].get("mate")) if final else (None, None))
    fresh = (after_lines[0].get("cp"), after_lines[0].get("mate")) if after_lines else (None, None)
    return {"src": src, "ext": ext, "ply": ply, "run": run_id, "stored": plies[ply].classification,
            "stored_now": stored_now, "dragged": lab, "is_book_stored": plies[ply].is_book,
            "is_book_probe": _BOOK.is_book_move(__import__("chess").Board(plies[ply].fen_before),
                                                __import__("chess").Move.from_uci(plies[ply].played_uci)),
            "after_stored": stored_next, "after_fresh": fresh,
            "j1_possible": ply + 2 < len(plies), "t_search": t_search, "t_check": t_check,
            "checked": bool(checks), "why": why}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    from zugzwang import config as C
    from zugzwang.core.database import Database
    Database(Path(a.db)).close()          # the migrations, on the copy
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT r.id, m.ply, g.source, g.external_id FROM analysis_runs r JOIN games g ON g.id = r.game_id "
        "JOIN move_analyses m ON m.run_id = r.id WHERE r.completed_at IS NOT NULL AND r.engine_name = 'Stockfish' "
        "AND r.depth = ? AND g.external_id IS NOT NULL ORDER BY r.id, m.ply", (C.ANALYSIS_STANDARD_DEPTH,)).fetchall()
    # the deepest-ply rows of a run are fine; one run per game (its latest complete standard run)
    latest = dict(con.execute(
        "SELECT r.game_id, max(r.id) FROM analysis_runs r WHERE r.completed_at IS NOT NULL AND r.engine_name = "
        "'Stockfish' AND r.depth = ? GROUP BY r.game_id", (C.ANALYSIS_STANDARD_DEPTH,)).fetchall())
    keep = set(latest.values())
    rows = [r for r in rows if r[0] in keep]
    sample = random.Random(a.seed).sample(rows, a.n)
    t0 = time.perf_counter()
    with mp.Pool(a.jobs, initializer=_init, initargs=(a.db,)) as pool:
        res = pool.map(_work, sample, chunksize=4)
    wall = time.perf_counter() - t0
    agree = Counter()
    total = Counter()
    agree_raw = Counter()
    total_raw = Counter()
    raw_why = Counter()
    raw_lines = []
    lines = []
    with open(a.out + ".tsv", "w") as f:
        f.write("source\tgame\tply\tstored\tstored_v_now\tdragged\tafter_stored\tafter_fresh\tbook_stored\tbook_probe\n")
        for r in res:
            f.write(f"{r['src']}\t{r['ext']}\t{r['ply']}\t{r['stored']}\t{r['stored_now']}\t{r['dragged']}\t"
                    f"{r['after_stored']}\t{r['after_fresh']}\t{r['is_book_stored']}\t{r['is_book_probe']}\n")
            total[r["stored_now"]] += 1
            if r["dragged"] == r["stored_now"]:
                agree[r["stored_now"]] += 1
            else:
                lines.append(r)
            # against the label stored in the copy (written by the classifier version of the run's last relabel)
            total_raw[r["stored"]] += 1
            if r["dragged"] == r["stored"]:
                agree_raw[r["stored"]] += 1
            else:
                stale = r["stored"] == "book" and not r["is_book_stored"]
                base = "stale book flag" if stale else "version"
                if r["stored"] != r["stored_now"] and r["dragged"] == r["stored_now"]:
                    k = base
                elif r["stored"] != r["stored_now"]:
                    k = base + " and noise"
                else:
                    k = (r["why"] or "").split(":")[0]
                raw_why[k] += 1
                raw_lines.append((r, k))
    with open(a.out + ".out", "w") as f:
        p = lambda *x: print(*x, file=f)   # noqa: E731
        p(f"ANALYSIS-2 C agreement: {a.n} game plies (seed {a.seed}) from {a.db}, {len(rows)} plies in the frame")
        p(f"dragged-move path vs the current classifier on the stored rows; wall {wall:.1f} s, {a.jobs} engines")
        p(f"against the label stored in the copy: agree {sum(agree_raw.values())} of {sum(total_raw.values())}")
        p("label            n  agree")
        for lab, n in total_raw.most_common():
            p(f"  {lab:<12} {n:>4}  {agree_raw[lab]:>4}")
        p("disagreements with the stored label, by explanation: " + ", ".join(f"{k} {v}" for k, v in raw_why.most_common()))
        p("  stale book flag: the row is stored `book` but its stored `is_book` is 0 (no classifier version labels that: "
          "the book flags were rewritten after the label, CLASSIFICATION.md \"Live relabel to version 13\" step 0 counts "
          "6,165 such rows in the 2026-11-27 19:17 backup; a full relabel reprices them); the current classifier on the "
          "same stored rows gives the dragged path's label")
        p("  version: the label stored by classifier version 11 or 12 (the copy's runs) differs from version 13's on the "
          "same stored rows (BOARD-2 E2, ties are best); the dragged path gives version 13's")
        for r, k in raw_lines:
            if k.startswith("version") or k.startswith("stale"):
                p(f"  {r['src']} {r['ext']} ply {r['ply']}: stored {r['stored']}, current classifier on the stored rows "
                  f"{r['stored_now']}, dragged {r['dragged']} ({k})")
        p("")
        p(f"against the current classifier on the stored rows: agree {sum(agree.values())} of {sum(total.values())}")
        p("label            n  agree")
        for lab, n in total.most_common():
            p(f"  {lab:<12} {n:>4}  {agree[lab]:>4}")
        ts = sorted(r["t_search"] for r in res)
        p(f"depth-14 search of the position after (one engine each, {a.jobs} side by side): "
          f"p50 {ts[len(ts)//2]:.2f} s, p95 {ts[int(len(ts)*0.95)]:.2f} s")
        tc = sorted(r["t_check"] for r in res if r["checked"])
        if tc:
            p(f"brilliant checks: {len(tc)} candidates, p50 {tc[len(tc)//2]:.1f} s, max {tc[-1]:.1f} s")
        p("")
        kinds = Counter((r["why"] or "").split(":")[0] for r in lines)
        p("disagreements by explanation: " + ", ".join(f"{k} {v}" for k, v in kinds.most_common()))
        p("")
        p("disagreements (source game ply: stored-now -> dragged; after-score stored vs fresh; book stored/probe; why)")
        for r in lines:
            p(f"  {r['src']} {r['ext']} ply {r['ply']}: {r['stored_now']} -> {r['dragged']}  (raw stored {r['stored']}); "
              f"after {r['after_stored']} vs {r['after_fresh']}; book {r['is_book_stored']}/{r['is_book_probe']}; "
              f"{r['why']}")
    print(open(a.out + ".out").read())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

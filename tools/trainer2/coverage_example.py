"""TRAINER-2 C: the coverage rule's worked example on the Ruy Lopez as White (DESIGN.md "TRAINER-2", the coverage rule).

    .venv/bin/python tools/trainer2/coverage_example.py --db COPY --trainer-book STANDARD.bin --elite-book ELITE.bin \
        --explorer-dir DIR

Reads a copy of the newest backup (the placement; the schedule's Ruy Lopez rows as White), the hosted books and ANALYSIS-1's
explorer files. Prints the tree of the opening's lines from its root with each opponent move's share at the user's level,
each line's own position and weight, and the coverage for the copy's rows and for two constructed sets of learned lines.
No engine. The set drawn: the Ruy Lopez's ECO names (keyed by ECO + name).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402
import chess.polyglot  # noqa: E402

import zugzwang.config as C  # noqa: E402
from zugzwang.core import explorer as E  # noqa: E402
from zugzwang.core import trainer_lines as T  # noqa: E402
from zugzwang.core.openings import build_family_index  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("--db", "--trainer-book", "--elite-book", "--explorer-dir"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    place = E.place_user(E.user_ratings(Path(a.db)))
    out = Path(a.explorer_dir)
    src = T.Sources(elite=T.BookStats(chess.polyglot.open_reader(a.elite_book)),
                    level=T.ExplorerStats([E.ExplorerFile(out / f"zugzwang-explorer-{place['speed']}-{b}.zex")
                                           for b in place["bands"]]))
    fam = next(f for f in build_family_index(chess.polyglot.open_reader(a.trainer_book), C.OPENINGS_ECO_DIR)
               if f.name == "Ruy Lopez")
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    rows = con.execute("SELECT eco, name, state FROM opening_line_schedule WHERE color='white'").fetchall()
    con.close()
    names = {(e, n) for e, n, _f, _p in fam.names}
    mine = {(e, n): s for e, n, s in rows if (e, n) in names}
    lines, cov = T.build(fam.names, chess.WHITE, src, None, {}, set(mine))
    print(f"placement: {place['label']}; the Ruy Lopez as White: {len(lines)} lines, root after {cov.root} plies "
          f"({' '.join(lines[0].san[:cov.root])})")
    print("\nEach line: its weight (games at the root whose opponent moves reach its name's position), its own position "
          "(the first position after an opponent's move that no other line reaches) and the opponent's moves on the way, "
          "each with its share at the node:")
    m = src.memo()
    for L in lines:
        b = chess.Board()
        for u in L.uci[:cov.root]:
            b.push_uci(u)
        steps, p = [], 1.0
        for i in range(cov.root, L.own):
            u = L.uci[i]
            if b.turn == chess.BLACK:
                st = m.cov_stats(b)
                tot = sum(st.values())
                sh = st.get(u, 0) / tot if tot else 1.0
                p *= sh
                steps.append(f"{b.san(chess.Move.from_uci(u))} {100 * sh:.1f}%")
            else:
                steps.append(f"({b.san(chess.Move.from_uci(u))})")
            b.push_uci(u)
        print(f"  {L.eco} {L.name}: weight {100 * L.weight:.1f}%; own position after ply {L.own}; "
              f"{' '.join(steps)} -> {100 * p:.2f}% alone")
    learned = {k for k, s in mine.items() if s == "learned"}
    learning = {k for k, s in mine.items() if s != "learned"}
    print(f"\nThe copy's rows as White in the Ruy Lopez: learned {sorted(n for _e, n in learned)}, learning "
          f"{sorted(n for _e, n in learning)}")
    cl, cb = cov.covered(learned), cov.covered(learned | learning)
    print(f"  Covers {100 * cl:.1f}% of games at your level; the learning part of the bar {100 * (cb - cl):.1f}%")
    by = {L.name: L for L in lines}
    for title, pick in (("the Berlin Defense alone", ["Ruy Lopez: Berlin Defense"]),
                        ("the Berlin and the Morphy Defense", ["Ruy Lopez: Berlin Defense", "Ruy Lopez: Morphy Defense"]),
                        ("every line", list(by))):
        keys = {by[n].key for n in pick if n in by}
        print(f"  learned = {title}: covers {100 * cov.covered(keys):.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

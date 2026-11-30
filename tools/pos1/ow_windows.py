"""POS-1 C: the TIMELINE-1 record on the copy, as the tactics windows of the owner's positions (POSITIONAL.md "Tactics").

    python tools/pos1/ow_windows.py <copy.db> <positions_ow.tsv> <out.tsv> [workers] [--avail <avail.tsv>]

For every complete standard run with current coach moments (TIMELINE-1's corpus pass's selection), the record as the app's
refill computes it (timeline.row_for_run, read-only, no engine); then for each position of positions_ow.tsv the first
offset k (0 <= k < 16) such that an AVAILABLE event of either side stands at ply t + k, or -1. Prints the record's counts.
Unlike TIMELINE-1's pass it does not pause while a gate runs (three runs gate in turn tonight; it uses at most 4 workers).
"""
from __future__ import annotations

import sqlite3
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core import timeline as TL  # noqa: E402
from zugzwang.core.database import Database, standard_run_sql  # noqa: E402
from zugzwang.core.themes import THEMES_VERSION  # noqa: E402

DB = None
WINDOW = 16


def runs(path: str) -> list[tuple]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT r.id, g.external_id
        FROM analysis_runs r JOIN games g ON g.id = r.game_id JOIN coach_moments c ON c.run_id = r.id
        WHERE g.source = 'chesscom' AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND c.coach_version = ? AND c.themes_version = ?
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')})
        ORDER BY r.id""", (CO.COACH_VERSION, THEMES_VERSION)).fetchall()
    con.close()
    return rows


def _init(path: str) -> None:
    global DB
    DB = Database(Path(path), read_only=True)


def one(row):
    run, ext = row
    r = TL.row_for_run(DB, run)
    tl = TL.timeline_from_json(run, r[5], r[6])
    return str(ext), [(e.kind, e.ply, e.side) for e in tl.events]


def main() -> int:
    args = sys.argv[1:]
    avail_out = None
    if "--avail" in args:
        i = args.index("--avail")
        avail_out = args[i + 1]
        del args[i:i + 2]
    sys.argv = [sys.argv[0]] + args
    path, pos, out = sys.argv[1], sys.argv[2], sys.argv[3]
    if Path(path).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    rs = runs(path)
    t0 = time.time()
    avail = defaultdict(set)
    kinds = Counter()
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(path,)) as ex:
        for ext, evs in ex.map(one, rs, chunksize=8):
            for kind, ply, _side in evs:
                kinds[kind] += 1
                if kind == "AVAILABLE":
                    avail[ext].add(ply)
    print(f"TIMELINE_VERSION {TL.TIMELINE_VERSION}: {len(rs)} runs, {time.time() - t0:.0f} s, {workers} workers; events "
          + ", ".join(f"{k} {v:,}" for k, v in sorted(kinds.items())))
    if avail_out:
        with open(avail_out, "w") as fa:
            fa.write("key\tavailable_plies\n")
            for k in sorted(avail):
                fa.write(f"{k}\t{','.join(str(p) for p in sorted(avail[k]))}\n")
    n = hit = 0
    with open(pos) as fi, open(out, "w") as fo:
        head = fi.readline().rstrip("\n").split("\t")
        ix = {h: i for i, h in enumerate(head)}
        fo.write("key\tply\trec\n")
        for line in fi:
            r = line.rstrip("\n").split("\t")
            key, t = r[ix["key"]], int(r[ix["ply"]])
            a = avail.get(key, set())
            k = next((k for k in range(WINDOW) if t + k in a), -1)
            n += 1
            hit += k >= 0
            fo.write(f"{key}\t{t}\t{k}\n")
    print(f"{n:,} owner positions; an AVAILABLE event within 16 plies at {hit:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

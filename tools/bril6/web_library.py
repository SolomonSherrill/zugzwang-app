"""BRIL-6 E5's browser check (tools/bril6/web_relabel.mjs): a library as an older build left it, and what the desktop's relabel makes of it.

    python tools/bril6/web_library.py make <path> <version> [column|none]   # 40 reviewed Lichess games (WEB-0's samples), labelled with the switches off and
                                                                            # stamped <version>; the depth-22 answers the caches hold stored; none: no deep_json column
    python tools/bril6/web_library.py desk <path>                           # the app's own relabel (relabel.relabel_stale) of the file, in place
    python tools/bril6/web_library.py show <path>                           # versions, labels and accuracies as JSON, by game and ply"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from kit import C, L, OLD, cache, sample, switches

import chess

from zugzwang.core import patterns, relabel
from zugzwang.core.classification import CLASSIFIER_VERSION
from zugzwang.core.database import Database


def make(path: Path, version: int, column: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    for f in path.parent.glob(path.name + "*"):
        f.unlink()
    pgns = {g["key"]: g["pgn"] for g in map(json.loads, (OLD / "lichess_samples.jsonl").read_text().splitlines())}
    deep = cache()
    runs = list(sample())
    with_x = [r for r in runs if any(L._fen_after(m.fen_before, m.played_uci) in deep for m in r.plies)]
    runs = (with_x + [r for r in runs if r not in with_x])[:40]
    db = Database(path)
    for n, run in enumerate(runs):
        switches(False)
        rows = L.label_game(run.plies, run.final, ratings=run.ratings)
        for m in rows:
            r = deep.get(L._fen_after(m.fen_before, m.played_uci))
            if r is not None and m.verify_depth is None:
                (m.verify_cp, m.verify_mate), m.verify_depth = L._neg(r["cp"], r["mate"]), C.BRILLIANT_VERIFY_DEPTH
        gid = db.save_game(played_at=f"2026-11-{n % 28 + 1:02d}T10:00:00+00:00", player_color="white", skill_level=0, result="*", termination="normal",
                           move_count=len(rows), pgn=pgns[run.key], final_fen=chess.STARTING_FEN, source="lichess", external_id=run.key.split(":")[-1])
        rid = db.save_analysis_run(game_id=gid, engine_name="Stockfish", depth=14)
        db.complete_analysis_run(rid, {}, white_accuracy=50.0, black_accuracy=50.0, plies=rows, final_lines=run.final)
        patterns.write_facts_for_run(db, rid)
    db._conn.execute("UPDATE analysis_runs SET classifier_version=?", (version,))
    db._conn.execute("UPDATE pattern_facts SET classifier_version=?", (version,))
    db._conn.commit()
    if not column:
        db._conn.execute("ALTER TABLE move_analyses DROP COLUMN deep_json")
        db._conn.commit()
    db._conn.execute("PRAGMA journal_mode=DELETE")
    db.close()


def show(path: Path) -> dict:
    con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    runs = con.execute("SELECT g.external_id, r.id, r.classifier_version, r.white_accuracy, r.black_accuracy, r.payload_json FROM analysis_runs r JOIN games g ON g.id = r.game_id "
                       "WHERE r.completed_at IS NOT NULL ORDER BY g.external_id").fetchall()
    labels = {f"{e} {p}": c for e, p, c in con.execute("SELECT g.external_id, m.ply, m.classification FROM move_analyses m JOIN analysis_runs r ON r.id = m.run_id "
                                                       "JOIN games g ON g.id = r.game_id")}
    facts = con.execute("SELECT classifier_version, count(*) FROM pattern_facts GROUP BY 1").fetchall()
    return {"runs": len(runs), "versions": dict(Counter(str(r[2]) for r in runs)), "accuracy": {r[0]: [r[3], r[4]] for r in runs}, "summary": {r[0]: json.loads(r[5]) for r in runs},
            "labels": labels, "facts": {str(k): v for k, v in facts}, "integrity": con.execute("PRAGMA integrity_check").fetchone()[0], "code": CLASSIFIER_VERSION}


if __name__ == "__main__":
    what, p = sys.argv[1], Path(sys.argv[2])
    if what == "make":
        make(p, int(sys.argv[3]), len(sys.argv) < 5 or sys.argv[4] != "none")
    elif what == "desk":
        Database(p).close()
        relabel.relabel_stale(p)
        con = sqlite3.connect(p)
        con.execute("PRAGMA journal_mode=DELETE")
        con.close()
    else:
        print(json.dumps(show(p)))

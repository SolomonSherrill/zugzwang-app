"""BRIL-5 Q12: with the switches off every label is today's. The first 300 games of the shared copy by sha1("bril5-parity:" + key), every
complete run of each, labelled by the code of the tree given (main's or the branch's) from its stored rows; one line per ply (key, run,
ply, label), its sha256 and the count.

    python -I tools/bril5/parity.py <tree> <copy.db> <set file to write, or -> [all]"""
import hashlib
import json
import multiprocessing as mp
import sqlite3
import sys

TREE, DB, SET = sys.argv[1:4]
sys.path.insert(0, TREE)
from zugzwang.core import classification, labelling  # noqa: E402
from zugzwang.core.database import MoveAnalysis  # noqa: E402

COLS = ("ply, fen_before, played_uci, best_uci, pv_uci, score_before_cp, score_before_mate, score_after_cp, score_after_mate, second_best_uci, "
        "second_best_cp, second_best_mate, classification, is_book, lines_json, after_search_cp, after_search_mate, hard_only_move, "
        "verify_cp, verify_mate, verify_depth, declined_json")
NAMES = [c.strip() for c in COLS.replace("lines_json", "lines").split(",")]


def one(item):
    key, rid, src, pgn, final = item
    con = sqlite3.connect(f"file:{DB}?mode=ro&immutable=1", uri=True)
    plies = []
    for r in con.execute(f"SELECT {COLS} FROM move_analyses WHERE run_id=? ORDER BY ply", (rid,)):
        d = dict(zip(NAMES, r))
        d["lines"] = json.loads(d["lines"]) if d["lines"] else []
        d["best_uci"], d["pv_uci"], d["is_book"] = d["best_uci"] or None, d["pv_uci"] or "", bool(d["is_book"])
        plies.append(MoveAnalysis(**d))
    out = labelling.label_game(plies, json.loads(final) if final else [], ratings=labelling.game_ratings(src, pgn))
    return "".join(f"{key} {rid} {m.ply} {m.classification}\n" for m in out)


if __name__ == "__main__":
    con = sqlite3.connect(f"file:{DB}?mode=ro&immutable=1", uri=True)
    runs = con.execute("SELECT COALESCE(g.external_id, 'app:' || g.id), r.id, g.source, g.pgn, r.final_lines_json FROM analysis_runs r "
                       "JOIN games g ON g.id = r.game_id WHERE r.completed_at IS NOT NULL ORDER BY r.id").fetchall()
    keys = sorted({r[0] for r in runs}, key=lambda k: hashlib.sha1(f"bril5-parity:{k}".encode()).hexdigest())
    if len(sys.argv) < 5:
        keys = keys[:300]
    if SET != "-":
        open(SET, "w").write("".join(k + "\n" for k in keys))
    chosen = set(keys)
    with mp.Pool(3) as pool:
        text = "".join(pool.imap(one, [r for r in runs if r[0] in chosen], chunksize=4))
    print(f"tree classifier version {classification.CLASSIFIER_VERSION}; games {len(keys)}; labels {text.count(chr(10))}; "
          f"sha256 {hashlib.sha256(text.encode()).hexdigest()}")

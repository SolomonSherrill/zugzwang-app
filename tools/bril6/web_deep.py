"""BRIL-6 E2 (R11): what a depth-22 search costs on the website's own engine. The site's full single-threaded build (tools/web0b/full_uci.cjs, the
files the browser loads) at the app's options, on 40 of the positions the catch-up searched on the copy, by sha1("bril6-web:" + FEN), each a new
game; the phone is WEB-0's setting, four times slower (?throttle=4 waits three times what each slice took). Needs desktop/web/public built.

    python tools/bril6/web_deep.py      -> review/scratch/bril6/web_deep.out"""
from __future__ import annotations

import json
import sqlite3
import statistics as st
import sys
import time

from kit import B5, C, OUT, ROOT, WORK, now

import chess
import chess.engine

from zugzwang.core import labelling as L
from zugzwang.core.analysis import configure_engine_for_analysis

LOCK = B5.MAIN / ".work/locks/gate"


def main() -> None:
    con = sqlite3.connect(f"file:{WORK / 'relabel.db'}?mode=ro", uri=True)
    fens, reviews = {}, {}
    for rid, ply, fen, uci, vd, deep, dec in con.execute("SELECT run_id, ply, fen_before, played_uci, verify_depth, deep_json, declined_json FROM move_analyses "
                                                          "WHERE verify_depth IS NOT NULL OR deep_json IS NOT NULL OR declined_json IS NOT NULL"):
        got = list(json.loads(deep or "{}")) + ([L._fen_after(fen, uci)] if vd else []) + [L._fen_after(fen, uci, u) for u in json.loads(dec or "{}")]
        reviews[rid] = reviews.get(rid, 0) + len(got)
        for f in got:
            fens[f] = (rid, ply)
    pick = sorted(fens, key=lambda f: B5.order("bril6-web", f))[:40]
    if LOCK.exists() and "review timing" not in (LOCK / "owner").read_text():
        sys.exit("a gate is running: no timing")
    eng = chess.engine.SimpleEngine.popen_uci(["node", str(ROOT / "tools/web0b/full_uci.cjs"), "single"], timeout=60)
    configure_engine_for_analysis(eng)
    secs, rows = [], []
    for f in pick:
        b = chess.Board(f)
        if b.is_game_over():
            continue
        t = time.monotonic()
        eng.analyse(b, chess.engine.Limit(depth=C.BRILLIANT_VERIFY_DEPTH), multipv=1, game=object())
        secs.append(time.monotonic() - t)
        rows.append(f"{f}\t{secs[-1]:.2f}")
    name = eng.id.get("name")
    eng.quit()
    q = lambda xs, p: sorted(xs)[round(p * (len(xs) - 1))]        # noqa: E731
    per = list(reviews.values())
    out = [f"BRIL-6 E2 ({now()}): {name}, the site's build under Node, one thread, {C.ANALYSIS_HASH_MB} MB hash, depth {C.BRILLIANT_VERIFY_DEPTH}; {len(secs)} positions of the {len(fens)} the stored reviews hold a depth-22 answer for",
           f"seconds a search on this Mac: median {st.median(secs):.2f}, 90th percentile {q(secs, .9):.2f}, most {max(secs):.2f}",
           f"at the phone setting (4x): median {4 * st.median(secs):.1f}, 90th percentile {4 * q(secs, .9):.1f}, most {4 * max(secs):.1f}",
           f"reviews with one: {len(per)} of 4131; searches in such a review: median {st.median(per):.0f}, mean {st.mean(per):.2f}, most {max(per)}",
           f"so such a review costs a phone about {4 * st.mean(secs) * st.mean(per):.0f} s of engine (mean x mean)"]
    print("\n".join(out))
    (OUT / "web_deep.out").write_text("\n".join(out) + "\n\nposition\tseconds\n" + "\n".join(rows) + "\n")


if __name__ == "__main__":
    main()

"""BRIL-6 D: the catch-up on this run's own copy, already relabelled to 16 from its stored rows (cls_v3_relabel.py --write). The app's own
functions (brilliant_backfill.compute_run, apply), two one-thread engines; a depth-22 position the caches hold is answered from them, its
seconds counted. Every label it changes is listed by rule (platform game id and ply).

    python tools/bril6/dryrun.py <copy.db>      -> review/scratch/bril6/catchup.out, catchup.set.txt; .work/xp/BRIL-6/catchup.jsonl"""
from __future__ import annotations

import json
import multiprocessing as mp
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

from kit import B5, C, D5, L, OUT, WORK, cache, now, remember

import chess
import chess.engine

from zugzwang.core import brilliant_backfill as BB
from zugzwang.core.database import Database

DB = Path(sys.argv[1])
_S: dict = {}


class Cached:
    """The engine the catch-up is given: depth 22 from the caches when they hold the position, else the app's engine."""

    def __init__(self):
        self.cache, self.eng, self.new, self.cached_s, self.new_s, self.n22, self.n14 = cache(), None, [], 0.0, 0.0, 0, 0

    def analyse(self, board, limit, *, multipv=None, game=None):
        fen = board.fen()
        deep = limit.depth == C.BRILLIANT_VERIFY_DEPTH
        r = self.cache.get(fen) if deep else None
        if deep:
            self.n22 += 1
        else:
            self.n14 += 1
        if r is None:
            if self.eng is None:
                self.eng = B5.engine()
            t = time.monotonic()
            info = self.eng.analyse(board, limit, multipv=multipv, game=game)
            dt = time.monotonic() - t
            self.new_s += dt
            if not deep:
                return info
            cp, mate = B5._extract_score(info[0], board.turn)
            r = {"fen": fen, "cp": cp, "mate": mate, "pv": [m.uci() for m in info[0].get("pv", [])][:16], "s": round(dt, 3)}
            self.cache[fen] = r
            self.new.append(r)
            return info
        self.cached_s += r["s"]
        score = chess.engine.Mate(r["mate"]) if r["mate"] is not None else chess.engine.Cp(r["cp"])
        return [{"score": chess.engine.PovScore(score, board.turn), "pv": [chess.Move.from_uci(u) for u in r["pv"]]}]


def rule(ma, plies, i, final, ratings) -> str:
    """Which rule gives ply *i* its label, once its searches are stored."""
    rating = None if ratings is None else ratings[0 if " w " in ma.fen_before else 1]
    path = L.brilliant_path(ma, L.after_score(plies, i, final)[:2], rating=rating, verify=L.stored_verify,
                            declined=lambda m, _c: L.stored_declined(m), deep=L.deep_for(ma, L.stored_verify, L.stored_search))
    if path == "threat":
        return "M"
    if path == "eval":
        shape = L.failure_shape(chess.Board(ma.fen_before), chess.Move.from_uci(ma.played_uci))
        return "X" if shape == "exchange" else "BR-F (15's own catch-up)"
    if path == "declined":
        return "BR-H (15's own catch-up)"
    return "D" if path is None else path


def one(run_id: int):
    if "db" not in _S:
        _S["db"], _S["eng"] = Database(DB, read_only=True), Cached()
    db, eng = _S["db"], _S["eng"]
    eng.new, eng.cached_s, eng.new_s, eng.n22, eng.n14 = [], 0.0, 0.0, 0, 0
    loaded = BB.load_run(db, run_id)
    res = BB.compute_run(*loaded, run_id, eng)
    return run_id, res, eng.new, eng.cached_s, eng.new_s, eng.n22, eng.n14


def close(_):
    if _S.get("eng") is not None and _S["eng"].eng is not None:
        _S["eng"].eng.quit()
    time.sleep(0.5)


def main() -> None:
    db = Database(DB)
    con = db._conn
    con.isolation_level = None
    todo = BB.runs_to_backfill(con)
    meta = {r[0]: (str(r[1]) if r[1] else f"local-{r[2]}", r[3]) for r in con.execute(
        "SELECT r.id, g.external_id, g.id, g.player_color FROM analysis_runs r JOIN games g ON g.id = r.game_id")}
    acc = lambda: dict((r[0], r[1:]) for r in con.execute("SELECT id, white_accuracy, black_accuracy FROM analysis_runs"))   # noqa: E731
    acc0, t0 = acc(), time.monotonic()
    totals, n, failed, rows = Counter(), 0, 0, []
    by_kind: Counter = Counter()
    asked_runs = asked_plies = 0
    with mp.get_context("spawn").Pool(2) as pool:
        for rid, res, new, cs, ns, n22, n14 in pool.imap(one, todo, chunksize=4):
            for r in new:
                remember(r)
            totals.update(cached_s=cs, new_s=ns, n22=n22, n14=n14)
            asked_runs += bool(res.candidates)
            asked_plies += len(res.candidates)
            failed += res.failed
            by_kind.update(res.seconds_by_kind)
            old = {r[0]: r[1] for r in con.execute("SELECT ply, classification FROM move_analyses WHERE run_id=?", (rid,))}
            changed = BB.apply(con, res)
            if changed:
                plies, final, ratings = BB.load_run(db, rid)
                for i, ma in enumerate(plies):
                    if old[ma.ply] != ma.classification:
                        key, colour = meta[rid]
                        who = "his" if colour == ("white" if " w " in ma.fen_before else "black") else "opponent's"
                        rows.append({"key": key, "run": rid, "ply": ma.ply, "san": D5.san(ma.fen_before, ma.played_uci), "who": who,
                                     "old": old[ma.ply], "new": ma.classification, "rule": rule(ma, plies, i, final, ratings)})
            n += 1
            if n % 500 == 0:
                print(f"{n}/{len(todo)} runs, {len(rows)} labels changed, {time.monotonic() - t0:.0f} s", flush=True)
        (WORK / "catchup.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        out = [f"BRIL-6 D, the catch-up on {DB.name} ({now()}): {len(todo)} runs read, {asked_runs} with a move to search ({asked_plies} plies), {failed} failed; wall {time.monotonic() - t0:.0f} s, two engines",
               f"searches: {totals['n22']} at depth 22, {totals['n14']} at depth 14 (M1's proof); engine seconds {totals['new_s'] + totals['cached_s']:.0f} "
               f"({totals['new_s']:.0f} run here, {totals['cached_s']:.0f} from the caches, as measured when they were searched)",
               f"labels changed: {len(rows)}"]
        for k, v in sorted(Counter((r["rule"], r["who"], r["old"] + " -> " + r["new"]) for r in rows).items()):
            out.append(f"  {k[0]:26} {k[1]:11} {k[2]:24} {v}")
        out.append(f"by rule: {dict(Counter(r['rule'] for r in rows))}")
        out.append(f"leaving brilliant: {[r for r in rows if r['old'] == 'brilliant']}")
        errs = ("inaccuracy", "mistake", "miss", "blunder")
        out.append(f"error labels touched: {[r for r in rows if r['old'] in errs or r['new'] in errs]}")
        out.append(f"accuracies changed by the catch-up: {sum(1 for k, v in acc().items() if v != acc0[k])}")
        out.append(f"left for a later pass: {len(BB.runs_to_backfill(con))}")
        print("\n".join(out), flush=True)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "catchup.out").write_text("\n".join(out) + "\n")
        (OUT / "catchup.set.txt").write_text("".join(f"{r['rule']}\t{r['key']}\t{r['ply']}\t{r['san']}\t{r['who']}\t{r['old']} -> {r['new']}\n" for r in sorted(rows, key=lambda r: (r["rule"], r["key"], r["ply"]))))
        pool.map(close, range(2), chunksize=1)


if __name__ == "__main__":
    main()

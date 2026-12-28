"""BRIL-5 C, D's dry run, M and X: the figures (BRILLIANT.md "BRIL-5", Q5-Q12), from the scans, the cached depth-22 searches and this run's own
copy at version 15. No engine; the switches are on in this process only.

    python tools/bril5/measure.py [reuse]      (reuse: the label changes of the last run, from changed.jsonl) -> measure.out, changed.jsonl, {d,m,x}.set.txt in review/scratch/bril5/"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from collections import Counter

from common import C, OUT, WORK, Deep, chess
from data import Run, his, lichess, san, show
from deep import after, null_after, picked, rows, wants

from zugzwang.core import classification as K
from zugzwang.core import labelling as L
from zugzwang.core.classification import WPL_EXCELLENT, win_prob
from zugzwang.core.divider import divide, phase_at

RULES = {"D": (True, False, False), "M": (False, True, False), "X": (False, False, True)}
BANDS = ["0-0.02", "0.02-0.05", "0.05-0.10", "0.10-0.20", "over 0.20", "a mate found", "a shorter mate", "hidden by the clamp"]
lines: list[str] = []
_D = None


def p(s=""):
    print(s, flush=True)
    lines.append(s)


def switch(d=False, m=False, x=False):
    K.CONFIRMED_BETTER, C.BRILLIANT_MATE_THREAT, C.BRILLIANT_EXCHANGE_ATTACK = d, m, x


def verify(ma):
    v = L.stored_verify(ma)
    return v if v is not None else L._deep_after(ma, ma.played_uci, _D)


def _init():
    global _D
    _D = Deep()


def one(run: Run) -> list[dict]:
    """Every ply whose label a rule changes: today's label (no switch, the row's stored searches) against each switch alone. The deep
    answers reach only the rule under test: BR-F's own missing searches are answered on X's plies only, so nothing else moves."""
    a_rows = [L.after_score(run.plies, i, run.final)[:2] for i in range(len(run.plies))]
    today = L.label_game(run.plies, run.final, ratings=run.ratings)
    div = divide([q.fen_before.split(" ", 1)[0] for q in run.plies])
    out = []
    for name, sw in RULES.items():
        switch(*sw)
        try:
            v = None
            if name == "X":
                def v(ma):
                    stored = L.stored_verify(ma)
                    if stored is not None:
                        return stored
                    b = chess.Board(ma.fen_before)
                    return verify(ma) if L.failure_shape(b, chess.Move.from_uci(ma.played_uci)) == "exchange" else None
            on = L.label_game(run.plies, run.final, ratings=run.ratings, deep=_D, verify=v)
        finally:
            switch()
        for i, (t, n) in enumerate(zip(today, on)):
            if t.classification == n.classification:
                continue
            ma = run.plies[i]
            white = " w " in ma.fen_before
            mv = chess.Move.from_uci(ma.played_uci)
            r = {"rule": name, "key": run.key, "run": run.run_id, "ply": ma.ply, "i": i, "san": san(ma.fen_before, ma.played_uci),
                 "fen": ma.fen_before, "uci": ma.played_uci, "best": ma.best_uci, "old": t.classification, "new": n.classification,
                 "stored": ma.classification, "before": [ma.score_before_cp, ma.score_before_mate], "after": list(a_rows[i]),
                 "who": "sample" if run.colour is None else "his" if run.colour == ("white" if white else "black") else "opponent",
                 "phase": phase_at(i, *div), "rating": run.rating(i), "piece": chess.piece_name(chess.Board(ma.fen_before).piece_type_at(mv.from_square)),
                 "deep_played": L._deep_after(ma, ma.played_uci, _D), "deep_best": L._deep_after(ma, ma.best_uci, _D) if ma.best_uci else None}
            if name == "M":
                b = chess.Board(ma.fen_before)
                r["hanging"] = [m.uci() for m in L.left_hanging(b, mv) if L.taking_fails(ma, m, _D)]
            if name == "X":
                r["why"] = L.exchange_attack(ma, L.nearly_best_line(ma))
            out.append(r)
    return out


def band(rating) -> str:
    return "no rating" if rating is None else "under 1000" if rating < 1000 else "1000-1399" if rating < 1400 else "1400-1799" if rating < 1800 else "1800+"


def count_c(name: str, scan: dict, D: Deep) -> None:
    p(f"## C. {name}: {scan['games']} games, {scan['plies']} plies (scan {scan['when']}, {scan['seconds']} s)")
    p("the after-score beats the before-score, by gap in win probability and by version 15's label")
    for title, field in (("the played move is not the engine's best (nor tied with it)", "tally"), ("the played move is the engine's best, or tied with it (counted beside, not candidates)", "best_tally")):
        t, who = Counter(), Counter()
        labels: dict[str, Counter] = {}
        for k, n in scan[field].items():
            w, cls, lab = k.split("|")
            t[cls] += n
            who[(cls, w)] += n
            labels.setdefault(cls, Counter())[lab] += n
        p(f"  {title}: {sum(t.values())}")
        for cls in BANDS:
            if t[cls]:
                w = "" if name == "Lichess sample" else f"  (his {who[(cls, 'his')]}, opponents {who[(cls, 'opponent')]})"
                p(f"    {cls:<20}{t[cls]:>6}{w}  {dict(labels[cls].most_common())}")
    p("  the depth-22 check: after the played move and after the engine's best (Q6). 0-0.02: the seeded 50; the next classes: every one; "
      "a shorter mate and hidden by the clamp: not candidates, not searched")
    got: dict[str, Counter] = {}
    seeded = {(r["key"], r["ply"]) for g, r in picked("c") if g == "small"}
    for r in scan["rows"]:
        if "gap" not in r or (r["gap"] == "0-0.02" and (r["key"], r["ply"]) not in seeded):
            continue
        a, b = D.cache.get(after(r, r["uci"])), D.cache.get(after(r, r["best"]))
        c = got.setdefault(r["gap"], Counter())
        if a is None and not chess.Board(after(r, r["uci"])).is_game_over() or b is None and not chess.Board(after(r, r["best"])).is_game_over():
            c["not searched"] += 1
            continue
        pl, be = L._neg(*D(after(r, r["uci"]))), L._neg(*D(after(r, r["best"])))
        c["searched"] += 1
        c["confirmed better"] += L.confirmed_better(pl, be)
        c["the best move better by 0.02"] += L.confirmed_better(be, pl)
        c["the move alone holds 0.02 above the stored before-score"] += win_prob(*pl) - win_prob(*r["before"]) >= WPL_EXCELLENT
    for cls in BANDS:
        if got.get(cls) and got[cls]["searched"]:
            p(f"    {cls:<20}{dict(got[cls])}")
    p()


def dist(rs, f) -> dict:
    return dict(Counter(f(r) for r in rs).most_common())


if __name__ == "__main__":
    t0 = time.monotonic()
    _init()
    scans = {n: json.loads((OUT / f"scan_{n}.jsonl").read_text()) for n in ("his", "lichess") if (OUT / f"scan_{n}.jsonl").exists()}
    p(f"# BRIL-5: the figures, {time.strftime('%Y-%m-%dT%H:%M:%S')}; {len(_D.cache)} positions at depth {C.BRILLIANT_VERIFY_DEPTH}, {_D.seconds:.0f} engine seconds in all")
    p()
    for n, title in (("his", "his library (the newest run of each game)"), ("lichess", "Lichess sample")):
        if n in scans:
            count_c(title, scans[n], _D)
    changed = {}
    old = json.loads((OUT / "changed.jsonl").read_text()) if "reuse" in sys.argv else None
    with mp.Pool(3, initializer=_init) as pool:
        for n, src in (("his", lambda: his(WORK / "relabel.db", newest=False)), ("lichess", lichess)):
            if n not in scans:
                continue
            games, runs, plies, got = set(), 0, 0, []
            for run in src():
                games.add(run.key)
                runs += 1
                plies += len(run.plies)
            if old:
                got = old[n]
            else:
                for r in pool.imap(one, src(), chunksize=8):
                    got += r
            changed[n] = got
            title = "his library, every complete run of this run's copy at version 15" if n == "his" else "the Lichess sample"
            p(f"## {title}: {len(games)} games, {runs} runs, {plies} plies")
            for rule in RULES:
                rs = [r for r in got if r["rule"] == rule]
                scanned = scans[n]["rows"]
                cands = [r for r in scanned if (rule == "D" and "d" in r) or (rule == "M" and r.get("m") == "threat") or (rule == "X" and "x" in r)]
                p(f"  {rule}: {len(cands)} candidates (the newest runs); {len(rs)} labels change"
                  + (f", one label per {len(games) / len(rs):.1f} games (they fall in {len({r['key'] for r in rs})} games)" if rs else ""))
                if not rs:
                    continue
                p(f"    old -> new: {dist(rs, lambda r: r['old'] + ' -> ' + r['new'])}")
                if n == "his":
                    p(f"    by mover: {dist(rs, lambda r: r['who'])}")
                p(f"    by phase: {dist(rs, lambda r: r['phase'])}; by piece moved: {dist(rs, lambda r: r['piece'])}; by rating: {dist(rs, lambda r: band(r['rating']))}")
                if rule == "X":
                    p(f"    by reason: {dist(rs, lambda r: r['why'])}")
                p(f"    leaving brilliant: {sum(r['old'] == 'brilliant' for r in rs)}")
            p(f"  the scan's funnels: M {scans[n]['m_funnel']}; X {scans[n]['x_funnel']}")
            p()
    allrows = rows("his") + rows("lichess")
    todo = picked("c") + picked("mx")
    need = {(r["who"] == "sample", r["key"]) for _, r in todo}
    runs = {(x.colour is None, x.key): x for src in (lambda: his(WORK / "relabel.db"), lichess) for x in src() if (x.colour is None, x.key) in need}
    missing = Counter(g for g, r in todo if wants(g, r, runs, _D))
    p(f"candidates for which the rule asks a search that is not there (D, M, X, and the two samples): {dict(missing) or 'none'}")
    nul = [r for g, r in picked("mx") if g == "null"]
    hit = [r for r in nul if (_D.cache[null_after(r)]["mate"] or 0) > 0]
    p(f"beside M (not built): of a seeded {len(nul)} moves that leave a piece hanging with no mate in one threatened, a depth-22 search with the opponent's turn "
      f"passed finds a longer mate in {len(hit)}")
    x3 = [r for r in allrows if "x3" in r]
    held = [r for r in x3 if after(r, r["uci"]) in _D.cache
            and win_prob(*r["before"]) - win_prob(*L._neg(*_D(after(r, r["uci"])))) <= WPL_EXCELLENT]
    p(f"beside X (not built): read three plies in (the move, the reply, the mover's next move) instead of five, {len(x3)} more exchanges are down and go after the king; "
      f"{len(held)} hold at depth 22: " + "; ".join(f"{r['key']} {r['ply']} {r['san']} ({r['who']}, {r['label']})" for r in held))
    p(f"{time.monotonic() - t0:.0f} s")
    for rule in RULES:
        rs = [r for n in changed for r in changed[n] if r["rule"] == rule]
        (OUT / f"{rule.lower()}.set.txt").write_text("".join(
            f"{r['key']} {r['ply']} {r['san']} | {r['who']} | {r['old']} -> {r['new']} | {show(*r['before'])} -> {show(*r['after'])} | "
            f"depth 22 {show(*r['deep_played']) if r['deep_played'] else '-'} against {show(*r['deep_best']) if r['deep_best'] else '-'}\n" for r in rs))
    (OUT / "measure.out").write_text("\n".join(lines) + "\n")
    (OUT / "changed.jsonl").write_text(json.dumps(changed))

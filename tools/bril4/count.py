"""BRIL-4B C (BRILLIANT.md "BRIL-4B", Q6): the two rules counted on all his games (the copy), each alone and both together.

Every complete run of the copy, both players' moves. A ply can change label only where its two top gates (the mate gate and the
ceiling, the only code the switches reach) decide differently with the switch on: **the candidates**. Every run holding a
candidate is labelled from its stored rows as the relabel does (`label_game`, the game's ratings) with the switches off and on,
and every ply of it compared; a run with none cannot differ. BR-F's and BR-H's searches are read from the row, else from this
run's cache; a search a switched-on pass asks on a candidate and neither holds is run once at depth 22 with
`brilliant_backfill`'s own search functions (one engine, one thread: an eighth of 10 cores; its PID in .work/bril4b/pids.txt),
cached in .work/bril4b/searches.json, before the runs are labelled (the asks are collected by `brilliant_path`
on each candidate under its configuration, as `label_ply` calls it). A search the off pass asks and the copy lacks is counted, never
run (the app's backfill does those; such a ply's gates agree, so both passes read the same nothing).

    ZUGZWANG_DB=<copy> ZUGZWANG_DATA_DIR=<tmp> python tools/bril4/count.py <out prefix> [<named key> <ply>]

The named case (19. Bd6) is keyed in BRILLIANT.md "BRIL-4"; its key goes on the command line, not in this published file.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.bril4 import common as CM  # noqa: E402

import chess  # noqa: E402

from zugzwang import config as C  # noqa: E402
from zugzwang.core import brilliant_backfill as BF  # noqa: E402
from zugzwang.core import labelling as L  # noqa: E402
from zugzwang.core.classification import WPL_EXCELLENT, win_prob  # noqa: E402
from zugzwang.core.database import Database  # noqa: E402
from zugzwang.core.divider import divide, phase_at  # noqa: E402

CONFIGS = {"1": (True, False), "2": (False, True), "12": (True, True)}
NAMES = {"1": "rule 1 alone (BRILLIANT_MATE_IS_THE_MOVE)", "2": "rule 2 alone (BRILLIANT_CEILING_WITHOUT_MOVE)",
         "12": "both rules"}
CACHE = Path(os.environ["ZUGZWANG_DATA_DIR"]).parent / "searches.json"
ADDED = ("landing", "eval", "declined")


def switches(one: bool, two: bool) -> None:
    C.BRILLIANT_MATE_IS_THE_MOVE = one
    C.BRILLIANT_CEILING_WITHOUT_MOVE = two


def top_blocks(ma, rating) -> bool:
    """brilliant_path's two top gates under the current switches (the code it runs, in its order)."""
    if L.mate_is_the_move(ma):
        return False
    if ma.score_before_mate is not None and ma.score_before_mate > 0:
        return True
    c_cp, c_mate = L.ceiling_score(ma)
    return L.bound_win_prob(c_cp, c_mate, rating) > C.BRILLIANT_MAX_WP_BEFORE


class Searches:
    """The providers: the row's stored search, else the cache; a miss is recorded (with the ply's key) and reads None."""

    def __init__(self):
        self.cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
        self.missing: list[tuple] = []
        self.ctx = None              # (run key, ply) of the ply being labelled

    def verify(self, m):
        v = L.stored_verify(m)
        if v is not None:
            return v
        r = self.cache.get(f"verify|{m.fen_before}|{m.played_uci}")
        if r is None:
            self.missing.append(("verify", m.fen_before, m.played_uci, None, m.ply))
            return None
        return tuple(r)

    def declined(self, m, caps):
        d = L.stored_declined(m)
        if d is not None:
            return d
        r = self.cache.get(f"declined|{m.fen_before}|{m.played_uci}")
        if r is None:
            self.missing.append(("declined", m.fen_before, m.played_uci, tuple(caps), m.ply))
            return None
        return r


def rest(ma, line, after, rating, S: Searches) -> str:
    """brilliant_path's gates after the top two, in its order, with the providers: the path met or the first gate failed."""
    if L.bound_win_prob(ma.score_before_cp, ma.score_before_mate, rating) < C.BRILLIANT_MIN_WP_BEFORE:
        return "fails X1b (floor)"
    a_cp, a_mate = after
    if L._scored(a_cp, a_mate) and L._scored(ma.score_before_cp, ma.score_before_mate) and \
            win_prob(ma.score_before_cp, ma.score_before_mate) - win_prob(a_cp, a_mate) > WPL_EXCELLENT:
        return "fails X1c (cost)"
    board = chess.Board(ma.fen_before)
    if board.legal_moves.count() < C.BRILLIANT_MIN_LEGAL:
        return "fails B2/BR-D (legal moves)"
    move = chess.Move.from_uci(ma.played_uci)
    if L.captures_the_forker(board, move):
        return "fails D2 (captures the forker)"
    if not L.net_on_landing(board, move) < 0:
        return "fails B3 (no material offered on landing)"
    if not L.offers_a_piece(board, move):
        return "fails B3 (a pawn, not a piece)"
    if L.immune_behind_a_pin(board, move):
        return "fails X1a (immune behind a pin)"
    pos = board.copy(stack=False)
    pos.push(move)
    takes = [m for m in pos.legal_moves if m.to_square == move.to_square]
    if not takes or L._holds_after_reply(pos, max(takes, key=lambda m: L.see(pos, m)), 1.0) is None or \
            L.taking_it_fails_in_line(replace(ma, pv_uci=" ".join(line))):
        return "landing"
    if C.BRILLIANT_EVAL_SOUND and L.eval_sound_candidate(ma, line, (a_cp, a_mate)):
        v = S.verify(ma)
        if v is None:
            return "needs a search (BR-F), none run"
        return "eval" if L.eval_holds(ma, v) else "fails BR-F (the depth-22 search does not hold)"
    if C.BRILLIANT_DECLINED and L.declined_candidate(ma, line, (a_cp, a_mate)):
        caps = [m.uci() for m in L.offered_captures(board, move)]
        res = S.declined(ma, caps)
        v = S.verify(ma)
        if res is None or v is None:
            return "needs a search (BR-H), none run"
        if L.taking_loses((a_cp, a_mate), res, caps) and L.eval_holds(ma, v):
            return "declined"
        return "fails BR-H (taking does not lose, or the search does not hold)"
    return "fails B4/B4b/BR-F/BR-H (taking is not shown to fail)"


def label(plies, final, ratings, S: Searches, one: bool, two: bool):
    switches(one, two)
    try:
        return L.label_game(plies, final, ratings=ratings, verify=S.verify, declined=S.declined)
    finally:
        switches(False, False)


def main(prefix: str, named: tuple[str, int] | None = None) -> None:
    # BRIL-4B's count measures what the two rules add over version 14's gates: both off as its baseline (SHIP-1 B ships them on, version 15)
    switches(False, False)
    t0 = time.monotonic()
    load0 = CM.load()
    db = Database(Path(os.environ["ZUGZWANG_DB"]), read_only=True)
    runs = db._conn.execute("SELECT r.id, g.external_id, g.id, g.source, g.pgn, r.final_lines_json, r.depth, g.player_color"
                            " FROM analysis_runs r JOIN games g ON g.id = r.game_id WHERE r.completed_at IS NOT NULL"
                            " ORDER BY r.id").fetchall()
    n_plies = 0
    cand: dict[str, dict] = {k: {} for k in CONFIGS}       # config -> {(rid, i): (key, ...)}
    removed_gate: dict[str, list] = {k: [] for k in CONFIGS}
    loaded: dict[int, tuple] = {}
    for rid, ext, gid, source, pgn, final, depth, colour in runs:
        key = str(ext) if ext else f"local-{gid}"
        plies = db.load_move_analyses(rid)
        n_plies += len(plies)
        ratings = L.game_ratings(source, pgn)
        hit = False
        for i, ma in enumerate(plies):
            if not ma.played_uci or not ma.fen_before or L.nearly_best_line(ma) is None:
                continue
            white = chess.Board(ma.fen_before).turn == chess.WHITE
            rating = None if ratings is None else ratings[0 if white else 1]
            off = top_blocks(ma, rating)
            for k, (one, two) in CONFIGS.items():
                switches(one, two)
                on = top_blocks(ma, rating)
                switches(False, False)
                if off and not on:
                    cand[k][(rid, i)] = key
                    hit = True
                elif on and not off:
                    removed_gate[k].append((key, ma.ply))
                    hit = True
        if hit:
            loaded[rid] = (key, plies, json.loads(final) if final else [], ratings, depth, colour)
    t_scan = time.monotonic() - t0

    S = Searches()
    searched: list[tuple] = []
    search_secs = 0.0

    def run_passes(rids):
        res = {}
        for rid in rids:
            key, plies, final, ratings, depth, colour = loaded[rid]
            S.missing.clear()
            off = label(plies, final, ratings, S, False, False)
            off_missing = list(S.missing)
            ons = {}
            on_missing = {}
            for k, (one, two) in CONFIGS.items():
                if not any(r == rid for (r, _i) in cand[k]) and not any(kk == key for kk, _p in removed_gate[k]):
                    continue
                S.missing.clear()
                ons[k] = label(plies, final, ratings, S, one, two)
                on_missing[k] = list(S.missing)
            res[rid] = (off, off_missing, ons, on_missing)
        return res

    # the searches a switched-on pass asks on its candidates and neither the row nor the cache holds: brilliant_path on each
    # candidate under its configuration, as label_ply calls it (the depth-14 after-score, the mover's rating)
    # repeated until nothing new is asked: BR-H asks its capture searches first and the verification only when they show
    # taking loses, so one search can lead to the next
    load_s0 = CM.load()
    eng = None
    rounds = 0
    try:
        while True:
            todo = {}
            for k, (one, two) in CONFIGS.items():
                for (rid, i) in sorted(cand[k]):
                    _key, plies, final, ratings, _depth, _colour = loaded[rid]
                    ma = plies[i]
                    rating = None if ratings is None else ratings[0 if chess.Board(ma.fen_before).turn == chess.WHITE else 1]
                    a_cp, a_mate, _src = L.after_score(plies, i, final)
                    S.missing.clear()
                    switches(one, two)
                    try:
                        L.brilliant_path(ma, (a_cp, a_mate), rating=rating, verify=S.verify, declined=S.declined)
                    finally:
                        switches(False, False)
                    for kind, fen, uci, caps, _ply in S.missing:
                        todo.setdefault((kind, fen, uci), (caps, rid))
            S.missing.clear()
            if not todo:
                break
            rounds += 1
            if eng is None:
                eng = CM.engine()
            for (kind, fen, uci), (caps, rid) in sorted(todo.items(), key=lambda kv: (kv[1][1], kv[0])):
                ts = time.monotonic()
                if kind == "verify":
                    S.cache[f"verify|{fen}|{uci}"] = list(BF.verification_search(eng, fen, uci))
                else:
                    S.cache[f"declined|{fen}|{uci}"] = BF.declined_search(eng, fen, uci, list(caps))
                dt = time.monotonic() - ts
                search_secs += dt
                searched.append((loaded[rid][0], kind, fen, uci, len(caps) if caps else 1, dt))
                CACHE.write_text(json.dumps(S.cache, indent=1, sort_keys=True))
    finally:
        if eng is not None:
            eng.quit()
    t1 = time.monotonic()
    results = run_passes(list(loaded))
    t_label = time.monotonic() - t1
    load_s1 = CM.load()

    # the tallies
    out_lines = []
    sets = {}
    rows_json = {}
    defects = []
    off_missing_n = sum(len(v[1]) for v in results.values())
    on_missing_cand = sum(1 for rid, v in results.items() for k, miss in v[3].items() for m in miss
                          if any((rid, i) in cand[k] and loaded[rid][1][i].ply == m[4] for i in range(len(loaded[rid][1]))))
    for k in CONFIGS:
        tally = Counter()
        added = []
        for (rid, i), key in sorted(cand[k].items()):
            _key, plies, final, ratings, depth, colour = loaded[rid]
            off, _om, ons, _onm = results[rid]
            ma = plies[i]
            white = chess.Board(ma.fen_before).turn == chess.WHITE
            rating = None if ratings is None else ratings[0 if white else 1]
            switches(*CONFIGS[k])
            try:
                a_cp, a_mate, _ = L.after_score(plies, i, final)
                outcome = rest(ma, L.nearly_best_line(ma), (a_cp, a_mate), rating, S)
            finally:
                switches(False, False)
            tally[outcome] += 1
            got_on, got_off = ons[k][i].classification, off[i].classification
            if (outcome in ADDED) != (got_on == "brilliant" and got_off != "brilliant"):
                tally[f"(note) path {outcome} but label {got_off} -> {got_on}"] += 1
            if got_on == "brilliant" and got_off != "brilliant":
                div = divide([p.fen_before.split(" ", 1)[0] for p in plies])
                b = chess.Board(ma.fen_before)
                num = f"{b.fullmove_number}." if white else f"{b.fullmove_number}..."
                mover = "white" if white else "black"
                added.append(dict(key=key, ply=ma.ply, run=rid, move=num + b.san(chess.Move.from_uci(ma.played_uci)),
                                  phase=phase_at(i, *div), depth=depth, path=outcome, off_label=got_off,
                                  mover=mover, owner_moved=(colour == mover), rating=rating))
        # any other label change in these runs is a defect
        for rid, (off, _om, ons, _onm) in results.items():
            if k not in ons:
                continue
            for a, b_ in zip(off, ons[k]):
                if a.classification != b_.classification and b_.classification != "brilliant":
                    defects.append((k, loaded[rid][0], a.ply, a.classification, b_.classification))
                elif a.classification == "brilliant" and b_.classification != "brilliant":
                    defects.append((k, loaded[rid][0], a.ply, a.classification, b_.classification))
        sets[k] = added
        out_lines.append(f"## {NAMES[k]}: {len(cand[k])} candidates; brilliants added {len(added)}")
        for name, v in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0])):
            out_lines.append(f"  {v:5d}  {name}")
        out_lines.append(f"  gate verdicts that newly block (on, not off): {len(removed_gate[k])}")
        out_lines.append(f"  by phase (added): {dict(sorted(Counter(r['phase'] for r in added).items()))}")
        per_game = Counter(r["key"] for r in added)
        out_lines.append(f"  games with one or more: {len(per_game)}; most in one game: {max(per_game.values()) if per_game else 0}")
        out_lines.append(f"  by mover (added): his {sum(r['owner_moved'] for r in added)}, his opponents' "
                         f"{sum(not r['owner_moved'] for r in added)}")
        out_lines.append("  (key ply move | phase | run depth | path | label off)")
        out_lines += [f"  {r['key']} {r['ply']} {r['move']} | {r['phase']} | {r['depth']} | {r['path']} | {r['off_label']}"
                      for r in added]
        out_lines.append("")
        rows_json[k] = added
    s = {k: {(r["key"], r["ply"]) for r in v} for k, v in sets.items()}
    head = [f"# BRIL-4B C: the two rules counted on the copy, {time.strftime('%Y-%m-%dT%H:%M:%S')}; {time.monotonic() - t0:.1f} s in all,"
            f" one process; load {load0} before, {CM.load()} after",
            f"runs {len(runs)}; plies {n_plies}; runs holding a candidate under any configuration {len(loaded)}"
            f" (scan {t_scan:.1f} s; labelling {t_label:.1f} s)",
            f"depth-22 searches run (asked by a switched-on pass on a candidate, none stored): {len(searched)} "
            f"({sum(n for *_x, n, _d in searched)} positions; {rounds} rounds of asks), {search_secs:.1f} s, one engine, one thread "
            f"(load {load_s0} before, {load_s1} after)"]
    head += [f"  search: {kk} {kind} {uci} positions {n} {d:.1f} s" for kk, kind, _f, uci, n, d in searched]
    head += [f"searches the off pass asks in the runs labelled (those holding a candidate) that the copy lacks (counted, not run;"
             f" the app's backfill does these): {off_missing_n}",
             f"searches a switched-on pass still lacks on a candidate after the searches: {on_missing_cand}",
             f"label changes other than an addition to brilliant (defects): {len(defects)}"]
    head += [f"  DEFECT {d}" for d in defects]
    head += ["candidates = plies nearly best (B1) that today's mate gate or ceiling blocks and the configuration lets through", ""]
    tail = [f"## overlaps (added): 1 and 2 {len(s['1'] & s['2'])}; 1 or 2 {len(s['1'] | s['2'])}; both rules on {len(s['12'])};"
            f" both-on equals 1 or 2: {s['12'] == (s['1'] | s['2'])}"]
    if named is not None:       # the owner's named case, keyed on the command line (no game id in a published file)
        nk, np_ = named
        tail.append(f"## 19. Bd6 ({nk} ply {np_}): rule 1 "
                    f"{'added' if any(r['key'] == nk and r['ply'] == np_ for r in rows_json['1']) else 'not added'}; rule 2 "
                    f"{'added' if any(r['key'] == nk and r['ply'] == np_ for r in rows_json['2']) else 'not added'}")
    text = "\n".join(head + out_lines + tail) + "\n"
    Path(prefix + ".out").write_text(text)
    for k in CONFIGS:
        Path(f"{prefix}.{k}.set.txt").write_text("".join(f"{r['key']} {r['ply']}\n" for r in rows_json[k]))
    Path(prefix + ".json").write_text(json.dumps(rows_json, indent=1))
    print(text)


if __name__ == "__main__":
    main(sys.argv[1], (sys.argv[2], int(sys.argv[3])) if len(sys.argv) > 3 else None)

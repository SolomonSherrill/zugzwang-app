"""COST-2: today's card, the lines and their reads for every move of his in M, G, C or L (EXPLANATIONS.md "COST-2", Q1-Q3, Q7,
Q10, Q12, Q15).

    python tools/cost2/seed.py                                                    # the depth-18 reads COST-1 made, by end position
    python tools/cost2/run.py --out .work/cost2/items.jsonl                       # every game in the copy (D)
    python tools/cost2/run.py --half A --games 60 --out .work/cost2/sampleA.jsonl # a seeded sample of half A's games

Stockfish 18 in at most 5 worker processes (Q15), each with one engine (nice 5), its process ID appended to .work/cost2/pids.txt.
Two reads, both cached by position within a worker: the whole line's end read (COST-1's P6: depth 18, 16 MB, one thread, 20 s cap)
where an event of the whole line or the cut one needs a score, seeded from COST-1's reads; and CHECK-2's stable read (depth 22, 64 MB,
one thread, 60 s cap) where Q7's forecast needs one under any of the switch steps H, HT, HTK, HTKS, HTKSP. One JSON line per item;
every event and sentence is derived from it later with no engine (cards.py).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.cost2 import common as C  # noqa: E402

MISTAKES = frozenset({"mistake", "blunder"})
GOOD = frozenset({"best", "excellent", "great", "brilliant"})
BAD = frozenset({"inaccuracy", "mistake", "miss", "blunder"})
NOT_PUNISHED = BAD
STEPS = ("H", "HT", "HTK", "HTKS", "HTKSP")
SEED = C.DATA / "end18_seed.json"

_ENGINE = None
_C18: dict = {}
_C22: dict = {}
_STATS = {"read18": 0, "seeded18": 0, "read22": 0}


def _init() -> None:
    global _ENGINE
    os.nice(5)
    import chess.engine
    _ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _ENGINE.configure({"Threads": 1, "Hash": 16})
    if SEED.exists():
        _C18.update({k: tuple(v) for k, v in json.load(open(SEED)).items()})
    with open(C.PIDS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} run.py worker {os.getpid()} stockfish {_ENGINE.transport.get_pid()}\n")


def _search(board, depth: int, hash_mb: int, seconds: float):
    import chess.engine
    if hash_mb != 16:
        _ENGINE.configure({"Hash": hash_mb})
    try:
        info = _ENGINE.analyse(board, chess.engine.Limit(depth=depth, time=seconds), game=object())
    finally:
        if hash_mb != 16:
            _ENGINE.configure({"Hash": 16})
    s = info["score"].relative
    return s.score(), s.mate()


def read18(board):
    k = board.fen()
    if k in _C18:
        _STATS["seeded18"] += 1
        return _C18[k]
    from tools.cost1 import events as EV1
    _C18[k] = _search(board, EV1.END_DEPTH, EV1.END_HASH_MB, EV1.END_SECONDS)
    _STATS["read18"] += 1
    return _C18[k]


def read22(board):
    from zugzwang.core import line_check as LC
    k = board.fen()
    if k not in _C22:
        _C22[k] = _search(board, LC.STABLE_DEPTH, LC.STABLE_HASH_MB, LC.STABLE_SEARCH_SECONDS)
        _STATS["read22"] += 1
    return _C22[k]


def x_view(board, x: bool, cp, mate) -> float | None:
    if mate is not None:
        v = float("inf") if mate > 0 else float("-inf")
    elif cp is None:
        return None
    else:
        v = cp / 100.0
    return v if board.turn == x else -v


def _j(v):
    return None if v is None else (v if abs(v) != float("inf") else (1e9 if v > 0 else -1e9))


def end_sc(line, reader) -> tuple[float | None, str | None]:
    b = line.end
    if b.is_checkmate():
        return (float("-inf") if b.turn == line.x else float("inf")), "board"
    if b.is_stalemate():
        return 0.0, "board"
    cp, mate = reader(b)
    return x_view(b, line.x, cp, mate), "search"


def his_plies(g) -> list[dict]:
    import chess
    from tools.cost2 import common as CC
    if g.player not in ("white", "black"):
        return []
    want = chess.WHITE if g.player == "white" else chess.BLACK
    phases = g.phases()
    out = []
    for i, m in enumerate(g.plies):
        if m.is_book or not m.played_uci or chess.Board(m.fen_before).turn != want:
            continue
        prev = g.plies[i - 1] if i > 0 else None
        prev_label = prev.classification if prev is not None else None
        kinds = []
        if m.classification in MISTAKES:
            kinds.append("M")
        if prev_label in MISTAKES and m.classification in NOT_PUNISHED:
            kinds.append("C")
        if m.classification in GOOD:
            kinds.append("G")
        if m.classification in BAD:
            kinds.append("L")
        if not kinds:
            continue
        out.append({"key": g.key, "ply": m.ply, "i": i, "phase": phases[i], "half": CC.half(g.key), "label": m.classification,
                    "colour": g.player, "prev_label": prev_label, "prev_uci": prev.played_uci if prev is not None else None,
                    "prev_fen": prev.fen_before if prev is not None else None, "kinds": kinds})
    return out


def game_items(row) -> list[dict]:
    try:
        return _game_items(row)
    except Exception as e:  # noqa: BLE001  (counted, never hidden)
        import traceback
        return [{"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-800:], "key": str(row[2])}]


def _game_items(row) -> list[dict]:
    from tools.cost1 import population as PO
    from tools.cost2 import cards as CA
    from tools.cost2 import events as EV
    from tools.why0 import common as W
    from zugzwang.core.move_effects import line as ML
    from zugzwang.core.review_extras import phase_of_plies
    g = W.owner_game(row, C.COPY)
    rows = g.rows
    by_ply = {m.ply: m for m in g.plies}
    plies = sorted(by_ply)
    app_phase = phase_of_plies([by_ply[p].fen_before for p in plies])
    out = []
    for it in his_plies(g):
        t0 = time.time()
        m = by_ply[it["ply"]]
        try:
            sentence, source = PO.today(g, rows, m)
        except Exception as e:  # noqa: BLE001
            sentence, source = None, f"error: {type(e).__name__}"
        drop = PO.drop_pawns(m)
        it.update({"today": sentence, "today_source": source, "drop": drop, "fen": m.fen_before, "uci": m.played_uci,
                   "best_uci": m.best_uci, "depth": g.depth, "score_before": [m.score_before_cp, m.score_before_mate],
                   "score_after": [m.score_after_cp, m.score_after_mate]})
        if "M" in it["kinds"]:
            it["m_kind"] = "no_card" if not sentence else ("under" if PO.under_explained(sentence, drop) else "explained")
        if "L" in it["kinds"]:
            ph = app_phase[plies.index(it["ply"])]
            after = ML.stored_after(by_ply, it["ply"], g.final_lines)
            eff = None
            if after and ML.shown_in(ph):
                eff = ML.voiced(ML.move_line(m.fen_before, m.played_uci, after, ph, ML.prev_capture_on(by_ply, it["ply"]),
                                             sentence is not None), m.fen_before, g.player)
            it["effect"] = eff
            it["effect_phase"] = ph
            it["today_line"] = eff if ML.shown_for(m.classification) else None
        lines = PO.lines_for(g, rows, m)
        roles = set()
        if ("M" in it["kinds"] and it["m_kind"] != "explained") or "L" in it["kinds"] or "C" in it["kinds"]:
            roles |= {"punish", "missed"}
        if "G" in it["kinds"]:
            roles.add("own")
        it["lines"] = {}
        for role in sorted(roles):
            ln = lines.get(role)
            if ln is None:
                continue
            lj = {"root": ln.root_fen, "ucis": [mv.uci() for mv in ln.moves], "x": "white" if ln.x else "black",
                  "sc": None, "sc_how": None, "stable": None}
            if ln.moves:
                c, _f = EV.cut(ln)
                if EV.needs_read(ln, EV.cut_line(ln, c)):
                    sc, how = end_sc(ln, read18)
                    lj["sc"], lj["sc_how"] = _j(sc), how
            it["lines"][role] = lj
        # Q7: the stable read where a forecast needs one, under any switch step
        for role in list(it["lines"]):
            if role == "own" or not it["lines"][role]["ucis"]:
                continue
            need = False
            for step in STEPS:
                sw = frozenset(step)
                R = CA.reads(it, sw)
                kinds = [k for k in it["kinds"] if k in ("M", "C", "L")]
                for k in kinds:
                    if k == "C" and role != "missed":
                        continue
                    a = CA.analyse({**it, "_kind": k}, role, R, sw)
                    if a.get("needs_stable"):
                        need = True
                if need:
                    break
            if need:
                ln = lines[role]
                sc, how = end_sc(ln, read22)
                it["lines"][role]["stable"] = _j(sc)
        it["seconds"] = round(time.time() - t0, 4)
        out.append(it)
    if out:
        out[-1]["_stats"] = dict(_STATS)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--half", choices=("A", "B"))
    ap.add_argument("--games", type=int)
    ap.add_argument("--workers", type=int, default=C.WORKERS)
    a = ap.parse_args()
    from tools.why0 import common as W
    C.refuse_live(C.COPY)
    C.DATA.mkdir(parents=True, exist_ok=True)
    runs = W.owner_runs(C.COPY)
    if a.half:
        want = 0 if a.half == "A" else 1
        runs = [r for r in runs if C.half(f"friends:{r[2]}" if r[3] == "friends" else str(r[2])) == want]
        runs.sort(key=lambda r: C.sha(f"cost2-game:{r[2]}"))
    if a.games:
        runs = runs[: a.games]
    load0 = C.load_avg()
    t0 = time.time()
    n = errors = 0
    stats = {"read18": 0, "seeded18": 0, "read22": 0}
    ex = ProcessPoolExecutor(min(a.workers, C.WORKERS), initializer=_init)
    try:
        with open(a.out, "w") as f:
            for res in ex.map(game_items, runs, chunksize=4):
                for it in res:
                    if "error" in it:
                        errors += 1
                        print(f"error in {it['key']}: {it['error']}\n{it.get('tb')}", file=sys.stderr)
                        continue
                    st = it.pop("_stats", None)
                    if st:
                        stats["_last"] = st
                    f.write(json.dumps(it) + "\n")
                    n += 1
    finally:
        print(f"# COST-2 run.py ({time.strftime('%Y-%m-%d')}): games {len(runs)}, items {n}, games with an error {errors}, "
              f"{time.time() - t0:.0f} s with {min(a.workers, C.WORKERS)} workers; load at the start {load0}, at the end "
              f"{C.load_avg()}", flush=True)
    with open(C.PIDS, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} run.py done: its workers terminated (their engines exit with their pipes)\n")
    W.finish(ex)
    return 0


if __name__ == "__main__":
    sys.exit(main())

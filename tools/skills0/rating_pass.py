"""SKILLS-0 C (COACH.md "SKILLS-0", S7): Maia-3's ladder over his own positions, each candidate scored by Stockfish 18.

    ZUGZWANG_DATA_DIR=.work/skills0/data python tools/skills0/rating_pass.py [--games N] [--workers 2]
        # .work/skills0/c_rows.jsonl.gz, one line per position; the budget and timings on stdout

S7.1 the population, S7.2 the sample (whole games in sha1 order, up to 18,000 positions; the first 100 games' rate fixes how many fit
the budget, S7.9), S7.3 the ladder, S7.4 the candidates and their scores, S7.5 the facts that place a position in an area. Reads the
copy only; refuses the live database. Two worker processes, each one Maia thread and one Stockfish thread in turn; PIDs recorded.
"""
from __future__ import annotations

import gzip
import io
import json
import multiprocessing as mp
import os
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.skills0 import common as C  # noqa: E402

LADDER = (-1000, -800, -600, -400, -300, -200, -150, -100, -50, 0, 50, 100, 150, 200, 300, 400, 600, 800, 1000)   # S7.3 as amended (S7.3′)
COVER = 0.97          # S7.4
PER_RUNG = 12
NODES = 500_000
NULL_NODES = 100_000
THREAT = 0.15         # S7.5 defending
SINCE = "2026-06-09"  # S7.1
MAX_POSITIONS = 18_000
BUDGET_S = 3 * 3600   # S7.9
FIRST = 100           # S7.9: the first games, whose rate fixes how many fit


def king_zone(board, side) -> list[int]:
    import chess
    k = board.king(side)
    if k is None:
        return []
    return [k, *chess.SquareSet(chess.BB_KING_ATTACKS[k])]


def zone_attackers(board, side) -> int:
    """The number of *side*'s pieces attacking the other king's zone (its square and its neighbours)."""
    seen = set()
    for sq in king_zone(board, not side):
        seen.update(board.attackers(side, sq))
    return len(seen)


def at_king(fen: str, uci: str) -> bool:
    """S3.9: the move gives check, or after it the mover's pieces attacking their king zone number at least 2 and more than before."""
    import chess
    b = chess.Board(fen)
    try:
        m = chess.Move.from_uci(uci)
    except ValueError:
        return False
    if m not in b.legal_moves:
        return False
    if b.gives_check(m):
        return True
    side = b.turn
    before = zone_attackers(b, side)
    b.push(m)
    after = zone_attackers(b, side)
    return after >= 2 and after > before


def candidates(rungs: list[list], his: str, best: str | None) -> list[str]:
    """S7.4: per rung, Maia's most likely moves until COVER of the rung's probability (at most PER_RUNG), their union, his move, the best."""
    out: list[str] = []
    for moves in rungs:
        acc = 0.0
        for k, (u, p) in enumerate(moves):
            if k >= PER_RUNG or acc >= COVER:
                break
            if u not in out:
                out.append(u)
            acc += p
    for u in (his, best):
        if u and u not in out:
            out.append(u)
    return out


def games(db: str) -> tuple[list[dict], dict, int]:
    """S7.1."""
    import chess.pgn

    from zugzwang.core.db.model import standard_run_sql
    from zugzwang.core.explorer import chesscom_to_lichess
    from zugzwang.core.game_report import parse_time_control
    C.refuse_live(db)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT g.id, g.external_id, g.speed, g.player_color, g.pgn, g.played_at,
        (SELECT max(r.id) FROM analysis_runs r WHERE r.game_id = g.id AND r.completed_at IS NOT NULL AND {standard_run_sql('r')})
        FROM games g WHERE g.source = 'chesscom' AND g.speed = 'blitz' AND g.played_at >= ?""", (SINCE,)).fetchall()
    out, why = [], {}

    def drop(k):
        why[k] = why.get(k, 0) + 1
    for gid, ext, _speed, colour, pgn, played_at, run_id in rows:
        if colour not in ("white", "black"):
            drop("no side")
            continue
        if run_id is None:
            drop("no complete standard run")
            continue
        g = chess.pgn.read_game(io.StringIO(pgn or ""))
        if g is None:
            drop("no PGN")
            continue
        h = g.headers
        if h.get("SetUp") == "1" or h.get("Variant", "Standard") not in ("Standard", "Chess"):
            drop("not a standard start")
            continue
        try:
            we, be = int(h.get("WhiteElo", "")), int(h.get("BlackElo", ""))
        except ValueError:
            drop("no ratings")
            continue
        me_raw, opp_raw = (we, be) if colour == "white" else (be, we)
        me_l, where = chesscom_to_lichess(me_raw, "blitz")
        if where != "ok":
            drop(f"his rating off the table ({where})")
            continue
        opp_l, _ = chesscom_to_lichess(opp_raw, "blitz")
        nodes = list(g.mainline())
        out.append({"gid": gid, "key": str(ext), "colour": colour, "played_at": played_at, "run_id": run_id,
                    "me_raw": me_raw, "opp_raw": opp_raw, "me_l": me_l, "opp_l": opp_l,
                    "tc": parse_time_control(h.get("TimeControl")), "moves": [n.move.uci() for n in nodes],
                    "clocks": [n.clock() for n in nodes]})
    con.close()
    out.sort(key=lambda g: C.order("rating", g["key"]))
    return out, why, len(rows)


_RT = _SF = _DB = None


def _init():
    global _RT, _SF, _DB
    import chess.engine

    from zugzwang.core.database import Database
    from zugzwang.maia.runtime import Runtime
    C.refuse_live(C.COPY)
    _DB = Database(C.COPY, read_only=True)
    _RT = Runtime(threads=1)
    _SF = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _SF.configure({"Threads": 1, "Hash": 64})
    C.record_pid("worker (rating_pass.py)", os.getpid())
    try:
        C.record_pid("stockfish (rating_pass.py)", _SF.transport.get_pid())
    except Exception:  # noqa: BLE001
        pass


def _wp(score, turn) -> float:
    from zugzwang.core.classification import win_prob
    s = score.pov(turn)
    return win_prob(s.score(), None) if not s.is_mate() else win_prob(None, s.mate())


def work(g: dict) -> dict:
    try:
        return _work(g)
    except Exception as e:  # noqa: BLE001 (counted, never hidden)
        import traceback
        return {"key": g["key"], "error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-1200:]}


def _work(g: dict) -> dict:
    import chess
    import chess.engine

    from tools.points0.measure import clock_before_move, time_low
    from zugzwang.core import coach as CO
    from zugzwang.core.classification import win_prob
    from zugzwang.core.divider import divide, phase_at
    from zugzwang.core.pv_reading import read_line
    t0 = time.perf_counter()
    plies = _DB.load_move_analyses(g["run_id"])
    if len(plies) != len(g["moves"]) or any(m.played_uci != g["moves"][m.ply] for m in plies):
        return {"key": g["key"], "drop": "run does not match the PGN"}
    want = chess.WHITE if g["colour"] == "white" else chess.BLACK
    middle, end = divide([m.fen_before.split(" ", 1)[0] for m in plies])
    tc = g["tc"]
    clocked = bool(tc) and all(c is not None for c in g["clocks"])
    mine = [i for i, m in enumerate(plies) if chess.Board(m.fen_before).turn == want and not m.is_book]
    if not mine:
        return {"key": g["key"], "rows": [], "maia_s": 0.0, "sf_s": 0.0}
    rungs = {}
    for d in C_LADDER:
        me = g["me_l"] + d
        we, be = (me, g["opp_l"]) if want == chess.WHITE else (g["opp_l"], me)
        res = _RT.predict_sync(timeout=600, moves=g["moves"], plies=[plies[i].ply for i in mine], white_elo=we, black_elo=be, top=None)
        rungs[d] = res
    t1 = time.perf_counter()
    rows = []
    for k, i in enumerate(mine):
        m = plies[i]
        b = chess.Board(m.fen_before)
        per = [rungs[d][k]["moves"] for d in C_LADDER]
        cands = candidates(per, m.played_uci, m.best_uci)
        moves = [chess.Move.from_uci(u) for u in cands]
        _SF.protocol.send_line("ucinewgame")
        info = _SF.analyse(b, chess.engine.Limit(nodes=NODES), multipv=len(moves), root_moves=moves)
        sc = {}
        for line in info:
            if "pv" in line and line["pv"]:
                sc[line["pv"][0].uci()] = (_wp(line["score"], b.turn), line["score"].pov(b.turn).score(mate_score=100000),
                                           [x.uci() for x in line["pv"][:6]])
        if not all(u in sc for u in cands):
            missing = [u for u in cands if u not in sc]
            for u in missing:      # a candidate MultiPV left out: searched on its own (NOT counted: no row records it; C's checker, round 1)
                one = _SF.analyse(b, chess.engine.Limit(nodes=NODES // 4), root_moves=[chess.Move.from_uci(u)])
                sc[u] = (_wp(one["score"], b.turn), one["score"].pov(b.turn).score(mate_score=100000), [x.uci() for x in one.get("pv", [])[:6]])
        top = max(sc.values(), key=lambda v: v[0])[0]
        best_new = max(sc, key=lambda u: sc[u][0])
        loss = {u: max(0.0, top - sc[u][0]) for u in cands}
        exp, mass = [], []
        for moves_r in per:
            num = den = 0.0
            for u, p in moves_r:
                if u in loss:
                    num += p * loss[u]
                    den += p
            exp.append(round(num / den, 6) if den else None)
            mass.append(round(den, 5))
        # S7.5 defending: in check, or the pass costs him at least THREAT
        check = b.is_check()
        drop_null = None
        if not check:
            nf = CO.null_fen(m.fen_before)
            if nf:
                nb = chess.Board(nf)
                _SF.protocol.send_line("ucinewgame")
                ni = _SF.analyse(nb, chess.engine.Limit(nodes=NULL_NODES))
                drop_null = round(top - (1.0 - _wp(ni["score"], nb.turn)), 6)
        pv = [u for u in (m.pv_uci or "").split() if u]
        shot = bool(pv) and CO.proven(read_line(m.fen_before, pv, want, 0))
        cb = clock_before_move(g["clocks"], m.ply, tc[0]) if clocked else None
        rows.append({
            "key": g["key"], "ply": m.ply, "half": C.half(g["key"]), "played_at": g["played_at"], "gid": g["gid"],
            "me_raw": g["me_raw"], "me_l": g["me_l"], "opp_raw": g["opp_raw"], "opp_l": g["opp_l"],
            "fen": m.fen_before, "played": m.played_uci, "best_stored": m.best_uci, "best_new": best_new,
            "phase": phase_at(i, middle, end), "wp_stored": round(win_prob(m.score_before_cp, m.score_before_mate), 6),
            "clock_before": cb, "time_low": time_low(cb, tc[0] if clocked else None),
            "shot": shot, "check": check, "null_drop": drop_null, "at_king": at_king(m.fen_before, best_new),
            "his_loss": round(loss[m.played_uci], 6), "exp": exp, "mass": mass,
            "cands": {u: [round(sc[u][0], 6), sc[u][1]] for u in cands}, "pv_new": sc[best_new][2]})
    t2 = time.perf_counter()
    return {"key": g["key"], "rows": rows, "maia_s": t1 - t0, "sf_s": t2 - t1}


C_LADDER = LADDER


def main() -> int:
    args = sys.argv[1:]
    workers = int(args[args.index("--workers") + 1]) if "--workers" in args else 2
    limit = int(args[args.index("--games") + 1]) if "--games" in args else None
    out = C.DATA / ("c_rows.jsonl.gz" if limit is None else "c_rows_trial.jsonl.gz")
    gs, why, total = games(str(C.COPY))
    print(f"S7.1: {total:,} Chess.com blitz games since {SINCE}; kept {len(gs):,}; "
          + "; ".join(f"{k}: {v:,}" for k, v in sorted(why.items())), flush=True)
    C.record_pid("main (rating_pass.py)", os.getpid())
    t0 = time.perf_counter()
    print(f"start: {time.strftime('%Y-%m-%d %H:%M:%S')}, load {C.load_avg()}, {workers} workers", flush=True)
    n_pos = n_games = 0
    errors = []
    ms = ss = 0.0
    with gzip.open(out, "wt") as fo, mp.get_context("spawn").Pool(workers, initializer=_init) as pool:
        def run(batch):
            nonlocal n_pos, n_games, ms, ss
            for r in pool.imap(work, batch, chunksize=1):
                if "error" in r:
                    errors.append(r)
                    continue
                if "drop" in r:
                    why[r["drop"]] = why.get(r["drop"], 0) + 1
                    continue
                for row in r["rows"]:
                    fo.write(json.dumps(row, separators=(",", ":")) + "\n")
                n_pos += len(r["rows"])
                n_games += 1
                ms += r["maia_s"]
                ss += r["sf_s"]
        first = gs[:limit] if limit else gs[:FIRST]
        run(first)
        el = time.perf_counter() - t0
        if limit is None:
            per_game = el / max(1, len(first))
            per_pos = el / max(1, n_pos)
            fit = min(int(BUDGET_S * 0.95 / per_game), len(gs))
            # S7.2: whole games up to MAX_POSITIONS (estimated from the first games' positions a game)
            cap = int(MAX_POSITIONS / max(1e-9, n_pos / max(1, n_games)))
            n = min(fit, cap)
            print(f"S7.9: the first {len(first)} games: {n_pos:,} positions in {el:.0f} s wall ({per_pos:.2f} s a position, "
                  f"{per_game:.1f} s a game), load {C.load_avg()}; fits the budget: {fit:,} games; the 18,000-position cap: {cap:,} "
                  f"games; so {n:,} games in all", flush=True)
            run(gs[len(first):n])
    wall = time.perf_counter() - t0
    print(f"done: {n_games:,} games, {n_pos:,} positions, {len(errors)} errors, wall {wall:.0f} s; worker time Maia {ms:.0f} s, "
          f"Stockfish {ss:.0f} s; end {time.strftime('%Y-%m-%d %H:%M:%S')}, load {C.load_avg()}; dropped: {why}", flush=True)
    for e in errors[:5]:
        print("error:", e["key"], e["error"], e["tb"], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

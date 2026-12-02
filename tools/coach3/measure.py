"""COACH-3 B: the pointed coach measured on the owner's games (tools only; COACH.md "COACH-3: the spec").

Run (each stage reads the one before; data in .work/coach3/, a copy of the newest backup, never the live database):
  ZUGZWANG_MAIA=1 .venv/bin/python -m tools.coach3.measure positions <db copy> --main <checkout>
  ZUGZWANG_MAIA=1 .venv/bin/python -m tools.coach3.measure maia --main <checkout> [--model 23m] [--sample N]
  .venv/bin/python -m tools.coach3.measure engine --main <checkout> [--workers 6]
  .venv/bin/python -m tools.coach3.measure report --main <checkout>

The positions (stage "positions"): COACH-1 B's rule (coach1_steering_measure.py), applied to the copy: the games whose
sha1("coach1-steer:" + platform id) starts with a byte below 26; in each, every ply where the OPPONENT was to move (the
coach's seat in a Spar game), not book, not already decided (max(p, 1 - p) < 0.95 by the stored score). Each position
is keyed by platform game id + stored ply (0-based) and marked when it is one of COACH-2 B's 6,780
(review/scratch/coach1_steering_set.out).

Maia (stage "maia"; no engine runs meanwhile, MAIA-1B decided item 5): Maia-3's move probabilities at each position for
every label in LABELS, the coach's side at the label, the owner's side at his Lichess-scale rating (explorer.place_user).

The engine (stage "engine"): Stockfish 18, one thread, depth DEPTH: MultiPV 8 (COACH-1 B's search), then the moves
outside those 8 that Maia gives at least EXTRA_P at any label, and the move the opponent played, searched together
(searchmoves). Each move's loss is the coach's win probability (the Lichess curve) after the best minus after it. For
every move within MAX_LOSS: the chance its line leaves him (proven as gate P proves, COACH-1's themes) and the threat
it sets (a search of the position after it with his turn passed, proven the same way): coach_steering's rule exactly.

The report (stage "report") is tools/coach3/report.py.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess  # noqa: E402
import chess.engine  # noqa: E402

STEER_BYTE = 26
DEPTH = 10
MULTIPV = 8
EXTRA_P = 0.01
MAX_LOSS = 0.20
#: Maia's labels measured: the start rule's labels for him (Equal 1800, A little stronger 1900: report.py) and either
#: side, and a wider ladder for the strength comparison.
LABELS = (1300, 1500, 1700, 1800, 1900, 2000, 2100, 2300)
WORK = ROOT / ".work" / "coach3"
ENGINE = None


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def work_dir(main_root: Path) -> Path:
    d = main_root / ".work" / "coach3"
    d.mkdir(parents=True, exist_ok=True)
    return d


def keep(key: str) -> bool:
    return hashlib.sha1(("coach1-steer:" + key).encode()).digest()[0] < STEER_BYTE


# ── positions ────────────────────────────────────────────────────────────────────────────────────────────────────────
def positions(db: str, main_root: Path) -> None:
    from zugzwang.core import explorer
    from zugzwang.core.classification import win_prob
    from zugzwang.core.labelling import game_ratings
    c2 = set()
    for line in (ROOT / "review" / "scratch" / "coach1_steering_set.out").read_text().splitlines():
        if line and not line.startswith("#"):
            k, p = line.split()
            c2.add((k, int(p)))
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    games = con.execute(
        "SELECT g.id, g.external_id, g.player_color, g.played_at, g.source, g.pgn, r.id FROM games g "
        "JOIN analysis_runs r ON r.game_id = g.id WHERE r.completed_at IS NOT NULL "
        "AND (r.engine_name != 'Stockfish' OR r.depth = 14) AND g.player_color IN ('white', 'black') "
        "ORDER BY g.played_at, g.id").fetchall()
    newest = {}
    for gid, ext, colour, played_at, source, pgn, run_id in games:
        newest[str(ext) if ext else f"local-{gid}"] = (gid, colour, played_at, source, pgn, run_id)
    ratings = explorer.user_ratings(Path(db))
    place = explorer.place_user(ratings, "blitz")
    out, chosen = [], 0
    for key, (gid, colour, played_at, source, pgn, run_id) in sorted(newest.items(), key=lambda kv: (kv[1][2] or "", kv[0])):
        if not keep(key):
            continue
        chosen += 1
        rows = con.execute("SELECT ply, fen_before, played_uci, score_before_cp, score_before_mate, is_book "
                           "FROM move_analyses WHERE run_id = ? ORDER BY ply", (run_id,)).fetchall()
        if not rows:
            continue
        start = rows[0][1]
        moves = [r[2] for r in rows]
        me = chess.WHITE if colour == "white" else chess.BLACK
        gr = game_ratings(source, pgn) or (None, None)
        for ply, fen, played, bcp, bm, book in rows:
            if chess.Board(fen).turn == me or book or (bcp is None and bm is None):
                continue
            p = win_prob(bcp, bm)
            if max(p, 1 - p) >= 0.95:
                continue
            out.append({"key": key, "ply": ply, "fen": fen, "start": start, "moves": moves[:ply], "played": played,
                        "coach": "white" if me == chess.BLACK else "black", "playedAt": played_at,
                        "oppRating": gr[1] if me == chess.WHITE else gr[0], "myRating": gr[0] if me == chess.WHITE else gr[1],
                        "c2": (key, ply) in c2})
    wd = work_dir(main_root)
    (wd / "positions.json").write_text(json.dumps({"place": place, "ratings": ratings, "games": chosen,
                                                   "positions": out}))
    print(f"set: {chosen} games by COACH-1 B's sha1 rule (STEER_BYTE {STEER_BYTE}) of {len(newest)} with a complete "
          f"standard run in the copy; {len(out)} positions where the opponent was to move (not book, not decided); "
          f"{sum(1 for o in out if o['c2'])} of them are COACH-2 B's ({len(c2)} listed)")
    print(f"his level (explorer.place_user, blitz): {place['source']}; Lichess {place.get('lichessRating')}")


# ── Maia ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def maia(main_root: Path) -> None:
    from zugzwang.maia import models
    from zugzwang.maia.runtime import Runtime
    wd = work_dir(main_root)
    model = arg("--model", "23m")
    labels = tuple(int(x) for x in arg("--labels", ",".join(map(str, LABELS))).split(","))
    data = json.loads((wd / "positions.json").read_text())
    pos = data["positions"]
    sample = arg("--sample")
    if sample:
        pos = sorted(pos, key=lambda o: hashlib.sha1(f"coach3-79m:{o['key']}:{o['ply']}".encode()).hexdigest())[:int(sample)]
    him = int(data["place"].get("lichessRating") or 1500)
    path = main_root / ".work" / "maia1" / "release" / models.spec(model).file
    rt = Runtime(path_for=lambda m: path)
    by: dict[str, list] = {}
    for o in pos:
        by.setdefault(o["key"], []).append(o)
    res = {}
    t0 = time.perf_counter()
    n = 0
    for key, ps in by.items():
        start, moves = ps[0]["start"], max((p["moves"] for p in ps), key=len)
        plies = [p["ply"] for p in ps]
        for lab in labels:
            coach_white = ps[0]["coach"] == "white"
            r = rt.predict_sync(model=model, start_fen=start, moves=moves,
                                plies=plies, white_elo=lab if coach_white else him, black_elo=him if coach_white else lab)
            for p, row in zip(ps, r):
                res.setdefault(f"{p['key']}:{p['ply']}", {})[str(lab)] = [[u, round(q, 5)] for u, q in row["moves"] if q >= 0.001]
        n += len(ps)
    secs = time.perf_counter() - t0
    out = wd / f"maia_{model}.json"
    out.write_text(json.dumps({"model": model, "labels": labels, "him": him, "res": res}))
    rt.shutdown()
    print(f"Maia {model}: {n} positions x {len(labels)} labels in {secs:.0f} s; his side at Lichess {him}; {out}")


# ── the engine ───────────────────────────────────────────────────────────────────────────────────────────────────────
def init(binary: str) -> None:
    global ENGINE
    ENGINE = chess.engine.SimpleEngine.popen_uci(binary)
    ENGINE.configure({"Threads": 1, "Hash": 16})


def _wp(score, pov) -> float:
    from zugzwang.core.classification import win_prob
    s = score.pov(pov)
    return win_prob(s.score(), s.mate())


def examine(job):
    from zugzwang.core import coach as CO
    from zugzwang.core.pv_reading import read_line
    key, ply, fen, extra = job
    board = chess.Board(fen)
    coach = board.turn
    me = not coach
    t0 = time.perf_counter()
    infos = ENGINE.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=MULTIPV)
    searches = 1
    t_mpv = time.perf_counter() - t0
    best = _wp(infos[0]["score"], coach)
    seen = {i["pv"][0].uci() for i in infos if i.get("pv")}
    more = [chess.Move.from_uci(u) for u in extra if u not in seen and chess.Move.from_uci(u) in board.legal_moves]
    if more:
        infos2 = ENGINE.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=len(more), root_moves=more)
        searches += 1
        infos = list(infos) + [i for i in infos2 if i.get("pv") and i["pv"][0].uci() not in seen]
    t_extra = time.perf_counter() - t0 - t_mpv
    cands = []
    t_threat = 0.0
    for rank, info in enumerate(infos):
        pv = info.get("pv") or []
        if not pv:
            continue
        loss = max(0.0, best - _wp(info["score"], coach))
        move = pv[0]
        c = {"move": move.uci(), "loss": round(loss, 4), "top8": rank < MULTIPV}
        if loss <= MAX_LOSS:
            after = board.copy()
            after.push(move)
            chance = []
            if len(pv) > 1:
                lr = read_line(after.fen(), [m.uci() for m in pv[1:]], me, 0)
                if CO.proven(lr):
                    chance = CO.line_themes(after.fen(), CO.trimmed(lr), fen, move.uci())
            threat = []
            t1 = time.perf_counter()
            nf = CO.null_fen(after.fen())
            if nf is not None:
                ni = ENGINE.analyse(chess.Board(nf), chess.engine.Limit(depth=DEPTH))
                searches += 1
                npv = [m.uci() for m in ni.get("pv", [])]
                if npv:
                    nl = read_line(nf, npv, coach, 0)
                    if CO.proven(nl):
                        threat = CO.line_themes(nf, CO.trimmed(nl), None, None)
            t_threat += time.perf_counter() - t1
            c["chance"], c["threat"] = chance, threat
        cands.append(c)
    return {"key": key, "ply": ply, "cands": cands, "searches": searches, "s": round(time.perf_counter() - t0, 4),
            "sMpv": round(t_mpv, 4), "sExtra": round(t_extra, 4), "sThreat": round(t_threat, 4)}


def engine(main_root: Path) -> None:
    wd = work_dir(main_root)
    workers = int(arg("--workers", 6))
    data = json.loads((wd / "positions.json").read_text())
    mj = json.loads((wd / "maia_23m.json").read_text())["res"]
    jobs = []
    for o in data["positions"]:
        k = f"{o['key']}:{o['ply']}"
        extra = {o["played"]}
        for lab, mv in mj.get(k, {}).items():
            extra |= {u for u, q in mv if q >= EXTRA_P}
        jobs.append((o["key"], o["ply"], o["fen"], sorted(extra)))
    binary = str(main_root / "stockfish" / "stockfish-macos-m1-apple-silicon")
    load = os.getloadavg()
    t0 = time.time()
    res = []
    with Pool(workers, initializer=init, initargs=(binary,)) as pool:
        for n, r in enumerate(pool.imap_unordered(examine, jobs, chunksize=8), 1):
            res.append(r)
            if n % 2000 == 0:
                print(f"  {n}/{len(jobs)}, {time.time() - t0:.0f}s", flush=True)
    (wd / "engine.json").write_text(json.dumps(res))
    print(f"engine: {len(res)} positions, {sum(r['searches'] for r in res)} searches, "
          f"{sum(r['s'] for r in res):.0f} s of one engine thread, wall {time.time() - t0:.0f} s with {workers} workers; "
          f"load average at the start {load[0]:.2f}")


# ── the fallback: Stockfish's own limited strength (stage "fallback") ─────────────────────────────────────────────────
FALLBACK_ELO = 1547          # the owner's "A little stronger" target (Lichess 1447 + 100), as UCI_Elo
FALLBACK_MS = 100            # MAIA-0 D's ladder's move time for Stockfish's limited strength


def init_limited(binary: str, elo: int) -> None:
    global ENGINE
    ENGINE = chess.engine.SimpleEngine.popen_uci(binary)
    ENGINE.configure({"Threads": 1, "Hash": 16, "UCI_LimitStrength": True, "UCI_Elo": elo})


def limited(job):
    key, ply, fen = job
    r = ENGINE.play(chess.Board(fen), chess.engine.Limit(time=FALLBACK_MS / 1000))
    return {"key": key, "ply": ply, "move": r.move.uci() if r.move else None}


def fallback(main_root: Path) -> None:
    wd = work_dir(main_root)
    workers = int(arg("--workers", 6))
    elo = int(arg("--elo", FALLBACK_ELO))
    data = json.loads((wd / "positions.json").read_text())
    eng = {f"{r['key']}:{r['ply']}": r for r in json.loads((wd / "engine.json").read_text())}
    jobs = [(o["key"], o["ply"], o["fen"]) for o in data["positions"]]
    binary = str(main_root / "stockfish" / "stockfish-macos-m1-apple-silicon")
    t0 = time.time()
    with Pool(workers, initializer=init_limited, initargs=(binary, elo)) as pool:
        res = list(pool.imap_unordered(limited, jobs, chunksize=16))
    # the limited move's loss: from the engine stage when it searched that move, else one more search (the same depth)
    missing = [(r["key"], r["ply"], r["move"]) for r in res
               if r["move"] and r["move"] not in {c["move"] for c in eng[f"{r['key']}:{r['ply']}"]["cands"]}]
    fen = {f"{o['key']}:{o['ply']}": o["fen"] for o in data["positions"]}
    with Pool(workers, initializer=init, initargs=(binary,)) as pool:
        extra = list(pool.imap_unordered(examine, [(k, p, fen[f"{k}:{p}"], [m]) for k, p, m in missing], chunksize=8))
    add = {}
    for e in extra:
        for c in e["cands"]:
            add.setdefault(f"{e['key']}:{e['ply']}", {})[c["move"]] = c["loss"]
    out = {"elo": elo, "ms": FALLBACK_MS, "moves": {f"{r['key']}:{r['ply']}": r["move"] for r in res}, "loss": add}
    (wd / f"fallback_{elo}.json").write_text(json.dumps(out))
    print(f"fallback: Stockfish UCI_Elo {elo}, {FALLBACK_MS} ms a move, {len(res)} positions, {len(missing)} moves "
          f"searched again; wall {time.time() - t0:.0f} s")


if __name__ == "__main__":
    stage = sys.argv[1]
    main_root = Path(arg("--main", str(ROOT)))
    if stage == "positions":
        positions(sys.argv[2], main_root)
    elif stage == "maia":
        maia(main_root)
    elif stage == "engine":
        engine(main_root)
    elif stage == "fallback":
        fallback(main_root)
    else:
        raise SystemExit(f"unknown stage {stage}")

"""EVAL-0 data 2-3: the candidate positions, their concepts and the shallow search (EVAL.md "Data", "The population").

    python tools/eval0/positions.py [workers]

Reads POS-1's Lichess games (`.work/pos1/li_2026-0{8,9}.jsonl`, BOT games left out) and the database sample
(`.work/eval0/db_sample.jsonl`). Game positions: the board after ply i (i >= 10, not the last), kept when
sha1("eval0-ply:" + id + ":" + i)'s first byte is divisible by 16; label the game's eval after that ply. Database positions whose
position key is also a kept game position are dropped. For every candidate: in check, best SEE, the concepts (`concepts.vector`),
the board phase, the label's WP and, when not in check, Stockfish 18 at depth 6 (one thread, Hash 64 MB, a new game each; at most
`workers` engines, nice 5). Writes `.work/eval0/cand.jsonl` (one line per candidate) and `cand_X.npy` (the inputs, float32, the
same order).
"""
from __future__ import annotations

import json
import os
import sys
import time
from multiprocessing import Pool

import chess
import chess.engine
import numpy as np

from tools.eval0 import common as C
from tools.eval0 import concepts as K
from zugzwang.positional import context as Cx

GAMES = [C.MAIN / ".work" / "pos1" / "li_2026-08.jsonl", C.MAIN / ".work" / "pos1" / "li_2026-09.jsonl"]
BOTS = C.MAIN / ".work" / "pos1" / "bot_games.txt"


def li_eval(e):
    if e is None:
        return None, None
    if e.startswith("#"):
        return None, int(e[1:])
    return round(float(e) * 100), None


def game_positions():
    bots = set(BOTS.read_text().split())
    out, n_games, n_bots, bad = [], 0, 0, 0
    for path in GAMES:
        for line in open(path):
            g = json.loads(line)
            if g["id"] in bots:
                n_bots += 1
                continue
            n_games += 1
            res = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(g.get("res"))
            b = chess.Board()
            evs = g.get("ev") or []
            try:
                for i, s in enumerate(g["san"], start=1):
                    b.push_san(s)
                    if i < 10 or i >= len(g["san"]) or i > len(evs):
                        continue
                    if C.sha(f"eval0-ply:{g['id']}:{i}")[0] % 16:
                        continue
                    cp, mate = li_eval(evs[i - 1])
                    if cp is None and mate is None:
                        continue
                    out.append({"key": f"li:{g['id']}:{i}", "src": "game", "group": "g:" + g["id"],
                                "half": C.half_of_game(g["id"]), "fen": b.fen(), "cp": cp, "mate": mate, "res": res,
                                "tc": g.get("tc"), "elo": [g.get("we"), g.get("be")]})
            except ValueError:
                bad += 1
    return out, {"games": n_games, "bots_left_out": n_bots, "unparsable": bad}


def db_positions(game_keys: set[str]):
    out, dropped = [], 0
    for line in open(C.DATA / "db_sample.jsonl"):
        r = json.loads(line)
        b = chess.Board(r["fen"])
        if C.position_key(b) in game_keys:
            dropped += 1
            continue
        out.append({"key": "db:" + r["fen"], "src": "db", "group": "p:" + C.pawn_key(b), "half": C.half_of_pawns(b),
                    "fen": b.fen(), "cp": r["cp"], "mate": r["mate"], "depth": r["depth"], "knodes": r["knodes"]})
    return out, dropped


_eng = None


def _init():
    global _eng
    os.nice(5)
    _eng = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
    _eng.configure({"Threads": 1, "Hash": 64})


def _one(rec):
    global _eng
    b = chess.Board(rec["fen"])
    rec["valid"] = b.is_valid()
    rec["check"] = b.is_check()
    rec["see"] = Cx.best_see(b)
    rec["wp"] = C.wp_white(rec["cp"], rec["mate"])
    rec["bphase"] = K.board_phase(b)
    vec = K.vector(b)
    rec["wp6"] = None
    if rec["valid"] and not rec["check"] and not b.is_game_over():
        try:
            info = _eng.analyse(b, chess.engine.Limit(depth=6), game=object())
        except chess.engine.EngineTerminatedError:
            rec["engine_died"] = True
            _eng = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
            _eng.configure({"Threads": 1, "Hash": 64})
            return rec, vec
        sc = info["score"].white()
        rec["cp6"], rec["mate6"] = sc.score(), sc.mate()
        rec["wp6"] = C.wp_white(sc.score(), sc.mate())
    return rec, vec


def main(workers: int = 4) -> None:
    t0 = time.time()
    games, gstat = game_positions()
    gkeys = {C.position_key(chess.Board(r["fen"])) for r in games}
    db, dropped = db_positions(gkeys)
    print(f"games: {gstat}; game positions {len(games)}; database positions {len(db)} "
          f"(dropped as also a game position: {dropped}); {time.time() - t0:.0f}s", flush=True)
    cands = games + db
    X = np.zeros((len(cands), len(K.INPUTS)), dtype=np.float32)
    n_invalid = n_died = 0
    with open(C.DATA / "cand.jsonl", "w") as out, Pool(workers, initializer=_init) as pool:
        for i, (rec, vec) in enumerate(pool.imap(_one, cands, chunksize=64)):
            X[i] = vec
            n_invalid += not rec["valid"]
            n_died += bool(rec.get("engine_died"))
            out.write(json.dumps(rec) + "\n")
            if i % 50000 == 0:
                print(f"{i}/{len(cands)} {time.time() - t0:.0f}s load {os.getloadavg()[0]:.1f}", flush=True)
    np.save(C.DATA / "cand_X.npy", X)
    print(f"invalid boards (no search): {n_invalid}; engine deaths (no search): {n_died}", flush=True)
    print(f"done: {len(cands)} candidates, {time.time() - t0:.0f}s, {workers} engines at one thread, "
          f"load {os.getloadavg()}", flush=True)


if __name__ == "__main__":
    main(*(int(x) for x in sys.argv[1:]))

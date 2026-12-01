"""MAIA-0 D: the strength ladder's games (MAIA.md "D. Strength ladder").

    .work/maia0/venv/bin/python tools/maia0/d_match.py <openings.json> <out.jsonl> [--workers 4] [--only PREFIX]

Players: "maia:<size>:<label>:t<0|1>" (Maia-3 with the Elo option = label for both sides, argmax at t0, a sample from the
whole distribution at t1, with the game's history) and "sf:<elo>" (Stockfish 18, UCI_LimitStrength, UCI_Elo, 100 ms a
move, 1 thread, the app's own knob). The jobs (the plan's pairings): every 23M setting in both modes against every
reference on the first 10 openings with both colours, and against its ladder neighbours (same mode) on all 20 openings with
both colours; the size check: 5M and 79M at 1000, 1500, 2000 (argmax) against every reference (10 x 2) and against the 23M
at the same label (20 x 2). A game ends by the rules (python-chess, threefold and fifty-move claimed), else a win is
adjudicated when Stockfish 18 at depth 10 gives |eval| >= 1000 cp (or a mate) to the same side for 6 consecutive plies,
else a draw at ply 300. Sampling seeds come from the job id, so a re-run plays the same games. Already-finished jobs in
<out.jsonl> are skipped (the run can resume). Maia runs on the CPU, 1 thread per worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import random
import sys
import time
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.sfpath import engine_path  # noqa: E402

LADDER = [600, 800, 1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000, 2200, 2400, 2600]
REFS = [1320, 1500, 1700, 2000, 2400]
SIZE_CHECK = [1000, 1500, 2000]
ADJ_CP, ADJ_PLIES, MAX_PLIES, ADJ_DEPTH, SF_MS = 1000, 6, 300, 10, 100


def jobs() -> list[dict]:
    out = []

    def add(a, b, op):
        for colour in (0, 1):
            w, bl = (a, b) if colour == 0 else (b, a)
            jid = f"{w}|{bl}|o{op}"
            out.append({"id": jid, "w": w, "b": bl, "op": op})
    for t in (0, 1):
        for i, lab in enumerate(LADDER):
            me = f"maia:23m:{lab}:t{t}"
            for r in REFS:
                for op in range(10):
                    add(me, f"sf:{r}", op)
            if i + 1 < len(LADDER):
                for op in range(20):
                    add(me, f"maia:23m:{LADDER[i + 1]}:t{t}", op)
    for size in ("5m", "79m"):
        for lab in SIZE_CHECK:
            me = f"maia:{size}:{lab}:t0"
            for r in REFS:
                for op in range(10):
                    add(me, f"sf:{r}", op)
            for op in range(20):
                add(me, f"maia:23m:{lab}:t0", op)
    return out


_MODELS: dict = {}
_SF = None
_ADJ = None
_OPEN = None


def _init(openings):
    global _SF, _ADJ, _OPEN
    import torch
    torch.set_num_threads(1)
    _OPEN = openings
    path = engine_path()
    _SF = chess.engine.SimpleEngine.popen_uci(path)
    _SF.configure({"Threads": 1, "Hash": 16})
    _ADJ = chess.engine.SimpleEngine.popen_uci(path)
    _ADJ.configure({"Threads": 1, "Hash": 32})


def _maia(size):
    if size not in _MODELS:
        from tools.maia0.maia_infer import Maia
        _MODELS[size] = Maia(size, "cpu", threads=1)
    return _MODELS[size]


def _move(spec: str, board: chess.Board, toks: list, rng: random.Random) -> chess.Move:
    kind, *rest = spec.split(":")
    if kind == "sf":
        _SF.configure({"UCI_LimitStrength": True, "UCI_Elo": int(rest[0])})
        return _SF.play(board, chess.engine.Limit(time=SF_MS / 1000)).move
    size, lab, t = rest[0], int(rest[1]), rest[2]
    m = _maia(size)
    d = m.batch([(m.tokens(toks), board, lab, lab)])[0]
    if t == "t0":
        u = max(d, key=d.get)
    else:
        moves = sorted(d)
        x = rng.random() * sum(d[k] for k in moves)
        acc = 0.0
        u = moves[-1]
        for k in moves:
            acc += d[k]
            if x <= acc:
                u = k
                break
    return chess.Move.from_uci(u)


def _play(job: dict) -> str:
    from maia3.dataset import tokenize_board
    t0 = time.time()
    seed = int.from_bytes(hashlib.sha1(("maia0-d:" + job["id"]).encode()).digest()[:8], "big")
    rng = random.Random(seed)
    b = chess.Board()
    toks = [tokenize_board(b)]
    for u in _OPEN[job["op"]]["uci"]:
        b.push(chess.Move.from_uci(u))
        toks.append(tokenize_board(b))
    streak, sign = 0, 0
    result, how = None, None
    while True:
        o = b.outcome(claim_draw=True)
        if o is not None:
            result = o.result()
            how = o.termination.name.lower()
            break
        if b.ply() >= MAX_PLIES:
            result, how = "1/2-1/2", "ply cap"
            break
        spec = job["w"] if b.turn == chess.WHITE else job["b"]
        mv = _move(spec, b, toks, rng)
        b.push(mv)
        toks.append(tokenize_board(b))
        if b.is_game_over(claim_draw=True):
            continue
        sc = _ADJ.analyse(b, chess.engine.Limit(depth=ADJ_DEPTH))["score"].white()
        cp = sc.score(mate_score=100000)
        s = 1 if cp >= ADJ_CP else -1 if cp <= -ADJ_CP else 0
        if s != 0 and s == sign:
            streak += 1
        else:
            streak, sign = (1, s) if s != 0 else (0, 0)
        if streak >= ADJ_PLIES:
            result, how = ("1-0" if sign > 0 else "0-1"), "adjudicated"
            break
    return json.dumps({**job, "result": result, "how": how, "plies": b.ply(), "s": round(time.time() - t0, 1),
                       "moves": " ".join(m.uci() for m in b.move_stack)}, separators=(",", ":"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("openings")
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    openings = json.load(open(a.openings))
    done = set()
    if Path(a.out).exists():
        done = {json.loads(ln)["id"] for ln in open(a.out) if ln.strip()}
    todo = [j for j in jobs() if j["id"] not in done and (not a.only or a.only in j["id"])]
    # interleave so every pairing gets games early (a stopped run still covers the whole ladder)
    todo.sort(key=lambda j: (j["op"], j["id"]))
    if a.limit:
        todo = todo[:a.limit]
    print(f"{len(jobs()):,} jobs in the plan; {len(done):,} done; running {len(todo):,} on {a.workers} workers", flush=True)
    t0 = time.time()
    n = 0
    with mp.get_context("spawn").Pool(a.workers, initializer=_init, initargs=(openings,)) as pool, open(a.out, "a") as fo:
        for line in pool.imap_unordered(_play, todo, chunksize=1):
            fo.write(line + "\n")
            fo.flush()
            n += 1
            if n % 200 == 0:
                print(f"  {n:,} games, {time.time() - t0:.0f} s", flush=True)
    print(f"{n:,} games in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

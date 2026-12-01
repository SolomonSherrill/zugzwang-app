"""MAIA-0 C: the Stockfish baselines on the same positions (MAIA.md "Stockfish baselines").

    python tools/maia0/sf_run.py <games.jsonl> <out.jsonl> [--workers 4] [--depth 12] [--play-ms 100]

On every counted ply of a side in a cell's Stockfish subset: (1) Stockfish 18 at depth 12, MultiPV 3, 1 thread, 64 MB
hash: its three moves; (2) the app's Play opponent: `UCI_LimitStrength` with `UCI_Elo` = the mover's rating clamped to
1320-3190 (zugzwang/config.py's bounds), one move at --play-ms: the move it plays. One engine process per worker. Writes one
line per position (key, ply, side, top3, play move); prints positions, time, workers.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import chess
import chess.engine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.maia0.sfpath import engine_path  # noqa: E402

ELO_MIN, ELO_MAX = 1320, 3190




def moves_of(g):
    b = chess.Board()
    out = []
    for s in g.get("uci") or g["san"]:
        m = chess.Move.from_uci(s) if "uci" in g else b.parse_san(s)
        out.append(m)
        b.push(m)
    return out


_A = None
_ENG = None
_PLAY = None


def _init(args):
    global _A, _ENG, _PLAY
    _A = args
    path = engine_path()
    _ENG = chess.engine.SimpleEngine.popen_uci(path)
    _ENG.configure({"Threads": 1, "Hash": 64})
    _PLAY = chess.engine.SimpleEngine.popen_uci(path)
    _PLAY.configure({"Threads": 1, "Hash": 16})


def _work(line: str) -> list[str]:
    g = json.loads(line)
    out = []
    mv = moves_of(g)
    b = chess.Board()
    we, be = (g["we"], g["be"]) if "we_in" not in g else (g["we_in"], g["be_in"])
    for i, move in enumerate(mv):
        side = "w" if b.turn == chess.WHITE else "b"
        cell = (g.get("cells") or {}).get(side)
        if cell and cell.get("sf"):
            infos = _ENG.analyse(b, chess.engine.Limit(depth=_A.depth), multipv=3)
            top3 = [inf["pv"][0].uci() for inf in infos if inf.get("pv")]
            r = we if side == "w" else be
            _PLAY.configure({"UCI_LimitStrength": True, "UCI_Elo": int(min(max(r, ELO_MIN), ELO_MAX))})
            play = _PLAY.play(b, chess.engine.Limit(time=_A.play_ms / 1000)).move
            out.append(json.dumps({"k": g["id"], "ply": i, "side": side, "top3": top3,
                                   "play": play.uci() if play else None}, separators=(",", ":")))
        b.push(move)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("games")
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--depth", type=int, default=12)
    ap.add_argument("--play-ms", type=int, default=100)
    a = ap.parse_args()
    lines = [ln for ln in open(a.games) if '"sf":true' in ln]
    done = set()
    if Path(a.out).exists():                      # resume: a game's rows are written together
        done = {json.loads(ln)["k"] for ln in open(a.out) if ln.strip()}
    lines = [ln for ln in lines if json.loads(ln)["id"] not in done]
    t0 = time.time()
    n = 0
    with mp.Pool(a.workers, initializer=_init, initargs=(a,)) as pool, open(a.out, "a") as fo:
        for rows in pool.imap_unordered(_work, lines, chunksize=4):
            fo.write("".join(r + "\n" for r in rows))
            fo.flush()
            n += len(rows)
    print(f"{a.games}: {n:,} positions from {len(lines):,} games ({len(done):,} games done before this run), depth {a.depth} MultiPV 3 and the Play opponent "
          f"at {a.play_ms} ms, {a.workers} workers, {time.time() - t0:.0f} s; engine {engine_path()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

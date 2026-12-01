"""MAIA-0 D: the human anchor, how a setting's label relates to Lichess ratings (MAIA.md "Human anchor").

    .work/maia0/venv/bin/python tools/maia0/d_anchor.py <c_games.jsonl> <out_prefix> [--per 1000] [--workers 4]

Positions: half-B Lichess blitz games chosen for C (c_select.py), the plies of the side that serves a cell. For each window
centre c = 600, 700, ..., 2600, the positions whose mover is rated c-50 to c+49, in hash order of (game id, ply), at most
--per. On each: Stockfish 18 at depth 12 gives the best move's score, and each move asked about is scored at depth 12 with
the search limited to it; a move's loss = the mover's win% after the best move minus after that move (at least 0; the
app's formula). Moves asked about: the human's; and at the ladder's labels (positions of the window at the label) Maia-3
23M's argmax and one sample (temperature 1, seeded by the key) with SelfElo = OppoElo = the label (as the ladder plays);
and 5M and 79M argmax at 1000, 1500, 2000. Writes <out_prefix>.jsonl (per position and move) and prints, per window, the
human mean loss and per label each Maia move's mean loss, with game-bootstrap intervals; then "plays like" = where the
human loss curve (made monotone, decreasing in rating) reaches the Maia move's loss, linear between centres.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import random
import sys
from collections import defaultdict
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.maia0.common import cluster_bootstrap, mean, win_pct  # noqa: E402
from tools.maia0.sfpath import engine_path  # noqa: E402

LADDER = [600, 800, 1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000, 2200, 2400, 2600]
CENTRES = list(range(600, 2601, 100))
SIZE_CHECK = [1000, 1500, 2000]


def ordkey(gid, ply):
    return hashlib.sha1(f"maia0-anchor:{gid}:{ply}".encode()).hexdigest()


def collect(path, per):
    """(centre -> list of positions) with the history needed for Maia."""
    win = defaultdict(list)
    for line in open(path):
        g = json.loads(line)
        if g["speed"] != "blitz":
            continue
        b = chess.Board()
        moves = []
        for s in g["san"]:
            m = b.parse_san(s)
            moves.append(m)
            b.push(m)
        for side, cell in (g.get("cells") or {}).items():
            if not cell:
                continue
            r = g["we"] if side == "w" else g["be"]
            c = 100 * int((r + 50) // 100)
            if c not in CENTRES:
                continue
            for i in range(0 if side == "w" else 1, len(moves), 2):
                win[c].append({"k": g["id"], "ply": i, "r": r, "uci": [m.uci() for m in moves[:i]],
                               "played": moves[i].uci(), "o": ordkey(g["id"], i)})
    for c in win:
        win[c].sort(key=lambda p: p["o"])
        win[c] = win[c][:per]
    return win


_ENG = None


def _init():
    global _ENG
    _ENG = chess.engine.SimpleEngine.popen_uci(engine_path())
    _ENG.configure({"Threads": 1, "Hash": 64})


def _score(job):
    pos, moves = job
    b = chess.Board()
    for u in pos["uci"]:
        b.push(chess.Move.from_uci(u))
    info = _ENG.analyse(b, chess.engine.Limit(depth=12))
    best = info["pv"][0].uci()
    pov = info["score"].pov(b.turn)
    wb = win_pct(pov.score(), pov.mate())
    out = {}
    for u in set(moves):
        if u == best:
            out[u] = 0.0
            continue
        i2 = _ENG.analyse(b, chess.engine.Limit(depth=12), root_moves=[chess.Move.from_uci(u)])
        p2 = i2["score"].pov(b.turn)
        out[u] = max(0.0, wb - win_pct(p2.score(), p2.mate()))
    return pos["k"], pos["ply"], best, out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("games")
    ap.add_argument("out")
    ap.add_argument("--per", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--device", default="mps")
    a = ap.parse_args()
    from tools.maia0.maia_infer import Maia, game_tokens
    win = collect(a.games, a.per)
    asks = defaultdict(dict)        # (k, ply) -> {"human": uci, "23m:L:t0": uci, ...}
    poss = {}
    for c, plist in win.items():
        for p in plist:
            key = (p["k"], p["ply"])
            poss[key] = p
            asks[key]["human"] = p["played"]
    models = {s: Maia(s, a.device) for s in ("5m", "23m", "79m")}
    for c in LADDER:
        plist = win.get(c, [])
        for size in ("5m", "23m", "79m"):
            if size != "23m" and c not in SIZE_CHECK:
                continue
            m = models[size]
            items = []
            for p in plist:
                mv = [chess.Move.from_uci(u) for u in p["uci"]]
                toks = game_tokens(chess.Board(), mv)
                b = chess.Board()
                for x in mv:
                    b.push(x)
                items.append((m.tokens(toks), b, c, c))
            res = []
            for i in range(0, len(items), 256):
                res.extend(m.batch(items[i:i + 256]))
            for p, d in zip(plist, res):
                key = (p["k"], p["ply"])
                asks[key][f"{size}:{c}:t0"] = max(d, key=d.get)
                if size == "23m":
                    rng = random.Random(p["o"])
                    ms = sorted(d)
                    x = rng.random() * sum(d[u] for u in ms)
                    acc, pick = 0.0, ms[-1]
                    for u in ms:
                        acc += d[u]
                        if x <= acc:
                            pick = u
                            break
                    asks[key][f"23m:{c}:t1"] = pick
    jobs = [(poss[k], list(v.values())) for k, v in asks.items()]
    rows = {}
    with mp.Pool(a.workers, initializer=_init) as pool:
        for k, ply, best, out in pool.imap_unordered(_score, jobs, chunksize=8):
            rows[(k, ply)] = (best, out)
    with open(a.out + ".jsonl", "w") as fo:
        for key, who in asks.items():
            best, out = rows[key]
            fo.write(json.dumps({"k": key[0], "ply": key[1], "r": poss[key]["r"], "best": best,
                                 "moves": who, "loss": {w: round(out[u], 3) for w, u in who.items()}},
                                separators=(",", ":")) + "\n")
    # summaries
    def loss_ci(keys, who):
        cl = defaultdict(list)
        for key in keys:
            best, out = rows[key]
            cl[key[0]].append(out[asks[key][who]])
        return cluster_bootstrap(cl, lambda xs: mean(xs), reps=1000)
    human = {}
    L = ["| window centre | positions | human mean loss (win%) | 95% interval |", "|---|---|---|---|"]
    for c in CENTRES:
        keys = [(p["k"], p["ply"]) for p in win.get(c, [])]
        if not keys:
            continue
        pt, lo, hi = loss_ci(keys, "human")
        human[c] = pt
        L.append(f"| {c} | {len(keys)} | {pt:.2f} | {lo:.2f} to {hi:.2f} |")
    # monotone (non-increasing in rating) by pooling adjacent violators
    cs = sorted(human)
    blocks = [[human[c], 1, [c]] for c in cs]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] < blocks[i + 1][0]:
            v = (blocks[i][0] * blocks[i][1] + blocks[i + 1][0] * blocks[i + 1][1]) / (blocks[i][1] + blocks[i + 1][1])
            blocks[i] = [v, blocks[i][1] + blocks[i + 1][1], blocks[i][2] + blocks[i + 1][2]]
            del blocks[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    mono = {c: b[0] for b in blocks for c in b[2]}

    def plays_like(loss):
        pts = [(c, mono[c]) for c in cs]
        if loss >= pts[0][1]:
            return f"<= {pts[0][0]}"
        if loss <= pts[-1][1]:
            return f">= {pts[-1][0]}"
        for (c0, l0), (c1, l1) in zip(pts, pts[1:]):
            if l1 <= loss <= l0 and l0 != l1:
                return f"{c0 + (c1 - c0) * (l0 - loss) / (l0 - l1):.0f}"
            if l0 == l1 == loss:
                return f"{c0}"
        return "-"
    L += ["", "| label | model, mode | positions | mean loss | 95% interval | plays like (Lichess blitz) | from the interval |",
          "|---|---|---|---|---|---|---|"]
    for c in LADDER:
        keys = [(p["k"], p["ply"]) for p in win.get(c, [])]
        if not keys:
            continue
        for who in ([f"23m:{c}:t0", f"23m:{c}:t1"] + ([f"5m:{c}:t0", f"79m:{c}:t0"] if c in SIZE_CHECK else [])):
            pt, lo, hi = loss_ci(keys, who)
            L.append(f"| {c} | {who.split(':')[0]} {'argmax' if who.endswith('t0') else 'sample'} | {len(keys)} | "
                     f"{pt:.2f} | {lo:.2f} to {hi:.2f} | {plays_like(pt)} | {plays_like(hi)} to {plays_like(lo)} |")
    Path(a.out + ".md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""POS-1 D: L4 on new engine lines (POSITIONAL.md "L4 as built"): Lichess positions searched afresh, and null searches on
the owner's positions (the side not to move's line). Engine time only after FIX-B11's report is on main.

    python tools/pos1/l4_engine.py li <positions_li.tsv> <li jsonl ...> --n 20000 --out <prefix> [--workers 3] [--drop bots]
    python tools/pos1/l4_engine.py null <copy.db> --n 6000 --out <prefix> [--workers 3]

Stockfish 18 (the app's binary, resolved as the app does), the app's settings: one thread, Hash 16 MB, depth 14
(ANALYSIS_STANDARD_DEPTH, the stored lines' depth), MultiPV 1, a new game per search (ucinewgame). Positions drawn seeded
(20261130) from half B: one per game on Lichess, up to 4 per game on the owner's games. li: the side to move's line; null: the board with the side to move's turn passed
(positions in check are skipped), so the line is the other side's. Every search is logged with its cost (<prefix>.log.tsv:
key, ply, kind, fen, depth reached, nodes, seconds, score, line). Then the L4 rules (zugzwang/positional/exploit.py, K from
half A) on each line, with the beneficiary the side whose line it is; per rule: targets' and controls' rates, the
difference with a game-clustered interval, the ratio and the verdict, as l4_stored.py prints them.
"""
from __future__ import annotations

import json
import logging
import random
import sqlite3
import sys
import time
from collections import defaultdict
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402
import chess.engine  # noqa: E402

from tools.pos1.l4_stored import clustered_diff, verdict  # noqa: E402
from zugzwang import config as C  # noqa: E402
from zugzwang.core.database import standard_run_sql  # noqa: E402
from zugzwang.positional import context as Cx  # noqa: E402
from zugzwang.positional import exploit as X  # noqa: E402

K = 10
SEED = 20261130
#: python-chess warns at every null-move search that it sends the board without its history (the search sees the
#: position only, as the app's own null searches do); one warning a search would flood the output.
logging.getLogger("chess.engine").setLevel(logging.ERROR)
LOCAL = threading.local()
ENGINES: list = []
LOCK = threading.Lock()


def engine_path() -> str:
    """The app's resolution (ZUGZWANG_STOCKFISH, then the bundled binary): run it with ZUGZWANG_STOCKFISH set to the main
    checkout's stockfish/ binary, since a worktree has none (gitignored)."""
    from zugzwang.core.engine_locator import find_stockfish
    p = find_stockfish()
    if p is None:
        sys.exit("no Stockfish")
    return str(p)


def _engine(path: str):
    """One engine per worker thread (each search runs in its own Stockfish process; the threads only wait on them)."""
    e = getattr(LOCAL, "engine", None)
    if e is None:
        e = chess.engine.SimpleEngine.popen_uci(path)
        e.configure({"Threads": C.ANALYSIS_THREADS, "Hash": C.ANALYSIS_HASH_MB})
        LOCAL.engine = e
        with LOCK:
            ENGINES.append(e)
    return e


def search(job):
    ENGINE = _engine(job[4])
    key, ply, kind, fen = job[:4]
    b = chess.Board(fen)
    if kind == "null":
        b.push(chess.Move.null())
    t0 = time.perf_counter()
    info = ENGINE.analyse(b, chess.engine.Limit(depth=C.ANALYSIS_STANDARD_DEPTH), game=object())
    secs = time.perf_counter() - t0
    pv = [m.uci() for m in info.get("pv", [])]
    sc = info.get("score")
    score = "" if sc is None else str(sc.pov(b.turn))
    return key, ply, kind, b.fen(), info.get("depth", 0), info.get("nodes", 0), secs, score, pv


def li_jobs(pos: str, jsonls: list[str], n: int, drop: set) -> list:
    rng = random.Random(SEED)
    by_game = defaultdict(list)
    with open(pos) as f:
        head = f.readline().rstrip("\n").split("\t")
        ix = {h: i for i, h in enumerate(head)}
        for line in f:
            r = line.rstrip("\n").split("\t")
            if r[ix["set"]] == "li" and r[ix["half"]] == "1" and r[ix["key"]] not in drop:
                by_game[r[ix["key"]]].append(int(r[ix["ply"]]))
    games = sorted(by_game)
    rng.shuffle(games)
    pick = {g: rng.choice(by_game[g]) for g in games[:n]}
    sans = {}
    for p in jsonls:
        for line in open(p):
            j = json.loads(line)
            if j["id"] in pick:
                sans[j["id"]] = j["san"]
    jobs = []
    for g, ply in pick.items():
        b = chess.Board()
        for s in sans[g][:ply]:
            b.push_san(s)
        jobs.append((g, ply, "new", b.fen()))
    return jobs


def null_jobs(db: str, n: int, per_game: int = 4) -> list:
    if Path(db).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    rng = random.Random(SEED)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    runs = con.execute(f"""SELECT g.external_id, r.id FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')}) ORDER BY g.external_id""").fetchall()
    runs = [(str(e), r) for e, r in runs if Cx.half(str(e)) == 1]
    rng.shuffle(runs)
    jobs = []
    for key, run in runs:
        if len(jobs) >= n:
            break
        rows = con.execute("SELECT ply, fen_before FROM move_analyses WHERE run_id = ? AND ply >= 8 ORDER BY ply",
                           (run,)).fetchall()
        rows = [(p, f) for p, f in rows if not chess.Board(f).is_check() and not chess.Board(f).is_game_over()]
        if not rows:
            continue
        for p, f in rng.sample(rows, min(per_game, len(rows))):
            jobs.append((key, p, "null", f))
    return jobs


def main() -> int:
    args = sys.argv[1:]
    opt = {"--n": "4000", "--out": "", "--workers": "3", "--drop": ""}
    for k in list(opt):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            del args[i:i + 2]
    mode = args[0]
    n, prefix, workers = int(opt["--n"]), opt["--out"], int(opt["--workers"])
    if mode == "li":
        drop = {x.strip() for x in open(opt["--drop"])} if opt["--drop"] else set()
        jobs = li_jobs(args[1], args[2:], n, drop)
    else:
        jobs = null_jobs(args[1], n)
    path = engine_path()
    print(f"{mode}: {len(jobs):,} searches, Stockfish at {path}, depth {C.ANALYSIS_STANDARD_DEPTH}, Threads "
          f"{C.ANALYSIS_THREADS}, Hash {C.ANALYSIS_HASH_MB} MB, a new game per search, {workers} engines", flush=True)
    t0 = time.time()
    acc = {rule: defaultdict(lambda: [0, 0, 0, 0]) for rule in X.RULES}
    total_s = 0.0
    nodes = 0
    jobs = [j + (path,) for j in jobs]
    with ThreadPoolExecutor(workers) as ex, \
            open(prefix + ".log.tsv", "w") as log, open(prefix + ".set.txt", "w") as st:
        log.write("key\tply\tkind\tfen\tdepth\tnodes\tseconds\tscore\tline\n")
        st.write("key\tply\trule\tkind\ttarget\thit\n")
        for key, ply, kind, fen, depth, nd, secs, score, pv in ex.map(search, jobs):
            total_s += secs
            nodes += nd
            log.write(f"{key}\t{ply}\t{kind}\t{fen}\t{depth}\t{nd}\t{secs:.3f}\t{score}\t{' '.join(pv)}\n")
            b = chess.Board(fen)
            ben = b.turn
            for rule in X.RULES:
                t, c = X.targets(rule, b, ben)
                for k2, lst in (("t", t), ("c", c)):
                    for sq in lst:
                        h = X.hit(rule, b, pv, ben, sq, K)
                        st.write(f"{key}\t{ply}\t{rule}\t{k2}\t{chess.square_name(sq)}\t{int(h)}\n")
                        v = acc[rule][key]
                        if k2 == "t":
                            v[0] += h
                            v[1] += 1
                        else:
                            v[2] += h
                            v[3] += 1
    for e in ENGINES:
        e.quit()
    wall = time.time() - t0
    print(f"engine time {total_s:.0f} s over {len(jobs):,} searches (mean {total_s / max(1, len(jobs)):.3f} s, "
          f"{nodes:,} nodes); wall {wall:.0f} s")
    for rule in X.RULES:
        r = clustered_diff(acc[rule])
        if "d" not in r:
            print(f"  {rule:20s} K={K}: too few (targets {r['nt']}, controls {r['nc']})")
            continue
        print(f"  {rule:20s} K={K}: targets {r['ht']:,}/{r['nt']:,} = {r['rt']:.3f}; controls {r['hc']:,}/{r['nc']:,} = "
              f"{r['rc']:.3f}; difference {r['d']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}], ratio {r['ratio']:.2f}; "
              f"G {r['G']:,} -> L4 {'PASS' if verdict(r) else 'fail'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

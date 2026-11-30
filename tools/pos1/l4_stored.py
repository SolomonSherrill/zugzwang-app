"""POS-1 D: L4 on the stored depth-14 lines of the owner's games (no engine). POSITIONAL.md "L4 as built".

    python tools/pos1/l4_stored.py <copy.db> <out prefix> [--half 0|1] [--K 4,6,10] [--avail <ow_avail.tsv>]

Every position of every Chess.com game's newest complete standard run at ply >= 8 with a stored best line (the side to
move's, move_analyses.pv_uci): the side to move is the beneficiary; for every rule (zugzwang/positional/exploit.py) its
targets and controls, and whether the line goes after each within K plies. Prints, per rule and K, the rate on the
feature's targets and on the controls, their difference with a game-clustered 95 % interval (linearised ratio
estimators), the ratio, and the L4 verdict (difference interval above 0 and ratio >= 1.5). With --avail (the TIMELINE-1
record's AVAILABLE plies per game, ow_windows.py --avail), the same again on quiet positions only: no AVAILABLE event of
either side at a ply in t .. t + K - 1. Writes <out prefix>.set.txt.gz (platform game id, ply, rule, kind, hits per K, and
the first offset at which an AVAILABLE event stands, -1 if none within 16).
"""
from __future__ import annotations

import gzip
import math
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core.database import standard_run_sql  # noqa: E402
from zugzwang.positional import context as Cx  # noqa: E402
from zugzwang.positional import exploit as X  # noqa: E402

Z = 1.959963984540054


def clustered_diff(per_game: dict) -> dict:
    """per_game: g -> [ht, nt, hc, nc]. Rates, difference, its clustered SE, ratio."""
    H = [0, 0, 0, 0]
    for v in per_game.values():
        for i in range(4):
            H[i] += v[i]
    ht, nt, hc, nc = H
    if nt == 0 or nc == 0:
        return {"nt": nt, "nc": nc}
    rt, rc = ht / nt, hc / nc
    G = len(per_game)
    s = 0.0
    for v in per_game.values():
        et = (v[0] - rt * v[1]) / nt
        ec = (v[2] - rc * v[3]) / nc
        s += (et - ec) ** 2
    se = math.sqrt(s * G / max(1, G - 1))
    d = rt - rc
    return {"ht": ht, "nt": nt, "hc": hc, "nc": nc, "rt": rt, "rc": rc, "d": d, "lo": d - Z * se, "hi": d + Z * se,
            "ratio": rt / rc if rc > 0 else float("inf"), "G": G}


def verdict(r: dict) -> bool:
    return "d" in r and r["lo"] > 0 and r["ratio"] >= 1.5


def main() -> int:
    args = sys.argv[1:]
    half = None
    Ks = (4, 6, 10)
    if "--half" in args:
        i = args.index("--half")
        half = int(args[i + 1])
        del args[i:i + 2]
    avail = None
    if "--avail" in args:
        i = args.index("--avail")
        avail = {}
        with open(args[i + 1]) as fa:
            fa.readline()
            for line in fa:
                k, ps = line.rstrip("\n").split("\t")
                avail[k] = {int(p) for p in ps.split(",") if p}
        del args[i:i + 2]
    if "--K" in args:
        i = args.index("--K")
        Ks = tuple(int(k) for k in args[i + 1].split(","))
        del args[i:i + 2]
    path, prefix = args
    if Path(path).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    runs = con.execute(f"""SELECT g.external_id, r.id, r.depth FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')}) ORDER BY g.external_id""").fetchall()
    acc = {(rule, K): defaultdict(lambda: [0, 0, 0, 0]) for rule in X.RULES for K in Ks}
    accq = {(rule, K): defaultdict(lambda: [0, 0, 0, 0]) for rule in X.RULES for K in Ks}
    depths = defaultdict(int)
    n_pos = 0
    games_with = set()
    out = gzip.open(prefix + ".set.txt.gz", "wt")
    out.write("key\tply\trule\tkind\ttarget\t" + "\t".join(f"K{k}" for k in Ks) + "\tavail\n")
    for ext, run, depth in runs:
        key = str(ext)
        if half is not None and Cx.half(key) != half:
            continue
        depths[depth] += 1
        for ply, fen, pv in con.execute("SELECT ply, fen_before, pv_uci FROM move_analyses WHERE run_id = ? AND ply >= 8 "
                                         "ORDER BY ply", (run,)):
            line = pv.split()
            if not line:
                continue
            b = chess.Board(fen)
            if b.is_game_over():
                continue
            n_pos += 1
            games_with.add(key)
            ben = b.turn
            a = avail.get(key, set()) if avail is not None else set()
            off = next((k for k in range(16) if ply + k in a), -1)
            for rule in X.RULES:
                t, c = X.targets(rule, b, ben)
                for kind, lst in (("t", t), ("c", c)):
                    for sq in lst:
                        hs = [X.hit(rule, b, line, ben, sq, K) for K in Ks]
                        out.write(f"{key}\t{ply}\t{rule}\t{kind}\t{chess.square_name(sq)}\t" +
                                  "\t".join(str(int(h)) for h in hs) + f"\t{off}\n")
                        for K, h in zip(Ks, hs):
                            for store, use in ((acc, True), (accq, avail is not None and not 0 <= off < K)):
                                if not use:
                                    continue
                                v = store[(rule, K)][key]
                                if kind == "t":
                                    v[0] += h
                                    v[1] += 1
                                else:
                                    v[2] += h
                                    v[3] += 1
    out.close()
    lab = {None: "both halves", 0: "half A", 1: "half B"}[half]
    print(f"stored lines ({lab}): {n_pos:,} positions with a stored line (ply >= 8) in {len(games_with):,} games "
          f"({sum(depths.values()):,} games of the half have a run); run depths {dict(depths)}")
    zs = defaultdict(list)
    for label, store in (("all positions", acc), ("quiet positions (no TIMELINE-1 AVAILABLE event within K plies)", accq)):
      if store is accq and avail is None:
        continue
      print(f" {label}:")
      for rule in X.RULES:
        for K in Ks:
            r = clustered_diff(store[(rule, K)])
            if "d" not in r:
                print(f"  {rule:20s} K={K:>2}: too few (targets {r['nt']}, controls {r['nc']})")
                continue
            se = (r["hi"] - r["d"]) / Z
            if store is acc:
                zs[K].append(r["d"] / se if se > 0 else 0.0)
            print(f"  {rule:20s} K={K:>2}: targets {r['ht']:,}/{r['nt']:,} = {r['rt']:.3f}; controls {r['hc']:,}/{r['nc']:,}"
                  f" = {r['rc']:.3f}; difference {r['d']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}], ratio {r['ratio']:.2f}; "
                  f"G {r['G']:,} -> L4 {'PASS' if verdict(r) else 'fail'}")
    for K in Ks:
        if zs[K]:
            print(f"  K={K}: mean z of the difference over {len(zs[K])} rules {sum(zs[K]) / len(zs[K]):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

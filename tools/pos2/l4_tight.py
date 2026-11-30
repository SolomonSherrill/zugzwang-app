"""POS-2 B: L4 of the tighter rules (POSITIONAL.md "POS-2"), and seeded examples for reading. No engine.

    python tools/pos2/l4_tight.py stored <copy.db> <out prefix> [--half 0|1] [--cands Wa,Wb,...] [--examples N]
    python tools/pos2/l4_tight.py engine <lines.jsonl> <out prefix> [--cands ...] [--examples N]

stored: every position at ply >= 8 of each Chess.com game's newest complete standard run with a stored best line
(move_analyses.pv_uci, the side to move's, rank 1); the side to move is the beneficiary; --half by POS-1's split
(sha1("pos1:" + id)). engine: a lines file from tools/pos2/engine_lines.py (one JSON object a line: key, ply, fen, pv,
depth, score), the side to move the beneficiary.

For every candidate (zugzwang/positional/tight.py) its targets and matched controls, and whether the line does what the
test says within K = 10 plies. Prints the rate on targets and on controls, the difference with a game-clustered 95 %
interval (tools/pos1/l4_stored.py's estimator), the ratio and the L4 verdict (interval above 0 and ratio >= 1.5), on all
positions and on quiet ones (T1, POS-1's proxy, fires at no position of the line's first K plies nor at the start).
Writes <prefix>.set.txt.gz (key, ply, candidate, kind, target, hit index or -1, quiet). With --examples N, writes
<prefix>.examples.md / .tsv: per candidate N seeded quiet target hits (seed 20261130, one per game) with the BOARD evidence,
the ENGINE evidence (the line, its depth, rank 1, its score, in SAN up to the move) and the sentence.
"""
from __future__ import annotations

import gzip
import json
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.pos1.l4_stored import clustered_diff, verdict  # noqa: E402
from zugzwang.core.database import standard_run_sql  # noqa: E402
from zugzwang.positional import context as Cx  # noqa: E402
from zugzwang.positional import tight as T  # noqa: E402

ALL = tuple(c for cs in T.CANDIDATES.values() for c in cs)


def quiet(board: chess.Board, line: list[str], k: int = T.K) -> bool:
    """T1 fires at no position from the start through the line's first k plies (before each move)."""
    b = board.copy(stack=False)
    if Cx.tactical_flags(b)["T1"]:
        return False
    for u in line[:k]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        if b.is_game_over():
            break
        if Cx.tactical_flags(b)["T1"]:
            return False
    return True


def stored_positions(path: str, half: int | None):
    if Path(path).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
        sys.exit("refusing the live database")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    runs = con.execute(f"""SELECT g.external_id, r.id, r.depth FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE g.source = 'chesscom' AND g.external_id IS NOT NULL AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')}) ORDER BY g.external_id""").fetchall()
    for ext, run, depth in runs:
        key = str(ext)
        if half is not None and Cx.half(key) != half:
            continue
        for ply, fen, pv, cp, mate in con.execute(
                "SELECT ply, fen_before, pv_uci, score_before_cp, score_before_mate FROM move_analyses "
                "WHERE run_id = ? AND ply >= 8 ORDER BY ply", (run,)):
            line = (pv or "").split()
            if line:
                yield key, ply, fen, line, depth, (f"mate {mate}" if mate is not None else f"{cp:+d} cp")


def engine_positions(path: str):
    with open(path) as f:
        for raw in f:
            d = json.loads(raw)
            line = (d.get("pv") or "").split()
            if line:
                yield d["key"], d["ply"], d["fen"], line, d["depth"], d["score"]


def main() -> int:
    args = sys.argv[1:]
    opts = {}
    for flag in ("--half", "--cands", "--examples"):
        if flag in args:
            i = args.index(flag)
            opts[flag] = args[i + 1]
            del args[i:i + 2]
    mode, src, prefix = args
    cands = opts["--cands"].split(",") if "--cands" in opts else list(ALL)
    half = int(opts["--half"]) if "--half" in opts else None
    nex = int(opts.get("--examples", 0))
    gen = stored_positions(src, half) if mode == "stored" else engine_positions(src)
    acc = {c: defaultdict(lambda: [0, 0, 0, 0]) for c in cands}
    accq = {c: defaultdict(lambda: [0, 0, 0, 0]) for c in cands}
    pool = {c: [] for c in cands}
    n_pos, games = 0, set()
    out = gzip.open(prefix + ".set.txt.gz", "wt")
    out.write("key\tply\tcand\tkind\ttarget\thit\tquiet\n")
    for key, ply, fen, line, depth, score in gen:
        b = chess.Board(fen)
        if b.is_game_over():
            continue
        n_pos += 1
        games.add(key)
        ben = b.turn
        q = None
        for c in cands:
            t, ctl = T.targets(c, b, ben)
            if not t and not ctl:
                continue
            if q is None:
                q = quiet(b, line)
            for kind, lst in (("t", t), ("c", ctl)):
                for sq in lst:
                    h = T.hit_at(c, b, line, ben, sq, control=(kind == "c"))
                    out.write(f"{key}\t{ply}\t{c}\t{kind}\t{chess.square_name(sq)}\t{h}\t{int(q)}\n")
                    for store, use in ((acc, True), (accq, q)):
                        if not use:
                            continue
                        v = store[c][key]
                        if kind == "t":
                            v[0] += h >= 0
                            v[1] += 1
                        else:
                            v[2] += h >= 0
                            v[3] += 1
                    if kind == "t" and h >= 0 and q and nex:
                        pool[c].append((key, ply, fen, " ".join(line), depth, score, sq, h))
    out.close()
    lab = {None: "all", 0: "half A", 1: "half B"}[half]
    print(f"{mode} lines ({lab}): {n_pos:,} positions in {len(games):,} games; K = {T.K}")
    for label, store in (("all positions", acc), ("quiet positions (T1 silent along the line's first K plies)", accq)):
        print(f" {label}:")
        for c in cands:
            r = clustered_diff(store[c])
            if "d" not in r:
                print(f"  {c:3s} ({T.FEATURE_OF[c]}): too few (targets {r['nt']}, controls {r['nc']})")
                continue
            print(f"  {c:3s} ({T.FEATURE_OF[c]:15s}): targets {r['ht']:,}/{r['nt']:,} = {r['rt']:.3f}; controls "
                  f"{r['hc']:,}/{r['nc']:,} = {r['rc']:.3f}; difference {r['d']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}], "
                  f"ratio {r['ratio']:.2f}; G {r['G']:,} -> L4 {'PASS' if verdict(r) else 'fail'}")
    if nex:
        rng = random.Random(20261130)
        rows = []
        for c in cands:
            p = sorted(set(pool[c]))
            rng.shuffle(p)
            seen = set()
            for key, ply, fen, line, depth, score, sq, h in p:
                if len([r for r in rows if r[0] == c]) >= nex:
                    break
                if key in seen:
                    continue
                seen.add(key)
                b = chess.Board(fen)
                ln = line.split()
                rows.append((c, key, ply, fen, T.evidence(c, b, b.turn, sq),
                             f"depth {depth}, rank 1, {score} for the side to move: {T.numbered(b, ln, h)}",
                             T.sentence(c, b, ln, b.turn, sq, h)))
        md = [f"# POS-2 examples ({mode} lines, {lab}; seed 20261130, quiet, one per game)", ""]
        with open(prefix + ".examples.tsv", "w") as ft:
            ft.write("item\tcand\tkey\tply\tfen\tboard\tengine\tsentence\n")
            for i, (c, key, ply, fen, ev, eng, sent) in enumerate(rows, 1):
                ft.write(f"X{i}\t{c}\t{key}\t{ply}\t{fen}\t{ev}\t{eng}\t{sent}\n")
                md += [f"## X{i} — {c}: {key} ply {ply}", "", f"- BOARD: `{fen}` — {ev}", f"- ENGINE: {eng}",
                       f"- Sentence: **{sent}**", ""]
        open(prefix + ".examples.md", "w").write("\n".join(md))
        print(f"{len(rows)} examples -> {prefix}.examples.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

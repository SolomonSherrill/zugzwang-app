"""POS-1: the positions table (POSITIONAL.md "The analysis plan"). No engine.

    python tools/pos1/positions.py li <out.tsv> <li_2026-08.jsonl> [<li_2026-09.jsonl> ...] [--workers 4]
    python tools/pos1/positions.py ow <out.tsv> <copy.db> [--workers 4]

One row per position (plies t >= 8, t = s mod 4, s from the game's key): the set, key, half, ply, the mover, ratings and
band, speed, time pressure, opening and pawn-structure family, phase (the app's Lichess divider), material, E_t (the mover's
win probability, the app's formula, 0-100), E at t+4, t+8, t+16 in the same side's view, the result in the mover's view,
the first offset in the window at which each tactics proxy fires (T1-T3, and the evaluation swing S), and every feature's
value for the mover and the opponent. Writes to .work/pos1/ (gitignored). Never the live database.
"""
from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.divider import divide, phase_at  # noqa: E402
from zugzwang.positional import context as Cx  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402

NS = (4, 8, 16)
WINDOW = 16
SWING_CP = 100
CLAMP = 1000

HEAD = (["set", "key", "half", "ply", "mover", "account", "rating", "opp_rating", "band", "speed", "pressure", "eco_fam",
         "struct", "phase", "mat", "E", "E4", "E8", "E16", "score", "T1", "T2", "T3", "S"]
        + [f"{n}" for n in Fe.FEATURES])


def band(r: int | None) -> str:
    if r is None:
        return "?"
    if r < 1000:
        return "<1000"
    if r >= 2400:
        return "2400+"
    lo = (r // 200) * 200
    return f"{lo}-{lo + 199}"


def first(flags: list[bool], t: int) -> int:
    for k in range(WINDOW):
        if t + k < len(flags) and flags[t + k]:
            return k
    return -1


def rows_for_game(g: dict) -> list[str]:
    """g: key, set, sans or ucis, wp_white (list over positions 0..len: White's win probability 0-1, or None), ratings,
    accounts, tc, eco, result (1, 0.5, 0 for White), clocks (after each move, seconds or None), base (seconds)."""
    key = g["key"]
    b = chess.Board()
    boards = [b.copy(stack=False)]
    for mv in g["moves"]:
        b.push(mv)
        boards.append(b.copy(stack=False))
    n = len(g["moves"])
    middle, end = divide([x.board_fen() for x in boards])
    wpw = g["wp_white"]
    cpw = g.get("cp_white")
    flags = {k: [False] * (n + 1) for k in ("T1", "T2", "T3", "S")}
    for i in range(8, n + 1):
        f = Cx.tactical_flags(boards[i])
        for k in ("T1", "T2", "T3"):
            flags[k][i] = f[k]
        if cpw is not None and i < n and cpw[i] is not None and cpw[i + 1] is not None:
            flags["S"][i] = abs(cpw[i + 1] - cpw[i]) >= SWING_CP
    s = Cx.ply_offset(key)
    hf = Cx.half(key)
    out = []
    spd = g["speed"]
    for t in range(8, n + 1):
        if t % 4 != s:
            continue
        if wpw[t] is None:
            continue
        bd = boards[t]
        if bd.is_game_over():
            continue
        mover = bd.turn
        def mv(x):
            return None if x is None else (x if mover == chess.WHITE else 1 - x)
        E = mv(wpw[t])
        Es = []
        for N in NS:
            Es.append("" if t + N > n or wpw[t + N] is None else f"{100 * mv(wpw[t + N]):.2f}")
        res = g["result"]
        score = "" if res is None else f"{100 * (res if mover == chess.WHITE else 1 - res):.0f}"
        rating = g["we"] if mover == chess.WHITE else g["be"]
        opp = g["be"] if mover == chess.WHITE else g["we"]
        clk = g["clk"][t - 2] if t >= 2 and g["clk"] and t - 2 < len(g["clk"]) else None
        pressure = "" if clk is None or not g["base"] else ("1" if clk < 0.1 * g["base"] else "0")
        mat = Cx.material(bd, mover) - Cx.material(bd, not mover)
        vals = Fe.values(bd)
        fv = [f"{vals[f][0 if mover == chess.WHITE else 1]}:{vals[f][1 if mover == chess.WHITE else 0]}"
              for f in Fe.FEATURES]
        acct = g["w"] if mover == chess.WHITE else g["b"]
        out.append("\t".join([g["set"], key, str(hf), str(t), "w" if mover else "b", acct or "", str(rating or ""),
                              str(opp or ""), band(rating), spd, pressure, Cx.opening_family(g["eco"]),
                              Cx.structure_family(bd), phase_at(t, middle, end), str(mat), f"{100 * E:.2f}", *Es, score,
                              *(str(first(flags[k], t)) for k in ("T1", "T2", "T3")),
                              str(first(flags["S"], t) if cpw is not None else ""), *fv]))
    return out


def li_eval(e: str | None) -> tuple[int | None, int | None]:
    """Lichess's [%eval] (White's view) to (cp, mate) in White's view."""
    if e is None:
        return None, None
    if e.startswith("#"):
        return None, int(e[1:])
    return round(float(e) * 100), None


def li_game(line: str) -> dict | None:
    j = json.loads(line)
    b = chess.Board()
    moves = []
    try:
        for s in j["san"]:
            m = b.parse_san(s)
            moves.append(m)
            b.push(m)
    except ValueError:
        return None
    n = len(moves)
    wp = [None] * (n + 1)
    cp = [None] * (n + 1)
    wp[0] = win_prob(20, None)
    cp[0] = 20
    for i, e in enumerate(j["ev"]):
        c, m = li_eval(e)
        if c is None and m is None:
            continue
        wp[i + 1] = win_prob(c, m)
        cp[i + 1] = max(-CLAMP, min(CLAMP, c)) if c is not None else (CLAMP if m > 0 else -CLAMP)
    if b.is_checkmate():
        wp[n] = 0.0 if b.turn == chess.WHITE else 1.0
        cp[n] = -CLAMP if b.turn == chess.WHITE else CLAMP
    res = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(j["res"])
    base = int(j["tc"].split("+")[0])
    return {"key": j["id"], "set": "li", "moves": moves, "wp_white": wp, "cp_white": cp, "we": j["we"], "be": j["be"],
            "w": j["w"], "b": j["b"], "speed": Cx.speed(j["tc"]), "eco": j["eco"], "result": res, "clk": j["clk"],
            "base": base}


def li_worker(line: str) -> list[str]:
    g = li_game(line)
    return rows_for_game(g) if g else []


def main() -> int:
    args = sys.argv[1:]
    workers = 4
    if "--workers" in args:
        i = args.index("--workers")
        workers = int(args[i + 1])
        del args[i:i + 2]
    mode, out = args[0], Path(args[1])
    t0 = time.time()
    games = positions = 0
    with open(out, "w") as fo, Pool(workers) as pool:
        fo.write("\t".join(HEAD) + "\n")
        if mode == "li":
            for path in args[2:]:
                with open(path) as fi:
                    for rows in pool.imap(li_worker, fi, chunksize=64):
                        games += 1
                        positions += len(rows)
                        for r in rows:
                            fo.write(r + "\n")
        elif mode == "ow":
            from tools.pos1.ow_games import ow_games  # noqa: E402
            db = args[2]
            if Path(db).resolve() == (Path.home() / ".zugzwang" / "zugzwang.db").resolve():
                sys.exit("refusing the live database")
            for rows in pool.imap(rows_for_game, ow_games(db), chunksize=16):
                games += 1
                positions += len(rows)
                for r in rows:
                    fo.write(r + "\n")
    print(f"{mode}: {games:,} games, {positions:,} positions, {time.time() - t0:.0f} s, {workers} workers -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

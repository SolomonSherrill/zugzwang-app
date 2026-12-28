"""CONCEPTS-0 C: the quiet pairs (EXPLANATIONS.md "CONCEPTS-0", Q). No engine: stored rows only.

    .venv/bin/python tools/concepts0/pairs.py his|lichess [--limit N]     # .work/xp/CONCEPTS-0/pairs_<corpus>.jsonl

A pair is two moves from one position with their stored lines: kind "bp" the best move against the played one (ply N+1's stored line after
it), "b2" and "b3" the best line against the second and third stored ones. One JSON line per quiet pair: the key, ply, side, phase, the gap y in win
probability, the lines up to their horizons, each concept's net value (the mover's less the opponent's) at the first horizon less the second
(d), and on the boards right after the two moves (d1). Counts of what left the population, by reason, in review/scratch/concepts0/.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import islice

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402
from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core.classification import win_prob  # noqa: E402
from zugzwang.core.move_effects import concepts as K  # noqa: E402
from zugzwang.core.pv_reading import read_line  # noqa: E402
from zugzwang.positional.context import best_see  # noqa: E402

HMIN, HMAX = 6, 10
#: the quiet definition's version: 1 the plan's Q, which missed its bar (a marker: 20 of 30 quiet); 2 adds what its failures share (2026-12-25), silencing only:
#: no capture winning 1 or more for either side, before the moves or at a horizon; every capture retaken at once on its square; no passed pawn two steps or
#: fewer from promoting
QUIET = 2
MAT = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def balance(b: chess.Board, c: bool) -> int:
    return sum(v * (chess.popcount(b.pieces_mask(pt, c)) - chess.popcount(b.pieces_mask(pt, not c))) for pt, v in MAT.items())


def quiet_move(b: chess.Board, m: chess.Move) -> bool:
    return not b.is_capture(m) and not m.promotion and not b.gives_check(m)


def won_by_either(b: chess.Board) -> bool:
    """Whether a side has a capture winning 1 or more, were it to move (no check on the board)."""
    o = b.copy(stack=False)
    o.push(chess.Move.null())
    return best_see(b) >= 1 or best_see(o) >= 1


def racing(b: chess.Board) -> bool:
    return any(chess.square_rank(s) in ((5, 6) if c else (2, 1)) for c in (True, False) for s in D.FUNCS["passed"](b, c)[1])


def walk(fen: str, ucis: list[str]):
    """The line to its horizon: (boards after ply 0..t*, t*, had a capture), or a reason string."""
    b = chess.Board(fen)
    me, start = b.turn, balance(b, b.turn)
    boards, caps, owed = [b.copy(stack=False)], False, None
    for t in range(1, HMAX + 1):
        if t > len(ucis):
            return "line short"
        m = chess.Move.from_uci(ucis[t - 1])
        if m not in b.legal_moves:
            return "line illegal"
        if m.promotion:
            return "promotion"
        if owed is not None and m.to_square != owed:
            return "a capture not retaken at once"
        caps |= b.is_capture(m)
        b.push(m)
        owed = m.to_square if balance(b, me) != start else None
        boards.append(b.copy(stack=False))
        if t < HMIN or b.is_check():
            continue
        if t < len(ucis):
            nxt = chess.Move.from_uci(ucis[t])
            if nxt in b.legal_moves and b.is_capture(nxt):
                continue
        if b.is_game_over():
            return "game over"
        if won_by_either(b):
            continue
        if racing(b):
            return "a pawn about to promote"
        return (boards, t, caps) if balance(b, me) == start else "material"
    return "unsettled"


def forcing(fen: str, line: list[str]) -> bool:
    me = chess.Board(fen).turn
    return CO.proven(read_line(fen, line, me, 0)) or CO.proven(read_line(fen, line, me, 1))


def lines_of(m) -> list[dict]:
    out = []
    for ln in m.lines or []:
        u = ln.get("uci")
        u = list(u) if isinstance(u, list) else (u or "").split()
        if u:
            out.append({"cp": ln.get("cp"), "mate": ln.get("mate"), "uci": u})
    return out


def game_pairs(g: dict) -> tuple[list[dict], Counter]:
    from tools.points0.measure import hung_net
    from zugzwang.core.compose import explain_ply_full
    from zugzwang.core.divider import divide, phase_at
    from zugzwang.core.explain import stored_ply_row
    from zugzwang.core.explain_text import UNKNOWN_SIDE
    plies, final = g["plies"], g["final"]
    n = Counter()
    out = []
    if not plies:
        return out, Counter({"game without plies": 1})
    middle, end = divide([m.fen_before.split(" ", 1)[0] for m in plies])
    rows = {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": m.hard_only_move} for m in plies}
    moments = {m.ply for c in ("white", "black") for m in CO.moments_for_run(plies, final, c, None)}
    for i, m in enumerate(plies):
        n["plies"] += 1
        if m.is_book:
            n["out: book"] += 1
            continue
        b = chess.Board(m.fen_before)
        if b.is_check():
            n["out: in check"] += 1
            continue
        ls = lines_of(m)
        best = (m.pv_uci or "").split()
        if not best or best[0] != m.best_uci or m.score_before_cp is None or not ls:
            n["out: no best line, or a mate"] += 1
            continue
        if not quiet_move(b, chess.Move.from_uci(best[0])):
            n["out: the best move is not quiet"] += 1
            continue
        if won_by_either(b):
            n["out: something can be won before the move"] += 1
            continue
        if racing(b):
            n["out: a pawn about to promote before the move"] += 1
            continue
        wp = win_prob(m.score_before_cp, None)
        side = "white" if b.turn else "black"
        cands = []
        nxt = plies[i + 1] if i + 1 < len(plies) else None
        if m.played_uci != best[0]:
            if m.score_after_cp is None:
                n["bp out: a mate or no score after"] += 1
            else:
                ref = (nxt.pv_uci or "").split() if nxt is not None else (lines_of(type("X", (), {"lines": final}))[:1] or [{"uci": []}])[0]["uci"]
                cands.append(("bp", [m.played_uci, *ref], wp - win_prob(m.score_after_cp, None)))
        for k in (1, 2):
            if len(ls) > k and ls[k]["mate"] is None and ls[k]["cp"] is not None and ls[0]["cp"] is not None and ls[0]["uci"][0] == best[0]:
                cands.append((f"b{k + 1}", ls[k]["uci"], win_prob(ls[0]["cp"], None) - win_prob(ls[k]["cp"], None)))
        if not cands:
            continue
        a = walk(m.fen_before, best)
        if isinstance(a, str):
            n["out: best line, " + a] += 1
            continue
        if forcing(m.fen_before, best):
            n["out: best line forcing"] += 1
            continue
        va = v1a = None
        for kind, line, y in cands:
            n[f"{kind} seen"] += 1
            mv = chess.Move.from_uci(line[0])
            if mv not in b.legal_moves or not quiet_move(b, mv):
                n[f"{kind} out: the other move is not quiet"] += 1
                continue
            z = walk(m.fen_before, line)
            if isinstance(z, str):
                n[f"{kind} out: other line, {z}"] += 1
                continue
            if forcing(m.fen_before, line):
                n[f"{kind} out: other line forcing"] += 1
                continue
            if kind == "bp" or m.played_uci == best[0]:
                why = None
                if m.ply in moments:
                    why = "a coach moment"
                elif kind == "bp" and hung_net(m.fen_before, m.played_uci, line[1] if len(line) > 1 else ""):
                    why = "hung"
                else:
                    full = explain_ply_full(rows, m.ply, g["player"] or UNKNOWN_SIDE, final_lines=final)
                    if full.findings or full.pv_claims:
                        why = "the app's rules speak"
                if why:
                    n[f"{kind} out: {why}"] += 1
                    continue
            if va is None:
                va, v1a = D.net(a[0][-1], b.turn), D.net(a[0][1], b.turn)
            vb, v1b = D.net(z[0][-1], b.turn), D.net(z[0][1], b.turn)
            n[f"{kind} quiet"] += 1
            out.append({"key": g["key"], "half": g["half"], "ply": m.ply, "side": side, "his": g["player"] == side, "kind": kind,
                        "phase": phase_at(i, middle, end), "taper": K.phase(b), "wp": round(wp, 5), "y": round(y, 5), "label": m.classification,
                        "played": m.played_uci, "fen": m.fen_before, "a": best[:a[1]], "b": line[:z[1]], "nocap": not (a[2] or z[2]),
                        "stm": (a[1] - z[1]) % 2 * (1 if a[1] % 2 == 0 else -1),
                        "d": [x - w for x, w in zip(va, vb)], "d1": [x - w for x, w in zip(v1a, v1b)]})
    return out, n


_DB = None


def his_rows() -> list[tuple]:
    from zugzwang.core.db.model import standard_run_sql
    C.refuse_live(C.COPY)
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    mine = "g.mine = 1" if "mine" in {r[1] for r in con.execute("PRAGMA table_info(games)")} else "1"
    return con.execute(f"""SELECT r.id, g.id, COALESCE(g.external_id, 'local-' || g.id), g.source, g.player_color, r.classifier_version, g.pgn
        FROM analysis_runs r JOIN games g ON g.id = r.game_id WHERE {mine} AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL AND {standard_run_sql('r2')})
        ORDER BY r.id""").fetchall()


def his_game(row: tuple):
    global _DB
    from zugzwang.core.database import Database
    if _DB is None:
        _DB = Database(C.COPY, read_only=True)
    run_id, gid, ext, source, colour, version, pgn = row
    if colour not in ("white", "black"):
        return [], Counter({"game out: no side": 1})
    if '[SetUp "1"]' in (pgn or ""):
        return [], Counter({"game out: not a standard start": 1})
    key = f"friends:{ext}" if source == "friends" else str(ext)
    run = _DB.load_review_run(gid, run_id)
    out, n = game_pairs({"key": key, "half": C.half(key), "plies": _DB.load_move_analyses(run_id), "final": run.final_lines or [], "player": colour})
    n["games"] += 1
    n[f"classifier version {version}"] += 1
    return out, n


def li_game(line: str):
    from zugzwang.core.db.model import MoveAnalysis
    d = json.loads(line)
    if d.get("error"):
        return [], Counter({"game out: analysis error": 1})
    out, n = game_pairs({"key": d["id"], "half": d["half"], "plies": [MoveAnalysis(**m) for m in d["plies"]], "final": d["final_lines"], "player": None})
    n["games"] += 1
    return out, n


def main() -> int:
    corpus = sys.argv[1]
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    t0 = time.time()
    fn, src = (his_game, his_rows()) if corpus == "his" else (li_game, open(C.DATA / "lichess_analysed.jsonl"))
    n: Counter = Counter()
    tot = 0
    path = C.DATA / f"pairs_{corpus}{'_try' if limit else ''}.jsonl"
    with open(path, "w") as f, ProcessPoolExecutor(C.WORKERS) as ex:
        for out, k in ex.map(fn, islice(src, limit), chunksize=8):
            n.update(k)
            for r in out:
                f.write(json.dumps(r, separators=(",", ":")) + "\n")
                tot += 1
    lines = [f"CONCEPTS-0 C, the quiet pairs, {corpus}, definition {QUIET}: {tot} pairs; {time.time() - t0:.0f} s, {C.WORKERS} processes, load {C.load_avg()}"]
    lines += [f"  {k}: {v}" for k, v in sorted(n.items())]
    print("\n".join(lines))
    if not limit:
        C.SCRATCH.mkdir(parents=True, exist_ok=True)
        (C.SCRATCH / f"pairs_{corpus}_q{QUIET}.out").write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

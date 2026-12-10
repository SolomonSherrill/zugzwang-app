"""SKILLS-0 B (COACH.md "SKILLS-0", S2-S4): every move of his with its loss, and every costly move (L >= 0.10) with its one area
(S3) and its candidate subgroups (S4), from the stored analysis. No engine.

    python tools/skills0/labels.py [--limit N]      # .work/skills0/b_moves.jsonl.gz, b_games.jsonl.gz

Per game: the latest complete standard run, the coach's moments by today's code (K3, K4: `coach.moments_for_run`, as POINTS-0's
K3'/K4'), the PGN's clocks (K2), the book flags, the phases (divider), K5' (`tools.points0.measure.hung_net`), K7 by side, the move at
their king (S3.9), the themes of each forcing line, the loose piece's piece and how, the material, the opening family and the moves since the
book, and for positional play the families of EVAL-0's concepts (S4).
"""
from __future__ import annotations

import gzip
import io
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.skills0 import common as C  # noqa: E402

WORKERS = 2
VALUES = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}

# ── S3: the areas ──
AREAS = ("time", "defending", "tactics", "openings", "endgames", "converting", "worse", "attacking", "positional")
AREA_NAMES = {"time": "Time", "defending": "Defending", "tactics": "Tactics", "openings": "Openings", "endgames": "Endgames",
              "converting": "Converting won positions", "worse": "Defending worse positions", "attacking": "Attacking",
              "positional": "Positional play", "other": "Other mistakes"}


def area(f: dict, drop: frozenset = frozenset()) -> tuple[str, str | None]:
    """S3: (the area, its first split) of a costly move, the first rule that holds; areas in *drop* are skipped (S5's merge).
    *f*: time_low, allowed, missed, forcing_opp, forcing_me, hung, book, phase, wp, best_at_king, played_at_king."""
    moment = f["allowed"] or f["missed"]
    steps = [
        ("time", None, bool(f.get("time_low"))),
        ("defending", "threats", f["allowed"] or (not moment and f["forcing_opp"])),
        ("tactics", None, f["missed"] or (not moment and f["forcing_me"])),
        ("defending", "loose", f["hung"]),
        ("openings", None, f["book"] or f["phase"] == "opening"),
        ("endgames", None, f["phase"] == "endgame"),
        ("converting", None, f["wp"] is not None and f["wp"] >= 0.70),
        ("worse", None, f["wp"] is not None and f["wp"] < 0.30),
        ("attacking", None, f["best_at_king"] and not f["played_at_king"]),
        ("positional", None, True),
    ]
    for a, part, ok in steps:
        if ok and a not in drop:
            return a, part
    return "other", None


# ── S4: the subgroups ──
PRIMARY_GROUP = {"smotheredMate": "other mates", "backRankMate": "other mates", "mateIn1": "mates in one",
                 "mateIn2": "mates in two", "knightFork": "forks", "fork": "forks", "discoveredAttack": "discovered attacks",
                 "doubleCheck": "discovered attacks", "skewer": "skewers", "pin": "pins", "hangingPiece": "loose pieces",
                 "trappedPiece": "trapped pieces"}


def theme_group(themes: list[str], _mate_in: int | None, mate: bool) -> str:
    """S4: the group of the line's primary theme (`coach.primary`, by the coach's PRIORITY: a back-rank or smothered mate before a mate
    in one); a mating line whose primary theme names no group: "other mates" (S4's "longer"); the rest "other". *mate_in* is unused."""
    from zugzwang.core.coach import primary
    g = PRIMARY_GROUP.get(primary(list(themes)) or "")
    if g:
        return g
    return "other mates" if mate else "other"


PIECE_GROUP = {1: "a pawn", 2: "a knight or bishop", 3: "a knight or bishop", 4: "a rook", 5: "the queen"}


def loose_split(fen_before: str, played: str, reply: str) -> tuple[str | None, str | None]:
    """S4: (the piece the reply takes, how it came loose)."""
    import chess

    from zugzwang.core.themes import unsafe
    b = chess.Board(fen_before)
    pm = chess.Move.from_uci(played)
    after = b.copy()
    after.push(pm)
    try:
        mv = chess.Move.from_uci(reply)
    except ValueError:
        return None, None
    if mv not in after.legal_moves or not after.is_capture(mv):
        return None, None
    sq = mv.to_square
    if after.is_en_passant(mv):
        return "a pawn", ("moved it into a take" if pm.to_square == (sq - 8 if after.turn == chess.WHITE else sq + 8)
                          else "opened a line to it")
    piece = PIECE_GROUP.get(after.piece_type_at(sq))
    if sq == pm.to_square:
        how = "moved it into a take"
    elif sq in b.attacks(pm.from_square) and sq not in after.attacks(pm.to_square):
        how = "took away its guard"
    elif b.piece_at(sq) is not None and b.piece_at(sq).color == b.turn and unsafe(b, sq):
        how = "left it where it was"
    else:
        how = "opened a line to it"
    return piece, how


def endgame_material(fen: str) -> str:
    """S4: the pieces on the board, kings and pawns aside, both sides."""
    import chess
    b = chess.Board(fen)
    kinds = {p.piece_type for p in b.piece_map().values() if p.piece_type not in (chess.KING, chess.PAWN)}
    if not kinds:
        return "pawns only"
    if kinds == {chess.ROOK}:
        return "rooks"
    if kinds <= {chess.KNIGHT, chess.BISHOP}:
        return "minor pieces"
    if kinds == {chess.QUEEN}:
        return "queens"
    if chess.ROOK in kinds and kinds <= {chess.ROOK, chess.KNIGHT, chess.BISHOP}:
        return "rooks and minor pieces"
    return "other"


def lead_group(lead: int, worse: bool = False) -> str:
    """S4: converting by his material lead; defending worse positions by his deficit."""
    if not worse:
        return "a piece or more up" if lead >= 3 else "a pawn or two up" if lead >= 1 else "winning without extra material"
    return "a piece or more down" if lead <= -3 else "a pawn or two down" if lead <= -1 else "level material or ahead"


def since_group(book: bool, since: int | None) -> str:
    if book:
        return "in the book"
    if since is None:
        return "in the book"
    return "1-4 moves after the book" if since <= 4 else "5-8 moves after the book" if since <= 8 else "9 or more after the book"


# ── S3.9 ──
def zone_attackers(board, side) -> int:
    import chess
    k = board.king(not side)
    if k is None:
        return 0
    seen = set()
    for sq in [k, *chess.SquareSet(chess.BB_KING_ATTACKS[k])]:
        seen.update(board.attackers(side, sq))
    return len(seen)


def at_king(fen: str, uci: str | None) -> bool:
    """S3.9: the move gives check, or after it the mover's pieces attacking their king zone number at least 2 and more than before."""
    import chess
    if not uci:
        return False
    b = chess.Board(fen)
    try:
        m = chess.Move.from_uci(uci)
    except ValueError:
        return False
    if m not in b.legal_moves:
        return False
    if b.gives_check(m):
        return True
    side = b.turn
    before = zone_attackers(b, side)
    b.push(m)
    after = zone_attackers(b, side)
    return after >= 2 and after > before


def positional_family(m: dict) -> tuple[str, dict]:
    """S4: the family with the most concepts better for him on the best line's board (net of worse), material left out."""
    from tools.points0.quiet import HARM, diff
    from zugzwang.core.move_effects import concepts as K
    d = diff({"key": m["key"], "ply": m["ply"], "L": m["L"], "fen": m["fen"], "best": m["best"], "pv": m["pv"],
              "played": m["played"], "reply": m["reply"]})
    if d is None:
        return "other", {}
    net = Counter()
    for n, v in zip(K.NAMES, d["d"]):
        fam = K.FAMILY[n]
        if K.FAMILY_NAMES[fam].lower().startswith("material"):
            continue
        o = -v if n in HARM else v
        if o > 1e-9:
            net[K.FAMILY_NAMES[fam]] += 1
        elif o < -1e-9:
            net[K.FAMILY_NAMES[fam]] -= 1
    if not net:
        return "other", {}
    top = max(net.values())
    best = [k for k, v in net.items() if v == top]
    return (best[0] if top > 0 and len(best) == 1 else "other"), dict(net)


_DB = None


def _init():
    global _DB
    from zugzwang.core.database import Database
    C.refuse_live(C.COPY)
    _DB = Database(C.COPY, read_only=True)


def runs() -> list[tuple]:
    from zugzwang.core.database import standard_run_sql
    C.refuse_live(C.COPY)
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT r.id, g.id, COALESCE(g.external_id, 'local-' || g.id), g.source, g.player_color, g.result,
            g.speed, g.played_at, g.opening_name, g.pgn
        FROM games g JOIN analysis_runs r ON r.game_id = g.id
        WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')})
        ORDER BY r.id""").fetchall()
    con.close()
    return rows


def game(row) -> dict:
    try:
        return _game(row)
    except Exception as e:  # noqa: BLE001 (counted, never hidden)
        import traceback
        return {"error": f"{type(e).__name__}: {e}"[:300], "tb": traceback.format_exc()[-1200:], "key": str(row[2])}


def _game(row) -> dict:
    import chess
    import chess.pgn

    from tools.points0.measure import clock_before_move, hung_net, loss, time_low
    from zugzwang.core import coach as CO
    from zugzwang.core import game_report as GR
    from zugzwang.core.classification import win_prob
    from zugzwang.core.divider import divide, phase_at
    from zugzwang.core.insights_v2 import family
    from zugzwang.core.pv_reading import read_line
    from zugzwang.core.themes import balance

    run_id, gid, ext, source, colour, result, speed, played_at, opening, pgn = row
    key = f"friends:{ext}" if source == "friends" else str(ext)
    base = {"key": key, "gid": gid, "run_id": run_id, "source": source, "half": C.half(key)}
    if colour not in ("white", "black"):
        return {**base, "drop": "no side"}
    pg = chess.pgn.read_game(io.StringIO(pgn or ""))
    if pg is None:
        return {**base, "drop": "no PGN"}
    if pg.headers.get("SetUp") == "1" or pg.headers.get("Variant", "Standard") not in ("Standard", "Chess"):
        return {**base, "drop": "not a standard start"}
    plies = _DB.load_move_analyses(run_id)
    if not plies:
        return {**base, "drop": "no plies"}
    run = _DB.load_review_run(gid, run_id)
    final_lines = run.final_lines or []
    want = chess.WHITE if colour == "white" else chess.BLACK
    nodes = list(pg.mainline())
    moves = [n.move.uci() for n in nodes]
    clocks = [n.clock() for n in nodes]
    tc = GR.parse_time_control(pg.headers.get("TimeControl"))
    matches = len(moves) == len(plies) and all(m.played_uci == moves[m.ply] for m in plies if m.ply < len(moves))
    clocked = bool(tc) and matches and bool(clocks) and all(c is not None for c in clocks)
    moments = CO.moments_for_run(plies, final_lines, colour, None)
    allowed = {m.ply: m for m in moments if m.kind == "threat" and m.outcome == "missed"}
    missed = {m.ply: m for m in moments if m.kind == "chance" and m.outcome == "missed"}
    middle, end = divide([m.fen_before.split(" ", 1)[0] for m in plies])
    exit_ply = next((i for i, m in enumerate(plies) if not m.is_book), None)
    fam = family(opening)
    out = []
    since = 0
    for i, m in enumerate(plies):
        b = chess.Board(m.fen_before)
        if b.turn != want:
            continue
        if exit_ply is not None and i >= exit_ply and not m.is_book:
            since += 1
        L = loss((m.score_before_cp, m.score_before_mate), (m.score_after_cp, m.score_after_mate))
        if L is None:
            continue
        mv = {"key": key, "ply": m.ply, "L": round(L, 6)}
        if L < C.COSTLY:
            out.append(mv)
            continue
        wp = win_prob(m.score_before_cp, m.score_before_mate)
        phase = phase_at(i, middle, end)
        cb = clock_before_move(clocks, m.ply, tc[0]) if clocked else None
        tl = time_low(cb, tc[0] if clocked else None)
        ref = CO._refutation(plies, final_lines, i)
        after = b.copy()
        after.push_uci(m.played_uci)
        same_next = i + 1 >= len(plies) or plies[i + 1].fen_before.split()[:4] == after.fen().split()[:4]
        hung = bool(ref) and same_next and hung_net(m.fen_before, m.played_uci, ref[0])
        pv = [u for u in (m.pv_uci or "").split() if u]
        f_me = f_opp = False
        th_me = th_opp = None
        if pv:
            lr = read_line(m.fen_before, pv, want, 0)
            if CO.proven(lr):
                f_me = True
                setup = (plies[i - 1].fen_before, plies[i - 1].played_uci) if i > 0 else (None, None)
                th_me = [CO.line_themes(m.fen_before, CO.trimmed(lr), *setup), lr.mate, lr.mate_on]
        if ref and same_next:
            rd = read_line(m.fen_before, [m.played_uci, *ref], want, 1)
            if CO.proven(rd):
                f_opp = True
                th_opp = [CO.line_themes(after.fen(), CO.trimmed(rd), m.fen_before, m.played_uci), rd.mate, rd.mate_on]
        f = {"time_low": tl, "allowed": m.ply in allowed, "missed": m.ply in missed, "forcing_opp": f_opp, "forcing_me": f_me,
             "hung": hung, "book": bool(m.is_book), "phase": phase, "wp": wp,
             "best_at_king": at_king(m.fen_before, m.best_uci), "played_at_king": at_king(m.fen_before, m.played_uci)}
        a, part = area(f)
        mv.update({"area": a, "part": part, **{k: v for k, v in f.items() if k != "wp"}, "wp": round(wp, 6),
                   "fen": m.fen_before, "played": m.played_uci, "best": m.best_uci, "pv": pv[:10], "reply": (ref or [])[:10],
                   "clock_before": cb, "base": tc[0] if tc else None, "label": m.classification,
                   "lead": balance(b, want), "family": fam,
                   "since": since if (exit_ply is not None and i >= exit_ply and not m.is_book) else None,
                   "allowed_themes": allowed[m.ply].themes if m.ply in allowed else None,
                   "allowed_mate": [allowed[m.ply].mate, len(allowed[m.ply].line)] if m.ply in allowed else None,
                   "missed_themes": missed[m.ply].themes if m.ply in missed else None,
                   "missed_mate": [missed[m.ply].mate, len(missed[m.ply].line)] if m.ply in missed else None,
                   "th_me": th_me, "th_opp": th_opp})
        if a == "positional":
            mv["pfam"], mv["pnet"] = positional_family(mv)
        out.append(mv)
    return {**base, "colour": colour, "result": result, "speed": speed or "none", "played_at": played_at,
            "month": (played_at or "")[:7], "family": fam, "clocked": clocked, "moves": out}


def main() -> int:
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    rows = runs()
    if limit:
        rows = rows[:limit]
    t0 = time.time()
    print(f"labels: {len(rows)} runs, {WORKERS} workers, load {C.load_avg()}", flush=True)
    n = Counter()
    with gzip.open(C.DATA / "b_moves.jsonl.gz", "wt") as fm, gzip.open(C.DATA / "b_games.jsonl.gz", "wt") as fg, \
            ProcessPoolExecutor(WORKERS, initializer=_init) as ex:
        for g in ex.map(game, rows, chunksize=8):
            if "error" in g:
                n["error"] += 1
                fg.write(json.dumps(g) + "\n")
                continue
            if "drop" in g:
                n["drop: " + g["drop"]] += 1
                fg.write(json.dumps(g) + "\n")
                continue
            moves = g.pop("moves")
            g["n_moves"] = len(moves)
            n["games"] += 1
            n["moves"] += len(moves)
            for mv in moves:
                if "area" in mv:
                    n["costly"] += 1
                fm.write(json.dumps(mv) + "\n")
            fg.write(json.dumps(g) + "\n")
    print(f"done in {time.time() - t0:.0f} s, load {C.load_avg()}: {dict(sorted(n.items()))}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

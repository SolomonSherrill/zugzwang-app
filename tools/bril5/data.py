"""BRIL-5: the runs the measurements read, as (key, plies, final lines, ratings, his colour), from the shared copy or from the Lichess
sample's analysed games (WEB-0's 200, `tools/web0/labels_run.py lichess full 14 2`). Read only."""
from __future__ import annotations

import json
from dataclasses import dataclass

from common import COPY, ROOT, chess, connect

from zugzwang.core import labelling as L
from zugzwang.core.database import MoveAnalysis

COLS = ("ply, fen_before, played_uci, best_uci, pv_uci, score_before_cp, score_before_mate, score_after_cp, score_after_mate, "
        "second_best_uci, second_best_cp, second_best_mate, classification, is_book, lines_json, after_search_cp, "
        "after_search_mate, hard_only_move, verify_cp, verify_mate, verify_depth, declined_json")
LICHESS = ROOT / "review" / "scratch" / "web0" / "labels" / "lichess_full_d14.jsonl"


@dataclass
class Run:
    key: str
    run_id: int
    version: int | None
    plies: list
    final: list
    ratings: tuple | None
    colour: str | None              # his colour (None: the Lichess sample)
    depth: int | None = 14

    def rating(self, i: int):
        if self.ratings is None:
            return None
        return self.ratings[0 if " w " in self.plies[i].fen_before else 1]


def _ma(r) -> MoveAnalysis:
    return MoveAnalysis(
        ply=r[0], fen_before=r[1], played_uci=r[2], best_uci=r[3] or None, pv_uci=r[4] or "", score_before_cp=r[5],
        score_before_mate=r[6], score_after_cp=r[7], score_after_mate=r[8], second_best_uci=r[9], second_best_cp=r[10],
        second_best_mate=r[11], classification=r[12], is_book=bool(r[13]), lines=json.loads(r[14]) if r[14] else [],
        after_search_cp=r[15], after_search_mate=r[16], hard_only_move=None if r[17] is None else bool(r[17]),
        verify_cp=r[18], verify_mate=r[19], verify_depth=r[20], declined_json=r[21])


def his(path=COPY, newest: bool = True, ext: str | None = None):
    """Every complete run (*newest*: each game's newest one only)."""
    con = connect(path)
    seen = set()
    q = ("SELECT r.id, g.id, g.external_id, g.source, g.pgn, g.player_color, r.classifier_version, r.final_lines_json, r.depth "
         "FROM analysis_runs r JOIN games g ON g.id = r.game_id WHERE r.completed_at IS NOT NULL "
         + ("AND g.external_id = ? " if ext else "") + "ORDER BY r.completed_at DESC, r.id DESC")
    for rid, gid, e, src, pgn, colour, ver, final, depth in con.execute(q, (ext,) if ext else ()).fetchall():
        if newest and gid in seen:
            continue
        seen.add(gid)
        plies = [_ma(r) for r in con.execute(f"SELECT {COLS} FROM move_analyses WHERE run_id=? ORDER BY ply", (rid,))]
        yield Run(str(e) if e else f"app:{gid}", rid, ver, plies, json.loads(final) if final else [],
                  L.game_ratings(src, pgn), colour, depth)


def lichess():
    pgns = {g["key"]: g for g in map(json.loads, (ROOT / "review/scratch/web0/samples/lichess.jsonl").read_text().splitlines())}
    for ln in LICHESS.read_text().splitlines():
        r = json.loads(ln)
        yield Run(r["key"], 0, None, [MoveAnalysis(**p) for p in r["plies"]], r["final_lines"],
                  L.game_ratings("lichess", pgns[r["key"]]["pgn"]), None, r["depth"])


def san(fen: str, uci: str) -> str:
    b = chess.Board(fen)
    return f"{b.fullmove_number}{'.' if b.turn else '...'} {b.san(chess.Move.from_uci(uci))}"


def line_san(fen: str, ucis, n: int = 16) -> str:
    b, out = chess.Board(fen), []
    for u in list(ucis)[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(b.san(m))
        b.push(m)
    return " ".join(out)


def show(cp, mate) -> str:
    return "none" if cp is None and mate is None else f"mate {mate}" if mate is not None else f"{cp / 100:+.2f}"

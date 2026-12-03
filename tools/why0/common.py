"""WHY-0: the games, the population and the halves (WHY.md "The analysis plan, fixed before any result"). No engine.

His games come from the copy (`.work/why0/copy.db`, a backup-API copy of the newest backup; never the live database); the Lichess
sample from `.work/why0/lichess_analysed.jsonl` (tools/why0/analyse_lichess.py). Both become `Game`s: the stored rows as the app reads
them, the run's event record (`timeline.compute_run` from the stored inputs, as `review/scratch/explain2/ideas_measure.py` computes it),
the phases (`divider`), the half.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.core import coach as CO  # noqa: E402
from zugzwang.core import explain_ideas as EI  # noqa: E402
from zugzwang.core import timeline as TL  # noqa: E402
from zugzwang.core.database import Database, standard_run_sql  # noqa: E402
from zugzwang.core.db.model import MoveAnalysis  # noqa: E402
from zugzwang.core.divider import divide, phase_at  # noqa: E402
from zugzwang.core.explain import stored_ply_row  # noqa: E402

MAIN = Path.home() / "zugzwang"
WORK = MAIN / ".work" / "why0"
COPY = WORK / "copy.db"
LICHESS = WORK / "lichess_analysed.jsonl"
STOCKFISH = MAIN / "stockfish" / "stockfish-macos-m1-apple-silicon"
LIVE = (Path.home() / ".zugzwang" / "zugzwang.db").resolve()

LABELS = ("best", "excellent", "great", "good")       # the population's labels, as the prompt lists them
SEED = 20261202


def finish(ex) -> None:
    """End a process pool whose workers hold a chess engine: python-chess's engine thread keeps a worker from exiting at the
    pool's shutdown, so the workers are terminated (their engine exits with its pipe) once every result is written."""
    import os
    for p in list(getattr(ex, "_processes", {}).values()):
        p.terminate()
    sys.stdout.flush()
    os._exit(0)


def h(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def half(key: str) -> int:
    """0 = half A, 1 = half B: sha1("why0:" + platform game id)[0] & 1, game-clustered."""
    return hashlib.sha1(("why0:" + key).encode()).digest()[0] & 1


def item_order(key: str, ply: int, form: str) -> str:
    return h(f"why0-item:{key}:{ply}:{form}")


@dataclass
class Game:
    key: str                     # platform game id (Lichess id; chess.com / Lichess external id; friends:<id>; local-<id>)
    source: str                  # "owner" | "lichess"
    half: int
    plies: list                  # MoveAnalysis, in order
    final_lines: list
    depth: int
    records: dict = field(default_factory=dict)   # colour ("white"/"black") -> the event record; "any" for his games
    player: str | None = None

    @property
    def rows(self) -> dict:
        return {m.ply: {**stored_ply_row(m), "pv_uci": m.pv_uci, "lines": m.lines, "hard_only_move": m.hard_only_move}
                for m in self.plies}

    def record_for(self, colour: str):
        return self.records.get("any") if "any" in self.records else self.records.get(colour)

    def phases(self) -> list[str]:
        fens = [m.fen_before for m in self.plies]
        middle, end = divide([f.split(" ", 1)[0] for f in fens])
        return [phase_at(i, middle, end) for i in range(len(fens))]


def owner_runs(path: Path = COPY) -> list[tuple]:
    if Path(path).resolve() == LIVE:
        sys.exit("refusing the live database")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = con.execute(f"""SELECT r.id, g.id, COALESCE(g.external_id, 'local-' || g.id), g.source, g.player_color
        FROM analysis_runs r JOIN games g ON g.id = r.game_id
        WHERE r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL
                      AND {standard_run_sql('r2')})
        ORDER BY r.id""").fetchall()
    con.close()
    return rows


_DB = None


def owner_game(row: tuple, path: Path = COPY) -> Game:
    global _DB
    if _DB is None:
        if Path(path).resolve() == LIVE:
            sys.exit("refusing the live database")
        _DB = Database(Path(path), read_only=True)
    run_id, game_id, ext, source, colour = row
    key = f"friends:{ext}" if source == "friends" else str(ext)
    run = _DB.load_review_run(game_id, run_id)
    plies = _DB.load_move_analyses(run_id)
    inp = _DB.timeline_inputs(run_id)
    record = None
    if inp is not None:
        depth, final_json, moments_json, null_json, *_ = inp
        record = TL.compute_run(plies, json.loads(final_json) if final_json else [], run=run_id, depth=depth or 0,
                                moments=CO.moments_from_json(moments_json),
                                null_results=json.loads(null_json) if null_json else None)
    return Game(key, "owner", half(key), plies, run.final_lines or [], run.depth, {"any": record}, colour)


def lichess_games(path: Path = LICHESS) -> Iterator[Game]:
    with open(path) as f:
        for line in f:
            d = json.loads(line)
            if d.get("error"):
                continue
            plies = [MoveAnalysis(**m) for m in d["plies"]]
            recs = {}
            for colour in ("white", "black"):
                c = d["coach"][colour]
                recs[colour] = TL.compute_run(plies, d["final_lines"], run=0, depth=d["depth"],
                                              moments=CO.moments_from_json(c["moments"]),
                                              null_results=json.loads(c["null"]) if c["null"] else None)
            yield Game(d["id"], "lichess", half(d["id"]), plies, d["final_lines"], d["depth"], recs)


def explained_played(g: Game, rows: dict, i: int) -> str | None:
    m = g.plies[i]
    colour = "white" if chess.Board(m.fen_before).turn else "black"
    got = EI.good_move(rows, m.ply, depth=g.depth, final_lines=g.final_lines, record=g.record_for(colour), setup=True)
    return got.rule if got is not None and got.rule in EI.ENABLED_RULES else None


def explained_best(g: Game, rows: dict, i: int) -> str | None:
    """good_mates / good_wins on the stored best line as if the best move had been played (WHY.md "The population")."""
    m = g.plies[i]
    r2 = dict(rows)
    r2[m.ply] = {**rows[m.ply], "played_uci": m.best_uci, "classification": "best",
                 "score_after_cp": m.score_before_cp, "score_after_mate": m.score_before_mate}
    r2.pop(m.ply + 1, None)
    got = EI._good_line(r2, m.ply, g.depth, None)
    return got.rule if got is not None and got.rule in EI.ENABLED_RULES else None


def items(g: Game) -> list[dict]:
    """The game's population items, each keyed (platform game id + ply + form + UCI), with what explains it already."""
    rows = g.rows
    phases = g.phases()
    out = []
    for i, m in enumerate(g.plies):
        if m.is_book:
            continue
        b = chess.Board(m.fen_before)
        colour = "white" if b.turn else "black"
        base = {"key": g.key, "source": g.source, "half": g.half, "ply": m.ply, "phase": phases[i], "fen": m.fen_before,
                "colour": colour, "played_label": m.classification, "in_check": b.is_check(), "player": g.player,
                "prev_uci": g.plies[i - 1].played_uci if i > 0 else None}
        if m.classification in LABELS:
            out.append({**base, "form": "played", "uci": m.played_uci, "label": m.classification,
                        "explained": explained_played(g, rows, i), "order": item_order(g.key, m.ply, "played"),
                        "stored_after": stored_after(g, m.ply, "played")})
        if m.best_uci and m.best_uci != m.played_uci:
            out.append({**base, "form": "best", "uci": m.best_uci, "label": "best",
                        "explained": explained_best(g, rows, i), "order": item_order(g.key, m.ply, "best"),
                        "stored_after": stored_after(g, m.ply, "best")})
    return out


def stored_after(g: Game, ply: int, form: str) -> list[str]:
    """The stored line after the item's move: ply N+1's stored best line for a played move (its refutation), the stored best
    line of ply N from its second move for the best move; the final lines after the last ply."""
    by = {m.ply: m for m in g.plies}
    m = by[ply]
    if form == "best":
        pv = (m.pv_uci or "").split()
        return pv[1:] if pv and pv[0] == m.best_uci else []
    nxt = by.get(ply + 1)
    if nxt is not None:
        return (nxt.pv_uci or "").split()
    if g.final_lines:
        u = g.final_lines[0].get("uci")
        return list(u) if isinstance(u, list) else (u.split() if u else [])
    return []

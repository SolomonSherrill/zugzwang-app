"""STORY-0's games, paths and freshness (GAME_REPORT.md "STORY-0", T1, T12). Reads the shared copy and QUIET-1's Lichess games; no engine."""
from __future__ import annotations

import hashlib
import io
import json
import math
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chess  # noqa: E402
import chess.pgn  # noqa: E402

from zugzwang.core.coach import half_of  # noqa: E402

MAIN = Path.home() / "zugzwang"
XP = MAIN / ".work" / "xp"
COPY = XP / "copy.db"
DATA = XP / "STORY-0"
MARKS = DATA / "marks"
SCRATCH = ROOT / "review" / "scratch" / "story0"
DRAWN = XP / "drawn"
LICHESS = XP / "QUIET-1" / "lichess_analysed.jsonl"
FRESH = XP / "QUIET-1" / "fresh_2026-11.jsonl"
START = chess.STARTING_BOARD_FEN


def sha(*k) -> str:
    return hashlib.sha1(":".join(map(str, ("story0", *k))).encode()).hexdigest()


def check_copy() -> str:
    h = hashlib.sha256()
    with open(COPY, "rb") as f:
        while chunk := f.read(1 << 24):
            h.update(chunk)
    want = json.loads((XP / "copy.json").read_text())["sha256"]
    if h.hexdigest() != want:
        sys.exit("the shared copy is not the one copy.json names")
    return want


@dataclass
class Game:
    corpus: str                      # "his" | "lichess"
    key: str
    half: str                        # "A" | "B"
    you: str                         # "white" | "black"
    result: str
    termination: str
    plies: list                      # MoveAnalysis
    final_lines: list
    game_plies: int
    depth: int
    played_at: str = ""
    white: str = ""
    black: str = ""
    clocks: list = field(default_factory=list)
    tc: str | None = None


def runs() -> list[tuple]:
    from zugzwang.core.database import standard_run_sql
    con = sqlite3.connect(f"file:{COPY}?mode=ro", uri=True)
    out = con.execute(f"""SELECT r.id, g.id, COALESCE(g.external_id, 'local-' || g.id), g.source, g.player_color, g.result, g.termination, g.pgn, g.played_at
        FROM analysis_runs r JOIN games g ON g.id = r.game_id
        WHERE g.player_color IN ('white', 'black') AND r.completed_at IS NOT NULL AND {standard_run_sql('r')}
          AND r.id = (SELECT max(r2.id) FROM analysis_runs r2 WHERE r2.game_id = g.id AND r2.completed_at IS NOT NULL AND {standard_run_sql('r2')})
        ORDER BY r.id""").fetchall()
    con.close()
    return out


_DB = None


def his(row: tuple) -> Game | None:
    """One of his games, or None where it does not start from the standard position."""
    global _DB
    if _DB is None:
        from zugzwang.core.database import Database
        _DB = Database(COPY, read_only=True)
    run_id, game_id, ext, source, you, result, term, pgn, at = row
    g = chess.pgn.read_game(io.StringIO(pgn))
    if g is None or g.board().board_fen() != START:
        return None
    clocks = [node.clock() for node in g.mainline()]
    run = _DB.load_review_run(game_id, run_id)
    key = f"friends:{ext}" if source == "friends" else str(ext)
    return Game("his", key, "AB"[half_of(key)], you, result, term, _DB.load_move_analyses(run_id), run.final_lines or [], len(clocks), run.depth, at,
                g.headers.get("White", ""), g.headers.get("Black", ""), clocks, g.headers.get("TimeControl"))


def lichess():
    """QUIET-1's games: how each ended from its own file and the board; "you" is one side, by seed."""
    from zugzwang.core.db.model import MoveAnalysis
    raw = {}
    for x in open(FRESH):
        d = json.loads(x)
        raw[d["id"]] = d
    for x in open(LICHESS):
        d = json.loads(x)
        if d.get("error") or not d.get("plies"):
            continue
        r = raw.get(d["id"], {})
        plies = [MoveAnalysis(**m) for m in d["plies"]]
        b = chess.Board(plies[-1].fen_before)
        b.push_uci(plies[-1].played_uci)
        term = ("checkmate" if b.is_checkmate() else "stalemate" if b.is_stalemate() else "insufficient material" if b.is_insufficient_material()
                else "timeout" if r.get("term") == "Time forfeit" and d["res"] != "1/2-1/2" else "resignation" if d["res"] != "1/2-1/2" else "draw")
        yield Game("lichess", d["id"], "AB"[half_of(d["id"])], ("white", "black")[int(sha("you", d["id"])[0], 16) & 1], d["res"], term, plies, d.get("final_lines") or [],
                   len(r["san"]) if r.get("san") else len(plies), d["depth"], d["month"], "White", "Black", r.get("clk") or [], d.get("tc"))


def wilson(k: int, n: int) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    z, p = 1.959963984540054, k / n
    d = 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({k / n:.2f} [{lo:.2f}, {hi:.2f}])" if n else "0/0"


def drawn(keys: set[str]) -> dict[str, set[int]]:
    """T12: every (game, ply) an earlier round, check or read saw, the other runs' draws beside."""
    from tools.xfix2 import common as X
    old = X.seen(keys, run=("STORY-0", "story0"), more=(MAIN / ".work" / "design" / "reads",))
    for p in DRAWN.glob("*.txt"):
        if p.stem != "STORY-0":
            for line in p.read_text().splitlines():
                ks = [k for k in X.KEY.findall(line) if k in keys]
                for k in ks:
                    old[k] |= {int(x) for x in X.INT.findall(line.replace(k, " "))}
    return old


def mine() -> set[str]:
    """This run's own games so far: a game once shown is not shown again."""
    p = DRAWN / "STORY-0.txt"
    return {x.split("\t")[0] for x in p.read_text().splitlines()} if p.exists() else set()


def draw(rows: list[tuple[str, int]]) -> None:
    DRAWN.mkdir(exist_ok=True)
    with open(DRAWN / "STORY-0.txt", "a") as f:
        f.writelines(f"{k}\t{p}\n" for k, p in rows)

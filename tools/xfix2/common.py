"""EXPLAIN-FIX-2's shared paths, the class of the plain loss read apart from the app's code, and what earlier rounds saw (EXPLANATIONS.md "EXPLAIN-FIX-2")."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.xmap import common as C  # noqa: E402

DATA = C.MAIN / ".work" / "xp" / "EXPLAIN-FIX-2"
SCRATCH = ROOT / "review" / "scratch" / "xfix2"
MARKS = DATA / "marks"
OLD_DATA = C.MAIN / ".work" / "xp" / "EXPLAIN-FIX"
PY = C.MAIN / ".venv" / "bin" / "python"
ERRORS = C.ERRORS
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
TEXT = {".txt", ".tsv", ".out", ".md", ".json", ".html", ".jsonl", ".csv"}
#: a platform's game id, or a local game's "local-N" (X13: earlier patterns missed those)
KEY = re.compile(r"local-\d+|(?<![\w-])[A-Za-z0-9]{8,12}(?![\w])")
INT = re.compile(r"(?<![\w.-])\d{1,3}(?![\w])")


#: a list of more moves than this, outside a marks or reads folder, is what a measurement ran over, not what a marker or reader saw
POPULATION = 1500


def check_copy() -> str:
    h = hashlib.sha256()
    with open(C.COPY, "rb") as f:
        while chunk := f.read(1 << 24):
            h.update(chunk)
    want = json.loads(C.COPY_JSON.read_text())["sha256"]
    if h.hexdigest() != want:
        sys.exit("the shared copy is not the one copy.json names")
    return want


def order(*k) -> str:
    return hashlib.sha1((":".join(map(str, ("xfix2", *k)))).encode()).hexdigest()


def rows(*names: str) -> list[dict]:
    return [json.loads(x) for n in names for x in open(DATA / f"{n}.jsonl")]


def material(b, side) -> int:
    import chess
    return sum(v * (chess.popcount(b.pieces_mask(p, side)) - chess.popcount(b.pieces_mask(p, not side))) for p, v in VAL.items())


def plain_loss(fen: str, played: str, after: list[str], traded: bool = False) -> dict | None:
    """X1, written apart from the app's: the reply takes a knight, bishop, rook or queen at once, and the mover is 3 or more down, from the board
    before the move, after each of its own moves among the next 12 half-moves (with none stored: at the settled end, by the app's reading).
    *traded*: a trade under way after its own move is counted once the other side has answered (the second check's wider class)."""
    import chess
    b = chess.Board(fen)
    me = b.turn
    start = material(b, me)
    b.push(chess.Move.from_uci(played))
    if not after:
        return None
    r = chess.Move.from_uci(after[0])
    if r not in b.legal_moves or not b.is_capture(r) or b.is_en_passant(r):
        return None
    piece = b.piece_type_at(r.to_square)
    if VAL[piece] < 3:
        return None
    downs = []
    for i, u in enumerate(after[:12]):
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        if i % 2 == 1:
            down = start - material(b, me)
            if traded and i + 1 < len(after):
                n = chess.Move.from_uci(after[i + 1])
                if n in b.legal_moves:
                    c = b.copy(stack=False)
                    c.push(n)
                    down = max(down, start - material(c, me))
            downs.append(down)
    if not downs:
        from zugzwang.core.pv_reading import _best_capture_gain
        end = start - material(b, me)
        if any(b.legal_moves):
            g = _best_capture_gain(b)
            end += -g if b.turn == me else g
        downs = [end]
    return {"piece": chess.piece_name(piece), "square": chess.square_name(r.to_square), "least": min(downs), "moves": len(downs)} if min(downs) >= 3 else None


def seen(keys: set[str], run: tuple[str, str] = ("EXPLAIN-FIX-2", "xfix2"), more: tuple = ()) -> dict[str, set[int]]:
    """X13: every (game, ply) a line of an earlier run's set files, marks, checks or reads names, EXPLAIN-FIX's included (*run*: this run's own folder and scratch, counted apart; *more*: other folders); any number on the line counts
    as a ply (too many left out, never too few)."""
    roots = [C.MAIN / "review" / "reads", *(C.MAIN / ".work").glob("*/marks"), *(C.MAIN / ".work").glob("*/*/marks"), *(C.MAIN / ".work").glob("*marks*"),
             *(C.MAIN / "review" / "scratch").glob("**/marks"), *(C.MAIN / "review" / "scratch").glob("**/*_marks"), *more]
    files = {p for r in roots if r.is_dir() and "wt_" not in str(r) and run[0] not in str(r) for p in r.rglob("*") if p.suffix in TEXT}
    for p in (C.MAIN / "review" / "scratch").rglob("*"):
        if p.suffix in TEXT and run[1] not in p.parts and (p.name.endswith(".set.txt") or any(w in p.name for w in ("mark", "read", "check", "m5_changed"))):
            files.add(p)
    out: dict = defaultdict(set)
    n = left = 0
    for p in sorted(files):
        # m5_changed.out: EXPLAIN-FIX's parity list, every M5 sentence it changed; no marker or checker was given it (what they saw is in marks.*.set.txt,
        # which counts). With it counted 6 M5 moves are fresh, too few for a round (decided for the owner, in the report)
        if p.stat().st_size > 40_000_000 or p.name in ("b_games.set.txt", "m5_changed.out"):
            continue
        n += 1
        text = p.read_text(errors="ignore")
        if p.suffix in (".json", ".jsonl"):
            text = re.sub(r"[\[{]", "\n", text)
        mine: dict = defaultdict(set)
        for line in text.splitlines():
            ks = {k for k in KEY.findall(line) if k in keys}
            if ks:
                nums = {int(x) for x in INT.findall(re.sub(r"local-\d+", " ", line))}
                for k in ks:
                    mine[k] |= nums
        if sum(map(len, mine.values())) > POPULATION and not any("mark" in q or q == "reads" for q in p.parts[:-1]) and "mark" not in p.name:
            left += 1
            continue
        for k, v in mine.items():
            out[k] |= v
    print(f"seen: {n} files ({left} of them whole populations of a measurement, not counted), {sum(map(len, out.values()))} (game, number) pairs over {len(out)} games")
    return out


def done(before: str | None = None) -> set[tuple[str, int]]:
    """This run's own set files (except *before*'s own)."""
    out = set()
    for p in SCRATCH.glob("*.set.txt"):
        if before is None or p.name != f"{before}.set.txt":
            out |= {(q[-2], int(q[-1])) for q in (x.split("\t") for x in p.read_text().splitlines())}
    return out

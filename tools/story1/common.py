"""STORY-1's games, paths and freshness (GAME_REPORT.md "STORY-1", U1, U2, U12): STORY-0's readers, this run's own folders. No engine."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.story0 import common as S0  # noqa: E402
from tools.story0.common import Game, check_copy, his, lichess, rate, runs, wilson  # noqa: E402, F401

MAIN, XP, DRAWN = S0.MAIN, S0.XP, S0.DRAWN
DATA = XP / "STORY-1"
MARKS = DATA / "marks"
SCRATCH = ROOT / "review" / "scratch" / "story1"
RUN = "STORY-1"
KINDS0 = XP / "STORY-0" / "games.jsonl"          # STORY-0's kind of each game and the moves its ways pick


def sha(*k) -> str:
    return hashlib.sha1(":".join(map(str, ("story1", *k))).encode()).hexdigest()


def kinds() -> dict[tuple[str, str], dict]:
    return {(r["corpus"], r["key"]): r for r in map(json.loads, open(KINDS0))}


_RUNS: dict = {}


def his_game(key: str) -> Game:
    if not _RUNS:
        _RUNS.update({(f"friends:{x[2]}" if x[3] == "friends" else str(x[2])): x for x in runs()})
    return his(_RUNS[key])


def games(want: list[tuple[str, str]]) -> dict[tuple[str, str], Game]:
    li = {k for c, k in want if c == "lichess"}
    out = {("lichess", g.key): g for g in lichess() if g.key in li} if li else {}
    out.update({("his", k): his_game(k) for c, k in want if c == "his"})
    return out


def drawn(keys: set[str]) -> dict[str, set[int]]:
    """U12: every (game, half-move) an earlier round, check or read saw; a game STORY-0 showed is out whole (-1)."""
    from tools.xfix2 import common as X
    old = X.seen(keys, run=(RUN, "story1"), more=(MAIN / ".work" / "design" / "reads",))
    for p in DRAWN.glob("*.txt"):
        if p.stem == RUN:
            continue
        for line in p.read_text().splitlines():
            for k in [k for k in X.KEY.findall(line) if k in keys]:
                old[k] |= {int(x) for x in X.INT.findall(line.replace(k, " "))} | ({-1} if p.stem == "STORY-0" else set())
    return old


def mine() -> set[str]:
    p = DRAWN / f"{RUN}.txt"
    return {x.split("\t")[0] for x in p.read_text().splitlines()} if p.exists() else set()


def draw(rows: list[tuple[str, int]]) -> None:
    DRAWN.mkdir(exist_ok=True)
    with open(DRAWN / f"{RUN}.txt", "a") as f:
        f.writelines(f"{k}\t{p}\n" for k, p in rows)


def fresh(rows: list[dict], more: dict[str, set[int]] | None = None, wide: bool = False) -> list[dict]:
    """U12': the games none of whose moves the story names (way 3's, or *more*'s where given) was seen, STORY-0's and this run's own games out whole. *wide*: none of all three ways' (B's draw)."""
    old, own = drawn({r["key"] for r in rows}), mine()

    def named(r) -> set[int]:
        return {i for w in r["ways"].values() for i in w} if wide else (more or {}).get(r["key"], set(r["ways"]["3"]))
    return [r for r in rows if r["key"] not in own and -1 not in old.get(r["key"], ()) and not named(r) & old.get(r["key"], set())]

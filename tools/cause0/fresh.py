"""CAUSE-0 U14: which items a marker, a checker or he has been shown, and this run's own list of drawn items. No engine."""
from __future__ import annotations

import sys

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

from tools.cause0 import common as C  # noqa: E402

DRAWN = C.XP / "drawn"
MINE = DRAWN / "CAUSE-0.txt"
READS = C.MAIN / ".work" / "design" / "reads"


def drawn() -> set[tuple[str, int]]:
    out = set()
    for p in DRAWN.glob("*.txt"):
        for line in p.read_text().splitlines():
            t = line.replace(",", "\t").split()
            if len(t) >= 2 and t[1].isdigit():
                out.add((t[0], int(t[1])))
    return out


def seen(skip: str = "") -> tuple:
    """(items, CONCEPTS-0's games, the boards on his read pages)."""
    from tools.quiet1.common import seen_before
    items, games = seen_before()
    for line in (C.ROOT / "review" / "scratch" / "quiet1").rglob("*.set.txt"):
        for x in line.read_text().splitlines():
            t = x.split("\t")
            items |= {(t[i], int(t[i + 1])) for i in range(len(t) - 1) if t[i + 1].isdigit() and len(t[i]) >= 8}
    pages = "\n".join(p.read_text(errors="ignore") for p in READS.glob("*.html") if p.name != skip)
    return items | drawn(), games, pages


def is_seen(r: dict, s: tuple) -> bool:
    items, games, pages = s
    return r["key"] in games or (r["key"], r["ply"]) in items or (r["key"], r["ply"] + 1) in items or " ".join(r["fen"].split()[:2]) in pages


def undraw(ks: list[tuple[str, str]]) -> None:
    if MINE.exists():
        MINE.write_text("".join(x for x in MINE.read_text().splitlines(keepends=True) if tuple(x.split()[:2]) not in set(ks)))


def draw(ks: list[tuple[str, int]]) -> None:
    have = drawn()
    with open(MINE, "a") as f:
        f.writelines(f"{k}\t{p}\n" for k, p in ks if (k, p) not in have)

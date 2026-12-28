"""SHIP-2: the markers' packs and counts, on tools/xfix2/marks.py's blocks, ties and tallies (EXPLANATIONS.md "SHIP-2", S4, S10, S12). No engine.

    python tools/ship2/marks.py shown STUDY NAME [GROUP ...]     # 30 fresh a group: his half B, then Lichess
    python tools/ship2/marks.py ties NAME | count NAME            # review/scratch/ship2/marks.NAME.out

Groups: soon (B: won by the first or second move), hit (B, D9's kind alone), reworded (E: whose piece, left hanging), plain (E: the plain loss).
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.ship2 import common as S2  # noqa: E402
from tools.xfix2 import marks as M  # noqa: E402

M.MARKS, M.SCRATCH = S2.MARKS, S2.SCRATCH
READS = S2.C.MAIN / ".work" / "design" / "reads"
_NEW = re.compile(r" lets (?:White|Black|you) win (?:your|the) |now win(?:s|) (?:your|the) |can now win the |winning (?:your|the) | leaves (?:your|the) \w+ on \w\d hanging|would have won the \w+[:.]")


def group(r: dict) -> str | None:
    if r["source"] == "loss":
        if r["form"] in ("settled", "missed"):
            return "soon"
        return None if r["form"] == "mate" else "plain"
    return "reworded" if r["source"] == "engine_line" and _NEW.search(r["card"]) else None


def hit(r: dict) -> bool:
    return re.search(r"(?:wins? |takes? |won |taken )[^:]* and (?:hits?|forks?|pins?|skewers?|uncovers?|forked|pinned|hit|skewered|uncovered) ", r["card"]) is not None


def fresh(R: list, name: str) -> list:
    old = S2.X.seen({r["key"] for r in S2.rows("base")}, run=("SHIP-2", "ship2"), more=(READS,))
    mine = set()
    for p in S2.SCRATCH.glob("*.set.txt"):
        if p.name not in (f"marks.{name}.set.txt", f"{name}.set.txt"):
            mine |= {(q[-2], int(q[-1])) for q in (x.split("\t") for x in p.read_text().splitlines()) if q[-1].isdigit()}
    return [r for r in R if r["ply"] not in old.get(r["key"], ()) and (r["key"], r["ply"]) not in mine]


def shown(study: str, name: str, groups: list[str], n: int = 30) -> int:
    F = fresh([r for r in S2.rows(study) if r["card"] and group(r) and (r["corpus"] == "lichess" or r["half"] == "B")], name)
    items, used = [], set()
    for g in groups:
        got: list = []
        for corpus in ("his", "lichess"):
            c = [(r, r["card"]) for r in F if r["corpus"] == corpus and (group(r) == g or g == "hit" and group(r) == "soon" and hit(r))]
            print(f"{g}, {corpus}: {len(c)} fresh")
            got += M.draw(c, name, g, n - len(got), used)
        items += got
    S2.SCRATCH.mkdir(parents=True, exist_ok=True)
    M.write(name, items)
    return 0


def brilliants(name: str, n: int = 30) -> int:
    """F: every sentence the run newly gives a brilliant by M or X in his library, filled to *n* with BRIL-6's fresh moves by seed."""
    import json

    import chess

    def line(fen, ucis):
        b = chess.Board(fen)
        return b.variation_san([chess.Move.from_uci(u) for u in ucis[:14]]) if ucis else "(not stored)"
    R = [json.loads(x) for x in open(S2.DATA / "brilliants.jsonl")]
    lib = [r for r in R if r["who"] != "fresh" and r["now"] and r["now"] != r["was"]]
    more = sorted((r for r in R if r["who"] == "fresh" and r["now"]), key=lambda r: S2.order(name, r["key"], r["ply"]))[: n - len(lib)]
    items = sorted([*lib, *more], key=lambda r: S2.order("shuffle " + name, r["key"], r["ply"]))
    txt, key = [], []
    for i, r in enumerate(items, 1):
        b0 = chess.Board(r["fen"])
        m = chess.Move.from_uci(r["uci"])
        b1 = b0.copy()
        b1.push(m)
        mine = r["voice"] == ("white" if b0.turn else "black")
        deep = json.loads(r["deep"]) if r["deep"] else {}
        score = f"mate in {r['mate']}" if r["mate"] is not None else f"{r['cp'] / 100:+.2f}" if r["cp"] is not None else "(not stored)"
        t = [f"### {i}", f"{'White' if b0.turn else 'Black'} to move played {b0.fullmove_number}{'.' if b0.turn else '...'}{b0.san(m)}, labelled brilliant. \"You\" in the sentence is {'the mover' if mine else 'the other side'}.",
             f"FEN before the move: {r['fen']}", f"FEN after the move:  {b1.fen()}", str(b1),
             f"The engine's best line after the move: {line(b1.fen(), r['reply'])}   score after {score} (the mover's view)"]
        for fen, v in deep.items():
            cp, mate = v[0], v[1]
            t.append(f"The engine's depth-22 score of the position after the piece is taken, the mover to move: {'mate in ' + str(mate) if mate is not None else f'{cp / 100:+.2f}'}   ({fen})")
        txt.append("\n".join([*t, f"SENTENCE: {r['now']}", ""]))
        key.append([i, r["path"], "lichess" if r["who"] == "fresh" else "his", r["key"].removeprefix("lichess:"), r["ply"], "brilliant", r["path"], r["now"]])
    (S2.MARKS / f"{name}.p1.txt").write_text("\n".join(txt))
    (S2.MARKS / f"{name}.key.json").write_text(json.dumps(key))
    (S2.SCRATCH / f"marks.{name}.set.txt").write_text("".join(f"{k[0]}\t{k[1]}\t{k[2]}\t{k[3]}\t{k[4]}\n" for k in key))
    print(f"{name}: {len(items)} items, {len(lib)} of his library, {len(more)} fresh; by the exchange {sum(k[1] == 'exchange' for k in key)}; with a deep score {sum('depth-22' in t for t in txt)}")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit({"brilliants": lambda: brilliants(a[1]), "shown": lambda: shown(a[1], a[2], a[3:]), "ties": lambda: M.ties(a[1]), "count": lambda: M.count(a[1])}[a[0]]())

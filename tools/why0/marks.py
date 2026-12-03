"""WHY-0 C: the markers' round (WHY.md "C: the markers' round"). No engine.

    python tools/why0/marks.py build [per_kind=30] [part_size=30]   # the items, the dossier parts, the key
    python tools/why0/marks.py tally <marks1.tsv> <marks2.tsv> <marks3.tsv>

build: from .work/why0/points_B.jsonl (judge.py at half A's thresholds; a kind with fewer than <per_kind> main points there goes on
into .work/why0/points_Bext.jsonl, the half-B extension, tools/why0/sample.py extend), one item per game, in the order of
sha1("why0-marks:" + key + ":" + ply + ":" + form), the first <per_kind> main-point sentences of each kind; the items shuffled
(seed 20261202) into parts of <part_size> so a part mixes kinds; each part a dossier the markers read (no kind named, no code, no
engine). Writes review/scratch/why0/marks.items.tsv (the key), marks.part<N>.txt, and prints how many each kind had.
tally: an item is true when at least two markers say yes, the point when at least two say yes ("partly" is not yes); per kind the
shares with Wilson 95 %, per marker and unanimous beside them; the bar 0.90 on "the point".
"""
from __future__ import annotations

import csv
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.why0 import common as CM  # noqa: E402
from tools.why0 import decide as D  # noqa: E402

OUT = ROOT / "review" / "scratch" / "why0"
BAR = 0.90


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def board_text(fen: str) -> str:
    b = chess.Board(fen)
    rows = []
    for r in range(7, -1, -1):
        rows.append(f"{r + 1} " + " ".join((b.piece_at(chess.square(f, r)).symbol() if b.piece_at(chess.square(f, r)) else ".")
                                         for f in range(8)))
    rows.append("  a b c d e f g h")
    return "\n".join(rows)


def dossier_entry(iid: str, e: dict) -> str:
    P = chess.Board(e["fen"])
    side = "White" if P.turn else "Black"
    mv = D.numbered(P, e["uci"])
    return (f"### {iid}\n{side} to move. FEN: {e['fen']}\n(uppercase = White, lowercase = Black)\n{board_text(e['fen'])}\n\n"
            f"The move: {mv}\nThe sentence: \"{e['sentence']}\"\nIts evidence: {e['evidence']}.\n"
            f"The engine's line from the move (Stockfish 18, depth 14): {D.line_san(P, e['line'], 14)}\n")


HEAD = """# WHY-0 markers' round: why a move is played

Each item is a position, a move, and one sentence saying why the move is played (its point), with the evidence the sentence rests
on and the engine's line from the move. For each item answer two questions:
1. **true?** Is what the sentence says true on this board and in this line? (yes / no)
2. **the point?** Is it the point of the move, the main reason a strong player would give for playing it? (yes / partly / no)
   "partly": true and part of the point, but not the main reason, or missing what matters most.
Work from the position and the line; you may use python-chess to check board facts (attacks, legal moves, what a move captures).
Do not run a chess engine. Answer as a TSV block, one line per item: id<TAB>true<TAB>point<TAB>a short note (why, when not yes).

"""


def build(per_kind: int, part_size: int) -> int:
    def load(name: str) -> list[dict]:
        p = CM.WORK / name
        if not p.exists():
            return []
        es = [json.loads(line) for line in open(p)]
        es = [e for e in es if e.get("main")]
        es.sort(key=lambda e: CM.h(f"why0-marks:{e['key']}:{e['ply']}:{e['form']}"))
        return es
    pts = load("points_B.jsonl")
    seen, chosen, avail = set(), defaultdict(list), Counter()
    for e in pts:
        avail[e["main"][0]] += 1
    short = {k for k in D.KINDS if avail[k] < per_kind}
    for e in pts:
        k = e["main"][0]
        if e["key"] in seen or len(chosen[k]) >= per_kind:
            continue
        chosen[k].append(e)
        seen.add(e["key"])
    # WHY.md "C": a kind short of 30 goes on "in the population's order until it has 30": the extension's items in the order
    # field (sha1 "why0-item:"), stopping at the item that makes 30. Every extension item before that point in either source's
    # order must have been measured (each source's extension is a prefix of its population order), checked here.
    ext_all = [json.loads(line) for line in open(CM.WORK / "points_Bext.jsonl")] if short else []
    ext_all.sort(key=lambda e: e["order"])
    ext_avail, stop = Counter(), None
    for e in ext_all:
        if not e.get("main"):
            continue
        ext_avail[e["main"][0]] += 1
        k = e["main"][0]
        if k not in short or e["key"] in seen or len(chosen[k]) >= per_kind:
            continue
        chosen[k].append(e)
        seen.add(e["key"])
        stop = e["order"]
        if all(len(chosen[s]) >= per_kind for s in short):
            break
    if stop is not None:
        last = {src: max(e["order"] for e in ext_all if e["source"] == src) for src in ("owner", "lichess")}
        if any(stop > v for v in last.values()):
            raise SystemExit(f"the extension's measured prefix ends before the stopping point ({stop} vs {last}): measure more")
        print(f"extension drawn in the population's order up to order {stop[:12]}…; each source measured past it "
              f"({ {s: v[:12] for s, v in last.items()} })")
    items = [e for k in D.KINDS for e in chosen[k]]
    random.Random(CM.SEED).shuffle(items)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "marks.items.tsv", "w") as f:
        f.write("# WHY-0 C: the markers' items (seed string why0-marks:, one per game, half B; parts shuffled with seed 20261202)\n")
        f.write("id\tkind\tsource\tplatform game id\tply\tform\tuci\tlabel\tmain\tsentence\tevidence\n")
        for i, e in enumerate(items, 1):
            f.write(f"W{i:03d}\t{e['main'][0]}\t{e['source']}\t{e['key']}\t{e['ply']}\t{e['form']}\t{e['uci']}\t{e['label']}\t"
                    f"{e['main'][0]}:{e['main'][1]}\t{e['sentence']}\t{e['evidence']}\n")
    nparts = 0
    for p in range(0, len(items), part_size):
        nparts += 1
        with open(OUT / f"marks.part{nparts}.txt", "w") as f:
            f.write(HEAD)
            for i, e in enumerate(items[p:p + part_size], p + 1):
                f.write(dossier_entry(f"W{i:03d}", e) + "\n")
    print(f"main points available in half B by kind: {dict(avail)}")
    print(f"kinds under {per_kind} in half B, drawn further from the half-B extension (points_Bext.jsonl): "
          f"{sorted(short)}; main points there up to the stopping point {dict(ext_avail)}")
    print(f"chosen (one per game): {({k: len(v) for k, v in chosen.items()})}; {len(items)} items in {nparts} parts")
    return 0


def read_marks(p: str) -> dict:
    out = {}
    for row in csv.reader(open(p), delimiter="\t"):
        if not row or not row[0].startswith("W"):
            continue
        out[row[0]] = (row[1].strip().lower(), row[2].strip().lower())
    return out


def tally(paths: list[str]) -> int:
    key = {}
    for row in csv.reader(open(OUT / "marks.items.tsv"), delimiter="\t"):
        if row and row[0].startswith("W"):
            key[row[0]] = row[1]
    ms = [read_marks(p) for p in paths]
    for i, m in enumerate(ms, 1):
        miss = [k for k in key if k not in m]
        print(f"marker {i}: {len(m)} answers; missing {miss}")
    print("per kind: true (2 of 3) | the point (2 of 3) | the point, unanimous | the point per marker")
    for kind in D.KINDS + ("all",):
        ids = [k for k, v in key.items() if kind == "all" or v == kind]
        if not ids:
            continue
        tr = sum(1 for k in ids if sum(m.get(k, ("", ""))[0] == "yes" for m in ms) >= 2)
        pt = sum(1 for k in ids if sum(m.get(k, ("", ""))[1] == "yes" for m in ms) >= 2)
        un = sum(1 for k in ids if all(m.get(k, ("", ""))[1] == "yes" for m in ms))
        per = [sum(1 for k in ids if m.get(k, ("", ""))[1] == "yes") for m in ms]
        lo, hi = wilson(tr, len(ids))
        lo2, hi2 = wilson(pt, len(ids))
        verdict = "PASSES" if pt / len(ids) >= BAR else "below the bar"
        print(f"  {kind:9s} n {len(ids):3d}  true {tr}/{len(ids)} = {tr / len(ids):.3f} [{lo:.3f}, {hi:.3f}]  point {pt}/{len(ids)} = "
              f"{pt / len(ids):.3f} [{lo2:.3f}, {hi2:.3f}] {verdict}  unanimous {un}  per marker {per}")
    return 0


def main() -> int:
    if sys.argv[1] == "build":
        return build(int(sys.argv[2]) if len(sys.argv) > 2 else 30, int(sys.argv[3]) if len(sys.argv) > 3 else 30)
    return tally(sys.argv[2:])


if __name__ == "__main__":
    raise SystemExit(main())

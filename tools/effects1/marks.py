"""EFFECTS-1: the markers' rounds (B's re-mark, C's half-A "worth saying" labels, D's judging round). No engine.

    python tools/effects1/marks.py build <round> [part size]   # .work/effects1/<round>.key.jsonl -> .work/effects1/<round>.partN.txt
    python tools/effects1/marks.py tally <round>               # review/scratch/effects1/<round>/m{1,2,3}.p{N}.tsv -> the shares

Each item: the position (FEN and a board), the side to move, the move, the sentence, and the engine's stored line from the move. Three
markers (fresh subagents, no engine, python-chess for board facts) answer per item: true? (yes / no) and worth saying? (yes / partly / no).
An item is true / worth saying when 2 of 3 say yes (EVAL.md "EFFECTS-1"). Their answers are written as given to
review/scratch/effects1/<round>/m<marker>.p<part>.tsv (id, true, worth, note).
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.effects1 import common as E  # noqa: E402

GLOSSARY = """What the phrases mean (each is a count the move changes, read off the board before and after the move; "your" is the side
that moved, "their" the other side; for a capture, the board before is read with the captured piece already gone, so the capture
itself is never the change):
- "safe squares" of a piece: the squares it attacks that are empty or hold an enemy piece and are not attacked by an enemy pawn or by an
  enemy piece worth less than it (pins ignored). Counted over all the side's pieces of that kind.
- "opens lines for / blocks your bishop's diagonals": the squares along the bishop's diagonals up to and including the first pawn of
  either colour (other pieces ignored); "puts your bishop on longer / shorter diagonals": the same count, for the bishop that moved.
- "open file": a file with no pawn; "half-open file" (for a side): no pawn of that side and at least one enemy pawn.
- "hemmed-in piece / almost no safe squares": a knight, bishop, rook or queen off its starting square with at most one safe square.
- "hems your bishop in behind your own pawns": a bishop whose side has at least 3 pawns on the bishop's square colour, at least 2 of them
  blocked (the square ahead holds a pawn), and at least as many pawns on that colour as on the other (a bad bishop).
- "your rook on the seventh rank": a rook on the opponent's second rank while their king is on its back rank or a pawn of theirs is on
  their second rank.
- "develops a piece": a knight or bishop off its starting square.
- "pawn shield": the king's file and the files beside it with a pawn of the side one or two squares in front of the king.
- "a file next to your king": the king's file or one beside it with no pawn of the side.
- "pieces aiming at / in the attack on the king": enemy knights, bishops, rooks and queens attacking a square of the king zone (the king's
  square, the squares around it, and the three squares two ranks in front of it); "adds a piece / 2 pieces to the attack", "takes a piece
  out of the attack": that count goes up or down by the number said.
- "squares around the king under fire": squares of that king zone attacked by an enemy piece or pawn.
- "room for the king": squares next to the king that are empty or hold an enemy piece and are not attacked.
- "castled": the king on g1/h1 (no rook on h1) or a1-c1 (no rook on a1), relative to its side; "stuck in the centre": on the d- or
  e-file with no castling right left.
- "space": squares on files c-f, ranks 2-4 from the side's own end, not attacked by an enemy pawn and not holding the side's pawn.
- "control of the centre": the number of the side's pieces and pawns attacking d4, e4, d5, e5 (summed over the four squares).
- "undefended / loose piece": a knight, bishop, rook or queen of the side that no piece or pawn of its side defends.
- "hanging": a piece or pawn attacked by the enemy and not defended; the sentence says "pawn" when every unit whose state the move
  changed is a pawn, "piece" otherwise.
- "attacked by a cheaper piece": a piece attacked by an enemy pawn or an enemy piece worth less.
- "passed pawn": no enemy pawn in front of it on its file or the files beside it; "protected passed pawn": a passed pawn defended by a
  pawn; "isolated": no pawn of the side on the files beside it; "doubled": two or more on one file; "backward": not isolated, no pawn of
  the side on a neighbouring file level with it or behind it, and the square in front attacked by an enemy pawn or holding one; "pawn islands": groups of the side's pawns on adjacent files.
- "separates your X-pawn from your other pawns": the X-pawn had a pawn of its side on a neighbouring file at most one rank away before
  the move and has none after; "links your X-pawn with your other pawns": the reverse. The pawns on one file count as one (a file is in
  touch when any of its pawns is).
"""

INSTRUCTIONS = """You are marking sentences that say what a chess move does. For each item you get the position before the move (FEN
and a board, White's pieces upper case), the move, the sentence, and a strong engine's line from the move (for context: what follows).
Answer two questions per item:

1. TRUE? (yes / no): is every claim in the sentence correct on the board? Check each claim against the position before and after the
   move with the definitions below (python-chess is available to you for board facts; do not run any chess engine). "No" when any
   claim is wrong, or when it is technically true but misleading about what the move does (for example a "but" that presents a gain
   as a cost, or a cost that the engine's line shows does not happen).
2. WORTH SAYING? (yes / partly / no): would a player reviewing this game want to be told this about the move? "yes" when it tells them
   something real and useful about the move; "partly" when it is true but minor or obvious; "no" when it is trivial, beside the point,
   or misleading.

Be strict and independent. Answer every item, one line each, tab-separated, nothing else in the block:
<id>\t<yes|no>\t<yes|partly|no>\t<a short note: what you checked, or what is wrong>
"""


def numbered_line(fen: str, ucis: list[str]) -> str:
    b = chess.Board(fen)
    parts = []
    for u in ucis:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        parts.append((f"{b.fullmove_number}." if b.turn == chess.WHITE else
                      (f"{b.fullmove_number}..." if not parts else "")) + b.san(m))
        b.push(m)
    return " ".join(parts)


def board_text(b: chess.Board) -> str:
    rows = []
    for r in range(7, -1, -1):
        rows.append(f"{r + 1} " + " ".join(str(b.piece_at(chess.square(f, r)) or ".") for f in range(8)))
    rows.append("  a b c d e f g h")
    return "\n".join(rows)


def item_text(s: dict) -> str:
    b = chess.Board(s["fen"])
    line = numbered_line(s["fen"], [s["uci"]] + list(s.get("stored_after") or []))
    return (f"=== {s['id']}\nFEN: {s['fen']} ({'White' if b.turn else 'Black'} to move)\n{board_text(b)}\n"
            f"The move: {s['san']}\nThe sentence: {s['sentence']}\nThe engine's line from the move: {line}\n")


def build(rnd: str, size: int = 35) -> list[str]:
    items = [json.loads(l) for l in open(E.DATA / f"{rnd}.key.jsonl")]
    parts = [items[i:i + size] for i in range(0, len(items), size)]
    paths = []
    for p, chunk in enumerate(parts, 1):
        txt = [f"EFFECTS-1, round {rnd}, part {p} of {len(parts)}: {len(chunk)} items.\n", INSTRUCTIONS, GLOSSARY]
        txt += [item_text(s) for s in chunk]
        path = E.DATA / f"{rnd}.part{p}.txt"
        path.write_text("\n".join(txt))
        paths.append(str(path))
    print(f"built {rnd}: {len(items)} items in {len(parts)} parts of at most {size}")
    return paths


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return (max(0.0, (c - m) / d), min(1.0, (c + m) / d))


def read_marks(rnd: str) -> dict[str, dict[str, tuple[str, str, str]]]:
    """id -> marker -> (true, worth, note)."""
    marks: dict = defaultdict(dict)
    for path in sorted((E.SCRATCH / rnd).glob("m*.p*.tsv")):
        mk = path.name.split(".")[0]
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3 and p[0].strip()[:1].isalpha() and p[0].strip()[1:].isdigit():
                marks[p[0].strip()][mk] = (p[1].strip().lower(), p[2].strip().lower(), p[3].strip() if len(p) > 3 else "")
    return marks


def verdicts(marks_i: dict) -> dict:
    v = list(marks_i.values())
    return {"n": len(v), "true": sum(x[0] == "yes" for x in v) >= 2, "worth": sum(x[1] == "yes" for x in v) >= 2,
            "worth_yp": sum(x[1] in ("yes", "partly") for x in v) >= 2,
            "worth_score": sum({"yes": 1.0, "partly": 0.5}.get(x[1], 0.0) for x in v) / max(len(v), 1),
            "unanimous_true": all(x[0] == "yes" for x in v), "per_marker_true": {m: x[0] == "yes" for m, x in marks_i.items()}}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "build":
        build(a[1], int(a[2]) if len(a) > 2 else 35)

"""POS-1 B2: the L1 sample for the hand-checks (POSITIONAL.md "Pass rules", L1). No engine.

    python tools/pos1/l1_sample.py <positions_li.tsv> <out dir> <li jsonl ...> [--half 1] [--seed 20261130] [--only f1,f2]
        [--tag round1]

For every feature, a seeded sample of positions of the given half (B = 1 by default) where it fires for one side (the side
drawn at random among those it fires for), one position per game: 30 items, 50 for weak_square, bad_bishop and
restricted_piece. For mobility the claim is one of the side's pieces (drawn at random) and the moves counted for it.
Writes <out dir>/l1_items_<tag>.tsv (item, feature, key, ply, side, fen, claim) and <out dir>/l1_dossiers_<tag>.txt (the
definitions, then each item's board, pieces and claim) for the marker, who never sees this code.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from zugzwang.positional import features as Fe  # noqa: E402

PER = 30
PER_FUZZY = 50
NAMES = {chess.PAWN: "P", chess.KNIGHT: "N", chess.BISHOP: "B", chess.ROOK: "R", chess.QUEEN: "Q", chess.KING: "K"}

#: The written definitions the marker checks against (POSITIONAL.md "Features (as built)").
DEFS = {n: " ".join(f.__doc__.split()) for n, f in Fe.FUNCS.items()}
DEFS["king_shield"] += (" The claim is a WEAK SHIELD: the king is on files a-c or f-h on relative rank 1 or 2 and at most "
                        "one of those files has such a pawn; the claim lists the files that do.")
DEFS["king_attackers"] += (" The king zone: " + " ".join(Fe.king_zone.__doc__.split()) +
                           " The claim lists the attacking pieces (it fires at 2 or more).")
DEFS["pawn_islands"] += " It fires at 2 or more islands; the claim lists every island."
DEFS["mobility"] = (" ".join(Fe.mobility_moves.__doc__.split()) + " The claim names ONE of the side's pieces and lists "
                    "the moves counted for that piece; it is correct when the list is exactly that piece's moves under "
                    "the definition.")
DEFS["restricted_piece"] += " Safe move: " + " ".join(Fe.safe_moves.__doc__.split())


def board_text(b: chess.Board) -> str:
    rows = []
    for r in range(7, -1, -1):
        cells = []
        for f in range(8):
            p = b.piece_at(chess.square(f, r))
            cells.append(p.symbol() if p else ".")
        rows.append(f"{r + 1} " + " ".join(cells))
    rows.append("  a b c d e f g h")
    return "\n".join(rows)


def pieces_text(b: chess.Board) -> str:
    out = []
    for c, name in ((chess.WHITE, "White"), (chess.BLACK, "Black")):
        parts = []
        for pt in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
            for s in sorted(b.pieces(pt, c)):
                parts.append(NAMES[pt] + chess.square_name(s))
        out.append(f"{name}: " + " ".join(parts))
    return "\n".join(out)


def main() -> int:
    args = sys.argv[1:]
    opts = {"--half": "1", "--seed": "20261130", "--only": "", "--tag": "round1"}
    for k in list(opts):
        if k in args:
            i = args.index(k)
            opts[k] = args[i + 1]
            del args[i:i + 2]
    pos_path, out_dir, jsonls = args[0], Path(args[1]), args[2:]
    half = opts["--half"]
    rng = random.Random(int(opts["--seed"]))
    only = [x for x in opts["--only"].split(",") if x] or list(Fe.FEATURES)
    # candidate (key, ply) per feature from the table (the mover's or the opponent's value > 0), then checked on the board
    cands = defaultdict(list)
    with open(pos_path) as f:
        r = csv.reader(f, delimiter="\t")
        head = next(r)
        idx = {h: i for i, h in enumerate(head)}
        for row in r:
            if row[idx["half"]] != half or row[idx["set"]] != "li":
                continue
            for n in only:
                m, o = row[idx[n]].split(":")
                if m != "0" or o != "0":
                    cands[n].append((row[idx["key"]], int(row[idx["ply"]])))
    sans = {}
    want = {k for n in only for k, _ in cands[n]}
    for p in jsonls:
        with open(p) as f:
            for line in f:
                j = json.loads(line)
                if j["id"] in want:
                    sans[j["id"]] = j["san"]
    items = []
    for n in only:
        per = PER_FUZZY if n in Fe.FUZZY else PER
        pool = sorted(set(cands[n]))
        rng.shuffle(pool)
        seen = set()
        got = 0
        for key, ply in pool:
            if got >= per:
                break
            if key in seen or key not in sans:
                continue
            b = chess.Board()
            for s in sans[key][:ply]:
                b.push_san(s)
            sides = [c for c in (chess.WHITE, chess.BLACK) if Fe.fires(n, b, c, Fe.FUNCS[n](b, c))]
            if not sides:
                continue
            c = rng.choice(sides)
            its = Fe.FUNCS[n](b, c)
            if n == "mobility":
                pieces = sorted({a for a, _ in its} | set(
                    s for pt in Fe.MOVERS for s in b.pieces(pt, c)))
                pc = rng.choice(pieces)
                mv = [d for a, d in its if a == pc]
                claim = (f"{'White' if c else 'Black'}'s {chess.piece_name(b.piece_type_at(pc))} on "
                         f"{chess.square_name(pc)}: counted moves to " + (", ".join(chess.square_name(d) for d in mv) or "none")
                         + f" ({len(mv)})")
            else:
                claim = f"{'White' if c else 'Black'}'s {n}: {Fe.name_items(n, its)}"
            seen.add(key)
            got += 1
            items.append({"feature": n, "key": key, "ply": ply, "side": "white" if c else "black", "fen": b.fen(),
                          "claim": claim, "board": b})
        print(f"{n}: {got} items (of {len(pool)} candidate positions in half {half})")
    rng.shuffle(items)
    tag = opts["--tag"]
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / f"l1_items_{tag}.tsv", "w") as f:
        f.write("item\tfeature\tkey\tply\tside\tfen\tclaim\n")
        for i, it in enumerate(items, 1):
            f.write(f"{i}\t{it['feature']}\t{it['key']}\t{it['ply']}\t{it['side']}\t{it['fen']}\t{it['claim']}\n")
    with open(out_dir / f"l1_dossiers_{tag}.txt", "w") as f:
        f.write("# POS-1 L1 hand-check: the definitions\n\n")
        f.write("Relative rank counts from the side's own back rank (White's rank 1 = Black's rank 8 = relative rank 1).\n"
                "Light squares: a8, b1, c2, ... (h1 is light, a1 is dark). Piece values: pawn 1, knight 3, bishop 3, "
                "rook 5, queen 9, king above all. Starting squares: knights b1 g1 / b8 g8, bishops c1 f1 / c8 f8, rooks "
                "a1 h1 / a8 h8, queen d1 / d8.\n\n")
        for n in sorted({it["feature"] for it in items}):
            f.write(f"- {n}: {DEFS[n]}\n")
        f.write("\n# The items\n")
        for i, it in enumerate(items, 1):
            b = it["board"]
            f.write(f"\n## item {i} — {it['feature']} — {it['side']}\n")
            f.write(f"position: lichess game {it['key']}, before ply {it['ply']} ({'White' if b.turn else 'Black'} to move)\n")
            f.write(f"FEN: {b.fen()}\n{board_text(b)}\n{pieces_text(b)}\nclaim: {it['claim']}\n")
    print(f"{len(items)} items -> {out_dir}/l1_items_{tag}.tsv, l1_dossiers_{tag}.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

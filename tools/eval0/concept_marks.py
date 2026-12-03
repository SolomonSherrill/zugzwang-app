"""EVAL-0 B: the markers' check of the concepts (EVAL.md "B", as POS-1's L1).

    python tools/eval0/concept_marks.py build [parts]   # the items, the parts for the markers, the key
    python tools/eval0/concept_marks.py tally           # the share correct per concept, the planted errors caught

For each concept, 30 items in the order of sha1("eval0-concepts:" + key + ":" + concept + ":" + side) over (position, side)
pairs of the half-A population: 24 where the concept is non-zero for the side, 6 where it is zero (fewer non-zero when fewer
exist, the rest zero). Beside them, one planted error per 10 items (a copy of a further item with its value changed by one and
its list changed to match), recorded only in the key. The parts are shuffled (seed 20261202); markers see no key.
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict

import chess

from tools.eval0 import common as C
from tools.eval0 import concepts as K
from tools.eval0.population import load

N_NONZERO, N_ZERO = 24, 6
POOL = 6000

DEFS = {
    "pawns": "the number of the side's pawns", "knights": "the number of the side's knights",
    "bishops": "the number of the side's bishops", "rooks": "the number of the side's rooks",
    "queens": "the number of the side's queens",
    "passed": "the side's passed pawns: a pawn with no enemy pawn ahead of it on its own file or either adjacent file",
    "passed_rank": "over the side's passed pawns (a passed pawn: no enemy pawn ahead of it on its own file or either adjacent file), the sum of (the pawn's rank counted from the side's own back "
                   "rank, where the back rank is 0, minus 1): a pawn on its 2nd rank counts 0, on its 7th counts 5",
    "protected_passed": "the side's passed pawns (a passed pawn: no enemy pawn ahead of it on its own file or either adjacent file) defended by a pawn of the side",
    "isolated": "the side's pawns with no pawn of the side on either adjacent file",
    "doubled": "on a file holding two or more of the side's pawns, every such pawn except the rearmost one (rearmost from "
               "the side's point of view)",
    "backward": "a pawn of the side that is not isolated, with no pawn of the side on an adjacent file on the same rank or "
                "behind it (from the side's point of view), and whose square one ahead is attacked by an enemy pawn or holds "
                "an enemy pawn",
    "connected": "the side's pawns with a pawn of the side on an adjacent file on the same rank or one rank behind it (from "
                 "the side's point of view)",
    "islands": "the number of groups of adjacent files holding the side's pawns",
    "knight_mob": "over the side's knights, the number of safe moves: a move (pins ignored) to an empty or enemy-occupied "
                  "square that is not attacked by an enemy pawn and not attacked by an enemy piece of lower value than the "
                  "knight (values: pawn 1, knight 3, bishop 3, rook 5, queen 9, king 100)",
    "bishop_mob": "over the side's bishops, the number of safe moves: a move (pins ignored) to an empty or enemy-occupied square that is not attacked by an enemy pawn and not attacked by an enemy piece of lower value than the bishop (values: pawn 1, knight 3, bishop 3, rook 5, queen 9, king 100)",
    "rook_mob": "over the side's rooks, the number of safe moves: a move (pins ignored) to an empty or enemy-occupied square that is not attacked by an enemy pawn and not attacked by an enemy piece of lower value than the rook (values: pawn 1, knight 3, bishop 3, rook 5, queen 9, king 100)",
    "queen_mob": "over the side's queens, the number of safe moves: a move (pins ignored) to an empty or enemy-occupied square that is not attacked by an enemy pawn and not attacked by an enemy piece of lower value than the queen (values: pawn 1, knight 3, bishop 3, rook 5, queen 9, king 100)",
    "bishop_scope": "over the side's bishops, the squares on each of its four diagonals going outward up to and including "
                    "the first square holding a pawn of either colour (pieces other than pawns, kings included, do not stop "
                    "the count), summed over the bishops",
    "rook_open": "the side's rooks standing on a file with no pawn of either colour",
    "rook_half_open": "the side's rooks standing on a file with no pawn of the side and at least one enemy pawn",
    "bishop_pair": "1 when the side has bishops on both square colours, else 0",
    "bad_bishop": "the side's bishops for which: the side has at least 3 pawns on squares of the bishop's colour, at least 2 "
                  "of those pawns are blocked (the square directly ahead of the pawn holds a pawn of either colour), and the "
                  "side has at least as many pawns on the bishop's colour as on the other colour",
    "rook_seventh": "the side's rooks on the side's 7th rank, counted only when the enemy king is on the side's 8th rank or an "
                    "enemy pawn stands on the side's 7th rank",
    "developed": "the side's knights and bishops not on their starting squares (b1, c1, f1, g1 for White; b8, c8, f8, g8 for "
                 "Black)",
    "restricted": "the side's knights, bishops, rooks and queens not on their starting squares with at most one safe move "
                  "(a safe move: a move, pins ignored, to an empty or enemy-occupied square not attacked by an enemy pawn and not attacked by an enemy piece of lower value than the moving piece; values pawn 1, knight 3, bishop 3, rook 5, queen 9, king 100)",
    "shield": "of the king's file and the files either side of it, the files with a pawn of the side one or two squares in "
              "front of the king (from the side's point of view); the value is the number of such files (0-3)",
    "king_open_files": "of the king's file and the files either side of it, the files with no pawn of the side anywhere on "
                       "them",
    "king_attackers": "the ENEMY knights, bishops, rooks and queens that attack at least one square of the side's king zone "
                      "(the king's square, the squares next to it, and the three squares two ranks in front of the king on "
                      "the king's file and the files either side; attacks as the pieces stand, blocked by any piece)",
    "zone_attacked": "the squares of the side's king zone (the king's square, the squares next to it, and the three squares two ranks in front of the king on the king's file and the files either side) attacked by any enemy piece, pawn or king",
    "king_free": "the squares next to the side's king that are empty or hold an enemy piece and are not attacked by the enemy "
                 "(attacks seen with the side's king lifted off its square)",
    "castled": "1 when the side's king is on its back rank on g or h with no rook of the side on h of that rank, or on a, b "
               "or c with no rook of the side on a of that rank; else 0",
    "king_stuck": "1 when the side's king is on the d- or e-file and the side has no castling right left; else 0",
    "space": "squares on files c-f, on the side's 2nd, 3rd and 4th ranks, not attacked by an enemy pawn and not holding a "
             "pawn of the side",
    "centre": "over the squares d4, e4, d5, e5: the number of the side's pieces and pawns (king included) attacking each, "
              "summed over the four squares",
    "loose": "the side's knights, bishops, rooks and queens that are not defended: no piece or pawn of the side attacks the "
             "square, also counting a defender that would attack it once an enemy slider attacking that square is removed",
    "hanging": "the side's pieces and pawns (not the king) that are attacked by the enemy and not defended (defended: a piece "
               "or pawn of the side attacks the square, also counting a defender that would attack it once an enemy slider "
               "attacking that square is removed)",
    "attacked_by_lesser": "the side's knights, bishops, rooks and queens attacked by an enemy pawn or an enemy piece of lower "
                          "value (not the king; values pawn 1, knight 3, bishop 3, rook 5, queen 9)",
    "outposts": "the side's knights and bishops on the side's 4th, 5th or 6th rank, on a square no enemy pawn can ever attack "
                "(no enemy pawn on an adjacent file further up the board from the side's point of view), defended by a pawn "
                "of the side",
    "holes": "squares on the side's 3rd and 4th ranks, files b-g, that no pawn of the side can ever attack (no pawn of the "
             "side on an adjacent file on a lower rank from the side's point of view), not holding a pawn of the side, and "
             "attacked by at least one enemy piece or pawn",
}
UNIT = {"islands": "the islands (as files)", "shield": "the files", "king_open_files": "the files",
        "knight_mob": "the safe moves, by piece", "bishop_mob": "the safe moves, by piece", "rook_mob": "the safe moves, by piece",
        "queen_mob": "the safe moves, by piece", "bishop_scope": "the squares, by bishop",
        "centre": "each attacker -> centre square", "king_attackers": "the enemy pieces' squares"}


def board_text(b: chess.Board) -> str:
    rows = []
    for r in range(7, -1, -1):
        rows.append(f"{r + 1} " + " ".join((b.piece_at(chess.square(f, r)) or ".").__str__() for f in range(8)))
    rows.append("  a b c d e f g h")
    return "\n".join(rows)


def plant(rnd, concept, value, items, b, c):
    """A wrong claim: the value changed by one (a 0/1 concept flipped), the list changed to match where it can be."""
    if concept in ("bishop_pair", "castled", "king_stuck"):
        return 1 - value, items
    if concept in ("passed_rank", "islands"):
        return (value - 1 if value > 0 and rnd.random() < 0.5 else value + 1), items
    if value > 0 and rnd.random() < 0.5:
        return value - 1, items[:-1]
    if concept in ("shield", "king_open_files"):
        extra = [f for f in range(8) if f not in items]
    elif items and isinstance(items[0], tuple):
        return value + 1, items
    else:
        extra = [s for s in chess.SQUARES if s not in items]
    if not extra:
        return value - 1, items[:-1]
    return value + 1, sorted(items + [rnd.choice(extra)])


def build(parts: int = 8) -> None:
    rows = load()
    status = json.load(open(C.DATA / "pop.json"))["status"]
    popA = [r for r, s in zip(rows, status) if s == "ok" and r["half"] == 0]
    popA.sort(key=lambda r: C.sha("eval0-concepts-pool:" + r["key"]))
    popA = popA[:POOL]
    boards = {r["key"]: chess.Board(r["fen"]) for r in popA}
    rnd = random.Random(C.SEED)
    items, planted = [], []
    for name in K.NAMES:
        pairs = sorted(((r["key"], side) for r in popA for side in ("w", "b")),
                       key=lambda kv: C.sha(f"eval0-concepts:{kv[0]}:{name}:{kv[1]}"))
        nz, z, extra = [], [], []
        for key, side in pairs:
            colour = chess.WHITE if side == "w" else chess.BLACK
            v, it = K.FUNCS[name](boards[key], colour)
            rec = (key, side, v, it)
            if v and len(nz) < N_NONZERO:
                nz.append(rec)
            elif not v and len(z) < N_ZERO:
                z.append(rec)
            elif len(extra) < 3 and v:
                extra.append(rec)
            if len(nz) >= N_NONZERO and len(z) >= N_ZERO and len(extra) >= 3:
                break
        chosen = nz + z
        if len(chosen) < 30:
            more = [p for p in pairs if p not in {(k, s) for k, s, _, _ in chosen}]
            for key, side in more:
                colour = chess.WHITE if side == "w" else chess.BLACK
                v, it = K.FUNCS[name](boards[key], colour)
                chosen.append((key, side, v, it))
                if len(chosen) >= 30:
                    break
        for key, side, v, it in chosen:
            items.append({"concept": name, "key": key, "side": side, "value": v, "items": it, "planted": False})
        for key, side, v, it in extra[:3]:
            colour = chess.WHITE if side == "w" else chess.BLACK
            pv, pit = plant(rnd, name, v, list(it), boards[key], colour)
            planted.append({"concept": name, "key": key, "side": side, "value": pv, "items": pit, "planted": True,
                            "true_value": v})
    allit = items + planted
    rnd.shuffle(allit)
    for i, it in enumerate(allit, 1):
        it["id"] = f"C{i:04d}"
    key_path = C.DATA / "concept_marks.key.jsonl"
    with open(key_path, "w") as f:
        for it in allit:
            f.write(json.dumps({k: v for k, v in it.items() if k != "items"} | {"items": K.describe(it["concept"], it["items"])}) + "\n")
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "concept_marks.set.txt").write_text(
        "".join(f"{it['id']}\t{it['key']}\t{it['side']}\t{it['concept']}\n" for it in allit))
    size = -(-len(allit) // parts)
    for p in range(parts):
        chunk = allit[p * size:(p + 1) * size]
        out = [f"EVAL-0 B, the concepts' check, part {p + 1} of {parts}: {len(chunk)} items.\n"]
        for it in chunk:
            b = boards[it["key"]]
            side = "White" if it["side"] == "w" else "Black"
            out.append(f"=== {it['id']}\nFEN: {b.fen()}\n{board_text(b)}\n"
                       f"Concept: {it['concept']} for {side}. Definition: {DEFS[it['concept']]}.\n"
                       f"Claimed value: {it['value']}. Claimed {UNIT.get(it['concept'], 'the squares')}: "
                       f"{K.describe(it['concept'], it['items'])}\n")
        (C.DATA / f"concept_marks.part{p + 1}.txt").write_text("\n".join(out))
    print(f"built: {len(items)} items ({len(K.NAMES)} concepts), {len(planted)} planted, {parts} parts of up to {size}; "
          f"pool {len(popA)} half-A population positions")
    shortfall(items)


def shortfall(items: list[dict] | None = None) -> None:
    """Concepts whose 30 checked items are not 24 non-zero and 6 zero (build fills a shortage from the other kind)."""
    if items is None:
        items = [json.loads(line) for line in open(C.DATA / "concept_marks.key.jsonl")]
    items = [it for it in items if not it["planted"]]
    nz = {n: sum(1 for it in items if it["concept"] == n and it["value"]) for n in K.NAMES}
    print("concepts with fewer than 24 non-zero items:", [n for n in K.NAMES if nz[n] < N_NONZERO] or "none")
    print("concepts with fewer than 6 zero items (filled with non-zero ones):",
          [f"{n} ({30 - nz[n]} zero)" for n in K.NAMES if 30 - nz[n] < N_ZERO] or "none")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return ((c - m) / d, (c + m) / d)


def tally() -> None:
    key = {json.loads(l)["id"]: json.loads(l) for l in open(C.DATA / "concept_marks.key.jsonl")}
    marks = {}
    for path in sorted(C.SCRATCH.glob("concept_marks/m*.tsv")):
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].startswith("C"):
                marks[p[0]] = p[1].strip().lower()
    per = defaultdict(lambda: [0, 0])
    caught = [0, 0]
    missing = [i for i in key if i not in marks]
    for i, it in key.items():
        if i not in marks:
            continue
        ok = marks[i] == "yes"
        if it["planted"]:
            caught[1] += 1
            caught[0] += (not ok)
        else:
            per[it["concept"]][1] += 1
            per[it["concept"]][0] += ok
    print(f"marked {len(marks)} of {len(key)}; missing {len(missing)}")
    print(f"planted errors caught: {caught[0]}/{caught[1]}")
    for n in K.NAMES:
        k, m = per[n]
        lo, hi = wilson(k, m)
        flag = "" if m and k / m >= 0.90 else "  BELOW 0.90"
        print(f"  {n:20s} {k}/{m} = {k / m if m else 0:.3f} [{lo:.3f}, {hi:.3f}]{flag}")


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(*(int(x) for x in sys.argv[2:]))
    elif sys.argv[1] == "shortfall":
        shortfall()
    else:
        tally()

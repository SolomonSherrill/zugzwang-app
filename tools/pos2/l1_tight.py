"""POS-2 B: L1 of the chosen rules' board conditions on fresh B (POSITIONAL.md "POS-2", "The judging"). No engine.

    python tools/pos2/l1_tight.py <fresh_B_positions.jsonl> <out prefix>
    python tools/pos2/l1_tight.py --score <out prefix> <marks.tsv>

Draws, with seed 20261130, from the fresh-B positions (one per game) where each chosen rule fires for the side to move as
the side that benefits: 50 items for Wa (the weak square, fuzzy), 30 for Ka (the king's attackers) and 30 for P (passed
pawns). Each item claims what the rule names on that board (every square or piece it names, and only those). Mixed in,
from other positions, 8 planted items per rule: the same claim with one named thing replaced by one the rule does not name
(the markers' check, as POS-1's l1_decoys). Shuffled together (seed 20261130); the marker is told some claims may be wrong
and is given the written definitions, never the code. Writes <prefix>.dossier.txt (for the marker) and <prefix>.key.tsv
(item, rule, key, ply, planted). --score prints, per rule, precision with a Wilson 95 % interval on the true items and the
planted items caught.
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.pos1.l1_sample import board_text, pieces_text  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402
from zugzwang.positional import tight as T  # noqa: E402

RULES = {"Wa": 50, "Ka": 30, "P": 30}
PLANTED = 8
SIDE = T.SIDE

DEFINITIONS = """# POS-2 L1: the definitions

"Relative rank" counts from a side's own back rank (rank 1 for White, rank 8 for Black is relative rank 1). Attacks are by
the pieces' move patterns through empty squares (pins ignored); pawns attack diagonally forward.

- **weak square** (of a side, "the weak side"): a square on the weak side's relative rank 3 or 4, on files b to g, such that
  (a) no pawn of the weak side stands on it; (b) the other side attacks it with at least one piece or pawn; (c) no pawn of the
  weak side can ever cover it, even by captures: a pawn covers a square from a file next to it, one relative rank behind it,
  and a pawn on file g at relative rank q can reach a square on file f' at relative rank r' (by pushes and captures) only if
  q <= r' and |g - f'| <= r' - q; no pawn of the weak side can reach either covering square that way; (d) the weak side has at
  least one pawn on a file next to the square; (e) more than 6 knights, bishops, rooks and queens (both sides together) are on
  the board; and (f) no piece of the other side stands on it. The claim lists every such square of the weak side.
- **attackers of the king zone** (of a side, against the enemy king): the side's knights, bishops, rooks and queens that
  attack at least one square of the enemy king's zone: the king's square, the squares next to it, and the three squares two
  ranks in front of it (on the king's file and the files beside it, two ranks towards the far side of the board from the
  king's own back rank). The claim lists every such piece, says there are at least two, and says the side has a queen.
- **passed pawn**: a pawn with no enemy pawn ahead of it on its own file or either file beside it. The claim lists every
  passed pawn of the side.

Each item below makes one claim. **Some claims may be wrong.** An item is correct only if every square or piece it names
qualifies under the definition and every condition it states holds.
"""


def claim(rule: str, b: chess.Board, ben: bool, items: list[int]) -> str:
    opp = not ben
    names = ", ".join(chess.square_name(s) for s in sorted(items))
    if rule == "Wa":
        return f"{SIDE[opp]}'s weak squares are: {names}."
    if rule == "Ka":
        ps = ", ".join(f"{chess.piece_name(b.piece_type_at(s))} on {chess.square_name(s)}" for s in sorted(items))
        return (f"{SIDE[ben]}'s pieces attacking the zone of {SIDE[opp]}'s king (on {chess.square_name(b.king(opp))}) are: "
                f"{ps} ({len(items)}, at least two); {SIDE[ben]} has a queen.")
    return f"{SIDE[ben]}'s passed pawns are: {names}."


def named(rule: str, b: chess.Board, ben: bool) -> list[int]:
    if rule == "Wa":
        return T.targets("Wa", b, ben)[0]
    if rule == "Ka":
        if not T.position_ok("Ka", b, ben):
            return []
        a = Fe.king_attackers(b, not ben)
        return a if len(a) >= 2 else []
    return Fe.passed(b, ben)


def plant(rule: str, b: chess.Board, ben: bool, items: list[int], rng: random.Random) -> list[int] | None:
    """The claim with one named thing replaced by one the rule does not name, or None where there is none."""
    opp = not ben
    if rule == "Wa":
        region = [s for s in chess.SQUARES if Fe.rel_rank(s, opp) in (2, 3) and 1 <= chess.square_file(s) <= 6
                  and s not in items]
        alt = region
    elif rule == "Ka":
        alt = [s for pt in Fe.MOVERS for s in b.pieces(pt, ben) if s not in items]
    else:
        alt = [s for s in b.pieces(chess.PAWN, ben) if s not in items]
    if not alt or not items:
        return None
    out = list(items)
    out[rng.randrange(len(out))] = rng.choice(sorted(alt))
    return out


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    z = 1.959963984540054
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - r) / d, (c + r) / d


def build(src: str, prefix: str) -> int:
    pos = [json.loads(x) for x in open(src)]
    rng = random.Random(20261130)
    order = list(range(len(pos)))
    rng.shuffle(order)
    used = set()
    items = []
    for rule, n in RULES.items():
        got = planted = 0
        for i in order:
            if got >= n and planted >= PLANTED:
                break
            if i in used:
                continue
            p = pos[i]
            b = chess.Board(p["fen"])
            ben = b.turn
            nm = named(rule, b, ben)
            if not nm:
                continue
            if got < n:
                items.append((rule, p, sorted(nm), False))
                got += 1
                used.add(i)
            elif planted < PLANTED:
                pl = plant(rule, b, ben, nm, rng)
                if pl is None:
                    continue
                items.append((rule, p, sorted(pl), True))
                planted += 1
                used.add(i)
    rng.shuffle(items)
    with open(prefix + ".dossier.txt", "w") as fo, open(prefix + ".key.tsv", "w") as fk:
        fo.write(DEFINITIONS)
        fk.write("item\trule\tkey\tply\tplanted\n")
        for j, (rule, p, nm, pl) in enumerate(items, 1):
            b = chess.Board(p["fen"])
            fo.write(f"\n## L{j}\nposition: {'White' if b.turn else 'Black'} to move\nFEN: {p['fen']}\n{board_text(b)}\n"
                     f"{pieces_text(b)}\nclaim: {claim(rule, b, b.turn, nm)}\n")
            fk.write(f"L{j}\t{rule}\t{p['key']}\t{p['ply']}\t{int(pl)}\n")
    print(f"{len(items)} items ({sum(1 for x in items if x[3])} planted) -> {prefix}.dossier.txt; key {prefix}.key.tsv")
    return 0


def score(prefix: str, marks: str) -> int:
    key = {r[0]: r for r in (x.rstrip("\n").split("\t") for x in list(open(prefix + ".key.tsv"))[1:])}
    mk = {r[0]: r for r in (x.rstrip("\n").split("\t") for x in open(marks)) if r and r[0] in key}
    print(f"marks for {len(mk)} of {len(key)} items")
    for rule in RULES:
        tr = [k for k, r in key.items() if r[1] == rule and r[4] == "0"]
        pl = [k for k, r in key.items() if r[1] == rule and r[4] == "1"]
        ok = sum(1 for k in tr if mk.get(k, ["", ""])[1] == "yes")
        caught = sum(1 for k in pl if mk.get(k, ["", ""])[1] == "no")
        lo, hi = wilson(ok, len(tr))
        print(f"  {rule}: precision {ok}/{len(tr)} = {ok / max(1, len(tr)):.3f} [Wilson {lo:.3f}, {hi:.3f}] -> "
              f"L1 {'PASS' if ok / max(1, len(tr)) >= 0.90 else 'fail'}; planted errors caught {caught}/{len(pl)}")
        for k in tr:
            if mk.get(k, ["", ""])[1] != "yes":
                print(f"    {k} ({key[k][2]} ply {key[k][3]}): {mk.get(k, ['', '', 'no mark'])[-1]}")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit(score(a[1], a[2]) if a[0] == "--score" else build(a[0], a[1]))

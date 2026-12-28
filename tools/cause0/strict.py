"""CAUSE-0, after the checker of his page (check-C.md): a change read strictly, as a player would. No engine.

    python tools/cause0/strict.py        # review/scratch/cause0/strict.out: how many of the passing causes survive it

The study's lists (changes.py) were left as they were when stop rule 1 was read: every fault found makes a cause pass too often, never too seldom.
"""
from __future__ import annotations

import json
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.cause0 import changes as CH  # noqa: E402
from tools.cause0 import common as C  # noqa: E402
from tools.cause0 import judge as J  # noqa: E402


def at_use(p0: chess.Board, u: chess.Move, t: dict, line: list[str]) -> chess.Board | None:
    if t["used"] is None:
        return None
    b = CH.after(p0, u)
    for w in line[:t["used"]]:
        b.push_uci(w)
    return b


def there_before(p0: chess.Board, u: chess.Move, r: chess.Move, s: int) -> bool:
    """Could the opponent already play *r* in the position before the move *u*, with the same hit on the same man on *s*?"""
    a, bp = CH.turned(p0, not p0.turn), CH.after(p0, u)
    if s == u.to_square or a.piece_at(s) != bp.piece_at(s) or not a.is_valid() or r not in a.legal_moves:
        return False
    was = a.attackers_mask(a.turn, s) & ~chess.BB_SQUARES[r.from_square]
    return bool(CH.after(a, r).attackers_mask(a.turn, s) & ~was)


def fault(t: dict, p0: chess.Board, u: chess.Move, line: list[str], use: bool = True) -> str | None:
    """Why the change does not hold when read strictly, or None. *use*: also what the reply does with it."""
    c, k, bp = p0.turn, t["kind"], CH.after(p0, u)
    if k == "guard":
        if bp.attacks_mask(u.to_square) & chess.BB_SQUARES[t["s"]]:
            return "the moved man still guards it"
        b = at_use(p0, u, t, line) if use else None
        if b is not None and CH.least(b, c, t["s"])[0] >= t["was"][0]:
            return "guarded again when it is used"
    if k == "hole" and t.get("by") == chess.PAWN:
        d = 1 if c else -1
        for p in chess.scan_forward(bp.pieces_mask(chess.PAWN, c)):
            if abs(chess.square_file(p) - chess.square_file(t["s"])) == 1 and (chess.square_rank(t["s"]) - chess.square_rank(p)) * d >= 1:
                return "a pawn behind its own man can still cover it"
    if k == "own_break" and CH.turned(bp, c).is_legal(chess.Move(t["p"], t["t"])):
        return "the push is still legal"
    if k == "outpost":
        return "nothing of his guarded it before"
    if k == "tempo" and chess.Move.from_uci(line[0]).to_square == u.to_square:
        return "the reply takes the man that moved"
    if k == "tempo" and use:
        if there_before(p0, u, chess.Move.from_uci(line[0]), t["s"]):
            return "the hit was there before his move"
        r1 = chess.Move.from_uci(line[0])
        a = CH.after(bp, r1)
        if a.is_capture(chess.Move.from_uci(t["answer"])):
            return "answered by a capture, so no move is lost"
    if k == "shut_in" and t["z"] == u.to_square and t["now"] > 1:
        return "the moved man still has safe squares"
    return None


def main() -> int:
    ch = json.load(open(C.DATA / "chosen.json"))
    rs = [r for r in C.rows(C.DATA / "facts.jsonl") if r["set"] == "main"]
    n, why, left, his = 0, Counter(), 0, 0
    listed, bad = Counter(), Counter()
    rows = []
    for r in rs:
        p0, u, line = chess.Board(r["fen"]), chess.Move.from_uci(r["played"]), r["f"]["line"]
        for t in r["f"].get("atoms", []):
            if t["used"] is not None:
                listed[t["kind"]] += 1
                bad[t["kind"]] += fault(t, p0, u, line) is not None
        ps = J.passing(r, J.gap(r, {r["id"]: r}), ch["c"], ch["d"])
        if not ps:
            continue
        n += 1
        fs = [fault(s["t"], p0, u, line) for s in ps]
        if None in fs:
            left += 1
            his += r["corpus"] == "his"
        else:
            why[fs[0]] += 1
        rows.append(f"    {r['id']} {r['key']} {r['ply']} {J.name(ps[0]['t'])}: {fs[0] or 'holds'}")
    both = Counter()
    for r in rs:
        p0, u, line = chess.Board(r["fen"]), chess.Move.from_uci(r["played"]), r["f"]["line"]
        for s in J.passing(r, J.gap(r, {r["id"]: r}), ch["c"], ch["d"])[:1]:
            if s["t"]["kind"] == "tempo":
                x = chess.Move.from_uci(line[0])
                both["passing tempo"] += 1
                b = there_before(p0, u, x, s["t"]["s"])
                a = CH.after(p0, chess.Move.from_uci(r["best"]))
                w = x in a.legal_moves and a.piece_at(s["t"]["s"]) == CH.after(p0, u).piece_at(s["t"]["s"]) and CH.after(a, x).is_attacked_by(not p0.turn, s["t"]["s"])
                both["the hit there before his move"] += b
                both["and still there after the better move"] += b and w
    out = [f"CAUSE-0, the passing causes read strictly: {left} of {n} hold ({his} his); {C.rate(left, len(rs))} of the 400 items", "  the others: " + "; ".join(f"{k} {v}" for k, v in why.most_common()),
           "  used changes with a fault, by kind: " + ", ".join(f"{k} {bad[k]}/{listed[k]}" for k in sorted(listed, key=lambda k: -listed[k])), "  " + "; ".join(f"{k} {v}" for k, v in both.items()), *rows]
    print("\n".join(out))
    (C.SCRATCH / "strict.out").write_text("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

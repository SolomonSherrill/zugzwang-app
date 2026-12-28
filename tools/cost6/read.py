"""COST-6 G (Z8): his ten items as text blocks, by the final rules. No engine: the sentences are the judged ones (judge.py, cells.py fill).

    python tools/cost6/read.py [CELL...]      # the six M5 items set aside before round 1; then four from the cells named, their set-aside items first
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ["COST6_NEAR"] = "1"

import chess  # noqa: E402

from tools.cost5 import marks as M5  # noqa: E402
from tools.cost6 import cells as F  # noqa: E402
from tools.cost6 import common as C  # noqa: E402
from tools.cost6.control import _num, one_per_game, said  # noqa: E402

WHERE = {"M": "after today's card", "L": "the good-and-bad line under it"}


def block(n: int, fen: str, uci: str, label: str, line: str, today: str | None, sentence: str, what: str) -> str:
    b = chess.Board(fen)
    return "\n".join([f"**{n}.** {(C.SCRATCH / 'read_link.txt').read_text().strip()}{fen.replace(' ', '_')}",
                      f"- the move: {_num(b, chess.Move.from_uci(uci))} ({label}, {'White' if b.turn else 'Black'} to move)",
                      f"- the stored line after it: {line}", f"- today's card: {today or '(none)'}", f"- the new sentence ({what}): **{sentence}**", ""])


def main() -> int:
    cells = sys.argv[1:]
    now = {(x["key"], x["ply"]): x for w in ("his.B", "oct") for x in said(w)}
    n, used = 0, []
    aside = list(C.rows(C.DATA / "marks.read.jsonl"))
    for x in aside:
        y = now.get((x["key"], x["ply"]))
        if y is None:
            print(f"(set aside, now silent: {x['key']} ply {x['ply']}: {x['r']['sentence']})", file=sys.stderr)
            continue
        n += 1
        b = chess.Board(y["fen"])
        b.push_uci(y["uci"])
        changed = "" if y["r"]["sentence"] == x["r"]["sentence"] else " (reworded since it was set aside)"
        print(block(n, y["fen"], y["uci"], y["label"], M5.sans(b.fen(), y["after"], 8), y["today"], y["r"]["sentence"], "the move's cost, every build"))
        used.append(f"{n} {y['key']} ply {y['ply']} M5 {y['r']['named']}{changed}")
    mine = C.SCRATCH / "read.set.txt"                        # an earlier run of this tool does not use an item up
    text = mine.read_text() if mine.exists() else ""
    mine.unlink(missing_ok=True)
    gone = C.seen()
    print(f"({len(C.pairs_in(text))} items in the set file before)", file=sys.stderr)
    rows = {(x["key"], x["ply"]): x for x in C.rows(F.SAID)}
    per = 4 // len(cells) if cells else 0
    for c in cells:
        first = [rows[(x["key"], x["ply"])] for x in C.rows(C.DATA / f"marks.read.{c}.jsonl") if (x["key"], x["ply"]) in rows]
        rest = sorted((x for x in rows.values() if c in x["cells"] and (x["key"], x["ply"]) not in gone), key=lambda x: (x["source"] != "his", F.order(x)))
        for x in one_per_game([x for x in first + rest if F.text(x, c)], per):
            n += 1
            it = x["it"]
            role = it["lines"].get("punish") or next(iter(it["lines"].values()))
            b, ucis = chess.Board(role["root"]), list(role["ucis"])
            if ucis and ucis[0] == it["uci"] and role["root"] == it["fen"]:
                b.push_uci(ucis.pop(0))
            print(block(n, it["fen"], it["uci"], it["label"], M5.sans(b.fen(), ucis, 8), it.get("today"), F.text(x, c), WHERE[c[0]] + ", dev builds"))
            used.append(f"{n} {x['key']} ply {x['ply']} {c}")
    (C.SCRATCH / "read.set.txt").write_text(f"# COST-6 G: his read's items (n, platform game id, ply), {C.now()}\n" + "\n".join(used) + "\n")
    print("\n".join(used), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

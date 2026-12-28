"""COST-6 B (Z3): the move-type control. COST-5's sentence against the obvious one, made from the stored line alone. No engine.

    python tools/cost6/control.py sample NAME [N]     # the items and the dossiers: .work/xp/COST-6/marks/NAME.bK.md
    python tools/cost6/control.py third NAME          # the items the two markers split on
    python tools/cost6/control.py tally NAME          # review/scratch/cost6/NAME.out (printed)

NAME "control": fresh Lichess, 60, 15 or more per stratum where there are as many; "control_his": his 54 half-B sentences, seen before, reported apart;
"control_new": the sentences of COST-6 D's kinds. A marker's line: n, sentence 1 true|partly|false, its real reason yes|no, the same two for sentence 2, which gives the
real reason better 1|2, which is more worth saying 1|2, a note.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost5 import marks as M5  # noqa: E402
from tools.cost6 import common as C  # noqa: E402

BATCH = 20
FLOOR = 15
STRATA = ("capture", "check", "quiet")


def boards(x: dict) -> tuple[chess.Board, chess.Move, chess.Board, chess.Move]:
    b0 = chess.Board(x["fen"])
    u = chess.Move.from_uci(x["uci"])
    b1 = b0.copy()
    b1.push(u)
    return b0, u, b1, chess.Move.from_uci(x["after"][0])


def stratum(x: dict) -> str:
    """The punishment's move type: a capture, else a check, else a quiet move."""
    _b0, _u, b1, r = boards(x)
    return "capture" if b1.is_capture(r) else "check" if b1.gives_check(r) else "quiet"


def _num(b: chess.Board, m: chess.Move) -> str:
    return (f"{b.fullmove_number}. " if b.turn else f"{b.fullmove_number}... ") + b.san(m)


def _taken(b: chess.Board, m: chess.Move) -> str:
    return "pawn" if b.is_en_passant(m) else chess.piece_name(b.piece_type_at(m.to_square))


def control_sentence(x: dict) -> str:
    b0, u, b1, r = boards(x)
    lead = f"{_num(b0, u)} allows {_num(b1, r)}"
    if b1.is_capture(r):
        return f"{lead}, which takes your {_taken(b1, r)}."
    if x["score_after"][1] is not None:
        return f"{lead}, with mate to follow."
    b = b1.copy()
    for i, uci in enumerate(x["after"]):
        m = chess.Move.from_uci(uci)
        if m not in b.legal_moves:
            break
        if i and i % 2 == 0 and b.is_capture(m):
            return f"{lead}, and then {_num(b, m)} takes your {_taken(b, m)}."
        b.push(m)
    return f"{lead}."


def first_is_m5(x: dict) -> bool:
    return int(C.sha(f"cost6-side:{x['key']}:{x['ply']}"), 16) % 2 == 0


def order(x: dict) -> str:
    return C.sha(f"cost6-item:{x['key']}:{x['ply']}")


def one_per_game(pool: list[dict], n: int, first: list[dict] = ()) -> list[dict]:
    out, games = list(first), {x["key"] for x in first}
    for x in pool:
        if len(out) >= n:
            break
        if x["key"] not in games:
            out.append(x)
            games.add(x["key"])
    return out


def said(which: str) -> list[dict]:
    return sorted((x for x in C.rows(C.DATA / f"{which}.items.jsonl") if x["r"].get("sentence")), key=order)


def sample(name: str, n: int) -> list[dict]:
    if name == "control_his":
        return sorted((x for x in C.rows(C.C5.DATA / "itemsB.jsonl") if x["source"] == "his" and x["set"] == "M5" and x["r"].get("sentence")), key=order)
    gone = C.seen(True)
    pool = [x for x in said("oct.cost5" if name == "control" else "oct") if (x["key"], x["ply"]) not in gone]
    if name == "control_new":
        from zugzwang.core.cost import allowed as A
        pool = [x for x in pool if x["r"]["named"] in A.NEW_KINDS]
    print(f"{name}: {len(pool)} fresh sentences, by the punishment {dict(Counter(stratum(x) for x in pool))}")
    base = []
    for s in STRATA:
        base = one_per_game([x for x in pool if stratum(x) == s], len(base) + min(FLOOR, sum(stratum(x) == s for x in pool)), base)
    return sorted(one_per_game(pool, n, base), key=order)


def block(n: int, x: dict) -> str:
    head = M5.block(n, x).split("Today's card:")[0]
    a, b = x["r"]["sentence"], control_sentence(x)
    if not first_is_m5(x):
        a, b = b, a
    return head + f'Sentence 1: "{a}"\n\nSentence 2: "{b}"\n'


def answers(name: str, m: int) -> dict[int, list[str]]:
    out = {}
    for p in sorted(C.MARKS.glob(f"{name}.b*.m{m}.tsv")):
        for ln in p.read_text().splitlines():
            v = [q.strip() for q in ln.split("\t")]
            if len(v) >= 7 and v[0].isdigit():
                out[int(v[0])] = [q.lower() for q in v[1:7]] + [v[7] if len(v) > 7 else ""]
    return out


def mine(x: dict, v: list[str]) -> dict:
    """One marker's answers, turned from "1" and "2" to M5 and the control."""
    a, b = (v[0], v[1]), (v[2], v[3])
    m5 = "1" if first_is_m5(x) else "2"
    if m5 == "2":
        a, b = b, a
    return {"m5_true": a[0] == "true", "m5_real": a[1] == "yes", "c_true": b[0] == "true", "c_real": b[1] == "yes",
            "reason": v[4] == m5, "worth": v[5] == m5}


KEYS = ("m5_true", "m5_real", "c_true", "c_real", "reason", "worth")


def rate(k: int, n: int) -> str:
    return "none" if not n else "{}/{} = {:.3f} [{:.3f}, {:.3f}]".format(k, n, k / n, *C.wilson(k, n))


def tally(name: str) -> None:
    xs = list(C.rows(C.DATA / f"marks.{name}.jsonl"))
    a, b, c = (answers(name, m) for m in (1, 2, 3))
    rs = []
    for n, x in enumerate(xs, 1):
        if n not in a or n not in b:
            print(f"  item {n}: an answer is missing")
            continue
        v = [mine(x, a[n]), mine(x, b[n])]
        if v[0] != v[1]:
            if n not in c:
                print(f"  item {n}: split, no third answer")
                continue
            v.append(mine(x, c[n]))
        rs.append((n, x, {k: sum(q[k] for q in v) * 2 > len(v) for k in KEYS}, [w for w in (a.get(n), b.get(n), c.get(n)) if w]))
    print(f"COST-6 B, {name}: {len(rs)} of {len(xs)} items, {sum(len(r[3]) == 3 for r in rs)} with a third marker, {C.now()}")
    ok = True
    for lab in ("all", *STRATA):
        sub = [r for r in rs if lab == "all" or stratum(r[1]) == lab]
        print(f"  {lab}: {len(sub)}")
        for k, w in (("m5_true", "M5 true"), ("m5_real", "M5 the real reason"), ("c_true", "the control true"), ("c_real", "the control the real reason"),
                     ("reason", "M5 chosen, the real reason"), ("worth", "M5 chosen, worth saying")):
            j = sum(r[2][k] for r in sub)
            print(f"    {w:28} {rate(j, len(sub))}")
            if k in ("reason", "worth") and sub:
                lo, hi = C.wilson(j, len(sub))
                ok = ok and (lo > 0.5 if lab == "all" else hi >= 0.5)
    print(f"  Z3's rule (both choices clear of a tie overall, no stratum clearly worse): {'PASSED' if ok and len(rs) == len(xs) else 'NOT PASSED'}")
    print("  the control chosen on either question, or M5 not true:")
    for n, x, r, v in rs:
        if not r["reason"] or not r["worth"] or not r["m5_true"]:
            print(f"    {n} {x['key']} ply {x['ply']} ({stratum(x)}): M5 {'true' if r['m5_true'] else 'NOT TRUE'}, chosen {r['reason']}/{r['worth']}: {x['r']['sentence']} | {control_sentence(x)}")
            for w in v:
                print(f"        {w[6]}")


def main() -> int:
    cmd, name = sys.argv[1], sys.argv[2]
    C.MARKS.mkdir(parents=True, exist_ok=True)
    if cmd == "sample":
        xs = sample(name, int(sys.argv[3]) if len(sys.argv) > 3 else 60)
        with open(C.DATA / f"marks.{name}.jsonl", "w") as f:
            f.writelines(json.dumps(x) + "\n" for x in xs)
        (C.SCRATCH / f"{name}.set.txt").write_text(f"# COST-6 B, {name} (n, platform game id, ply, the punishment)\n"
                                                   + "\n".join(f"{i} {x['key']} ply {x['ply']} {stratum(x)}" for i, x in enumerate(xs, 1)) + "\n")
        for i in range(0, len(xs), BATCH):
            (C.MARKS / f"{name}.b{i // BATCH + 1}.md").write_text("\n".join(block(i + j + 1, x) for j, x in enumerate(xs[i:i + BATCH])))
        print(f"{name}: {len(xs)} items from {len({x['key'] for x in xs})} games, {dict(Counter(stratum(x) for x in xs))}, {C.now()}")
    elif cmd == "third":
        xs, a, b = list(C.rows(C.DATA / f"marks.{name}.jsonl")), answers(name, 1), answers(name, 2)
        sp = [n for n, x in enumerate(xs, 1) if n in a and n in b and mine(x, a[n]) != mine(x, b[n])]
        (C.MARKS / f"{name}.third.md").write_text("\n".join(block(n, xs[n - 1]) for n in sp))
        print(f"{name}: {len(sp)} split: {sp}; missing {[n for n in range(1, len(xs) + 1) if n not in a or n not in b]}")
    else:
        tally(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

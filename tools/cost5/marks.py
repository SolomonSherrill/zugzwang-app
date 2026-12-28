"""COST-5 D: the markers' sets, dossiers and tallies (EXPLANATIONS.md "COST-5", X9 and X11). No engine.

    python tools/cost5/marks.py choose                 # half A's candidates at the loosest rules, each with the settings that let it in
    python tools/cost5/marks.py readset                # his read's 20 set aside, before round 1
    python tools/cost5/marks.py sample ROUND [N]        # a fresh round from half B: review/scratch/cost5/marks.rROUND.set.txt
    python tools/cost5/marks.py dossier ROUND           # .work/xp/COST-5/marks/rROUND.b1.md, … (20 items each)
    python tools/cost5/marks.py third ROUND             # the items the two markers split on
    python tools/cost5/marks.py tally ROUND             # the majority, the bars, the notes

A marker's line: n<TAB>true|partly|false<TAB>real reason<TAB>on its move<TAB>nearest cause<TAB>note (calibrate.py).
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost5 import common as C  # noqa: E402
from tools.cost5.calibrate import MARKS, read, true_of  # noqa: E402

BATCH = 20
READ_SET = C.SCRATCH / "read.set.txt"


def set_path(rnd: str):
    return C.SCRATCH / f"marks.r{rnd}.set.txt"


def _judged(half: str, source: str = "his", st: str = "M5", margin=None, best_too=None, later=None) -> list[dict]:
    """The said items of a half under the rules as they stand (or the settings given), every search from the cache."""
    from tools.cost5 import engine as E
    from zugzwang.core.cost import allowed as A
    keep = (A.MARGIN, A.BEST_TOO, A.LATER)
    if margin is not None:
        A.MARGIN, A.BEST_TOO, A.LATER = margin, best_too, later
    E.load_cache()
    out = []
    try:
        for x in C.rows(C.POP):
            if x.get("in") and "AB"[x["half"]] == half and x["source"] == source and x["set"] == st:
                r = A.judge(x, E.search)
                if r.get("sentence"):
                    out.append({**x, "r": r})
    finally:
        A.MARGIN, A.BEST_TOO, A.LATER = keep
    out.sort(key=lambda x: x["order"])
    return out


SETTINGS = [(m, b) for b in (True, False) for m in (0.0, 0.05, 0.10, 0.15, 0.20)]


def choose() -> list[dict]:
    """Every half-A sentence at the loosest setting (margin 0, r alone compared, the later-move form on), tagged with each setting
    (margin, "best too") under which it is said."""
    base = _judged("A", margin=0.0, best_too=False, later=True)
    said = {(x["key"], x["ply"]): [] for x in base}
    for m, b in SETTINGS:
        for x in _judged("A", margin=m, best_too=b, later=True):
            said[(x["key"], x["ply"])].append([m, b])
    for x in base:
        x["at"] = said[(x["key"], x["ply"])]
        x["later"] = bool(x["r"]["tactic"]["i"])
    return base


def score(s: dict | None) -> str:
    if s is None:
        return "?"
    if s.get("mate") is not None:
        return f"mate in {s['mate']}" if s["mate"] > 0 else f"mated in {-s['mate']}"
    return f"{s['cp'] / 100:+.2f}"


def sans(fen: str, ucis: list[str], n: int = 12) -> str:
    b, out = chess.Board(fen), []
    for u in ucis[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append((f"{b.fullmove_number}. " if b.turn else (f"{b.fullmove_number}... " if not out else "")) + b.san(m))
        b.push(m)
    return " ".join(out)


def neg(p: list) -> str:
    cp, mate = p
    return score({"cp": None if cp is None else cp, "mate": mate})


def block(n: int, x: dict) -> str:
    b0 = chess.Board(x["fen"])
    u = chess.Move.from_uci(x["uci"])
    b1 = b0.copy()
    b1.push(u)
    num = lambda b, m: (f"{b.fullmove_number}. " if b.turn else f"{b.fullmove_number}... ") + b.san(m)  # noqa: E731
    r = chess.Move.from_uci(x["after"][0])
    tr = x["r"]["tried"]
    out = [f"## Item {n}", "", f"He plays {'White' if b0.turn else 'Black'}. His move: {num(b0, u)} (labelled a {x['label']}; his score "
           f"{neg(x['score_before'])} before it, {neg(x['score_after'])} after it, in pawns).", "",
           f"The board before his move: {b0.fen()}", "", "```", str(b0), "```", "",
           f"The engine's best line after his move: {num(b0, u)}, then {sans(b1.fen(), x['after'])}", "",
           f"The engine's best line had he played its best move: {sans(b0.fen(), x['pv'])}", "",
           f"The reply {num(b1, r)}, tried by the engine (scores from the opponent's side):",
           f"- after his move: {score(tr['after']['r'])}"]
    ps = tr["pass"]
    if ps["r"] is None:
        out.append(f"- had he passed: the reply is not a legal move there (their best there scores {score(ps['best'])})")
    else:
        out.append(f"- had he passed: {score(ps['r'])}, with the line {sans(ps['fen'], ps['r']['pv'], 8)} (their best there scores {score(ps['best'])})")
    if tr["best"]:
        br = tr["best"]["r"]
        out.append("- after the engine's best move for him: " + ("not a legal move there" if br is None else
                   f"{score(br)}, with the line {sans(tr['best']['fen'], br['pv'], 8)}"))
    out += ["", f"Today's card: {x['today'] or '(no card)'}", "", f'The sentence to judge: "{x["r"]["sentence"]}"', ""]
    return "\n".join(out)


def write_set(rnd: str, xs: list[dict], head: str) -> None:
    set_path(rnd).write_text(f"# COST-5 D round {rnd}: {head} (n, platform game id, ply)\n"
                             + "\n".join(f"{i + 1} {x['key']} ply {x['ply']} M5" for i, x in enumerate(xs)) + "\n")


def keys_of(p) -> list[tuple[str, int]]:
    out = []
    if p.exists():
        for line in p.read_text().splitlines():
            m = re.match(r"^\d+ (\S+) ply (\d+)\b", line)
            if m:
                out.append((m.group(1), int(m.group(2))))
    return out


def items_path(rnd: str):
    return C.DATA / f"marks.r{rnd}.jsonl"


def save(rnd: str, xs: list[dict]) -> None:
    with open(items_path(rnd), "w") as f:
        for x in xs:
            f.write(json.dumps(x) + "\n")


def load(rnd: str) -> list[dict]:
    return list(C.rows(items_path(rnd)))


def seen() -> set[tuple[str, int]]:
    """Every item an earlier round, the read or a checker's answer names."""
    out = set()
    for p in list(C.SCRATCH.glob("marks.r*.set.txt")) + [READ_SET, C.SCRATCH / "checkers.set.txt"]:
        out |= set(keys_of(p))
    return out


def fresh(pool: list[dict], n: int, not_games: set[str] = frozenset()) -> list[dict]:
    """By the item order, one per game first; a game's second move only when the games are used up."""
    gone = seen()
    pool = [x for x in pool if (x["key"], x["ply"]) not in gone]
    out, games = [], set(not_games)
    for again in (False, True):
        for x in pool:
            if len(out) == n:
                break
            if x in out or (x["key"] in games and not again):
                continue
            out.append(x)
            games.add(x["key"])
    return sorted(out, key=lambda x: x["order"])


def ans(rnd: str, m: int) -> dict:
    out = {}
    for p in sorted(MARKS.glob(f"r{rnd}.b*.m{m}.tsv")):
        out.update(read(p))
    return out


def split(a: list[str], b: list[str]) -> bool:
    return (true_of(a), a[0], a[1]) != (true_of(b), b[0], b[1])


def result(votes: list[list[str]]) -> tuple[str, bool]:
    """X11: true only with both pattern answers yes; the majority of three; three different answers count as partly."""
    ts = ["true" if true_of(v) else ("partly" if v[0] == "true" else v[0]) for v in votes]
    t, k = Counter(ts).most_common(1)[0]
    if len(ts) == 3 and k < 2:
        t = "partly"
    ys = sum(v[1] == "yes" for v in votes)
    return t, ys * 2 > len(votes)


def results(rnd: str, xs: list[dict]) -> list[tuple[int, dict, str, bool, list]]:
    a, b, c = ans(rnd, 1), ans(rnd, 2), ans(rnd, 3)
    out = []
    for n, x in enumerate(xs, 1):
        if n not in a or n not in b:
            print(f"  item {n}: an answer is missing")
            continue
        v = [a[n], b[n]]
        if split(*v):
            if n not in c:
                print(f"  item {n}: split, no third answer")
                continue
            v.append(c[n])
        out.append((n, x, *result(v), v))
    return out


def rate(rs: list) -> str:
    k = len(rs)
    if not k:
        return "none"
    t, y = sum(r[2] == "true" for r in rs), sum(r[3] for r in rs)
    f = lambda v: "{}/{} = {:.3f} [{:.3f}, {:.3f}]".format(v, k, v / k, *C.wilson(v, k))  # noqa: E731
    return f"true {f(t)}; the real reason {f(y)}"


def tally(rnd: str) -> None:
    xs = load(rnd)
    rs = results(rnd, xs)
    print(f"COST-5 D, round {rnd}: {len(rs)} of {len(xs)} items marked, {sum(len(r[4]) == 3 for r in rs)} with a third marker, {C.now()}")
    print(f"  {rate(rs)}")
    if rnd.startswith("A"):
        for lab, sub in (("on the reply itself", [r for r in rs if not r[1]["later"]]), ("on a later move", [r for r in rs if r[1]["later"]])):
            print(f"  {lab}: {rate(sub)}")
            for m, b in SETTINGS:
                print(f"    margin {m:.2f}{', their best too' if b else ', the reply only':18}: {rate([r for r in sub if [m, b] in r[1]['at']])}")
        rs1 = [r for r in rs if not r[1]["later"]]
        for net in (1, 2, 3):
            print(f"  net {net}{' or more' if net == 3 else ''}: " + rate([r for r in rs1 if r[1]["r"]["net"] == net or (net == 3 and (r[1]["r"]["net"] or 9) > 3)]))
    else:
        t, y = sum(r[2] == "true" for r in rs), sum(r[3] for r in rs)
        print(f"  the bars (0.90 true, 0.80 the real reason): {'MET' if len(rs) == len(xs) and t / len(rs) >= .9 and y / len(rs) >= .8 else 'NOT MET'}")
    for lab, f in (("by change", lambda x: x["r"]["change"]["kind"]), ("by what is named", lambda x: x["r"]["named"])):
        print(f"  {lab}:")
        for g in sorted({f(r[1]) for r in rs}):
            print(f"    {g:14} {rate([r for r in rs if f(r[1]) == g])}")
    print("  not true, or not the real reason:")
    for n, x, t, y, v in rs:
        if t != "true" or not y:
            print(f"    {n} {x['key']} ply {x['ply']} {t}, the real reason {'yes' if y else 'no'}: {x['r']['sentence']}")
            for q in v:
                print(f"        {'/'.join(q[:4])}: {q[4]}")


def main() -> int:
    cmd, rnd = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "A1")
    MARKS.mkdir(parents=True, exist_ok=True)
    if cmd == "choose":
        xs = choose()
        save("A1", xs)
        write_set("A1", xs, "half A, every sentence at the loosest setting")
        print(f"half A: {len(xs)} sentences at the loosest setting, {sum(x['later'] for x in xs)} on a later move")
    elif cmd == "sample":
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 40
        pool = _judged("B")
        xs = fresh(pool, n)
        save(rnd, xs)
        write_set(rnd, xs, "half B, fresh")
        print(f"half B: {len(pool)} sentences, round {rnd}: {len(xs)} items from {len({x['key'] for x in xs})} games")
    elif cmd == "readset":
        # X11, X14: his read's 20, set aside before round 1, one per game, by the item order
        if READ_SET.exists():
            raise SystemExit(f"{READ_SET} is there already")
        xs = fresh(_judged("B"), 20)
        save("read", xs)
        READ_SET.write_text("# COST-5 F: his read's items, set aside from half B before round 1 (n, platform game id, ply)\n"
                            + "\n".join(f"{i + 1} {x['key']} ply {x['ply']} M5" for i, x in enumerate(xs)) + "\n")
        print(f"the read: {len(xs)} items from {len({x['key'] for x in xs})} games")
    elif cmd == "dossier":
        xs = load(rnd)
        for i in range(0, len(xs), BATCH):
            p = MARKS / f"r{rnd}.b{i // BATCH + 1}.md"
            p.write_text("\n".join(block(i + j + 1, x) for j, x in enumerate(xs[i:i + BATCH])))
            print(p)
    elif cmd == "third":
        xs, a, b = load(rnd), ans(rnd, 1), ans(rnd, 2)
        sp = [n for n in a if n in b and split(a[n], b[n])]
        p = MARKS / f"r{rnd}.third.md"
        p.write_text("\n".join(block(n, xs[n - 1]) for n in sorted(sp)))
        print(p, len(sp), sorted(sp))
    else:
        tally(rnd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""WHY-NOW C: the markers' round (EXPLANATIONS.md "WHY-NOW", W7). No engine.

    python tools/whynow/marks.py sample --round 1          # 60 said items, half B, one per game: review/scratch/whynow/marks.set.txt
    python tools/whynow/marks.py dossier --round 1         # review/scratch/whynow/marks/r1.b1.md, r1.b2.md (30 each)
    python tools/whynow/marks.py third --round 1           # the items where the two markers differ: r1.third.md
    python tools/whynow/marks.py tally --round 1           # the verdicts (2 of 3), the bar 0.90 true, "why it works now"

Each marker answers one line per item: "n<TAB>true|partly|false<TAB>yes|no<TAB>note", saved as review/scratch/whynow/marks/r<k>.m<j>.b<i>.tsv
(m3 for the third marker, one file over the split items).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.whynow import common as C  # noqa: E402

MARKS = C.SCRATCH / "marks"
N = 60
BATCH = 30
VERDICT_WORDS = {"illegal": "his move was not legal before their move (their move made it possible)",
                 "fails": "his move would have been a mistake or a blunder before their move",
                 "less": "his move would have won less (or been worse) before their move"}


def set_path(rnd: int) -> Path:
    return C.SCRATCH / ("marks.set.txt" if rnd == 1 else f"marks{rnd}.set.txt")


def drawn_games(upto: int) -> set[str]:
    out = set()
    for k in range(1, upto + 1):
        p = set_path(k)
        if p.exists():
            for line in p.read_text().splitlines():
                if line and not line.startswith("#"):
                    out.add(line.split(" ply ")[0].split(" ", 1)[1])
    return out


def load_items(rnd: int = 1) -> list[dict]:
    """Round 1 read items_r1.jsonl (B's rules), round 2 items_r2.jsonl (round 2's fixes, EXPLANATIONS.md "WHY-NOW C")."""
    return [json.loads(s) for s in open(C.DATA / f"items_r{rnd}.jsonl")]


def sample(rnd: int, items: list[dict] | None = None) -> list[dict]:
    """W7: said items of half B, by sha1 order, one per game, the first 60; a later round skips every game an earlier round drew."""
    items = items if items is not None else load_items(rnd)
    seen = drawn_games(rnd - 1)
    out, games = [], set()
    for it in sorted((x for x in items if x.get("sentence") and x["half"] == 1), key=lambda x: x["order"]):
        if it["key"] in games or it["key"] in seen:
            continue
        games.add(it["key"])
        out.append(it)
        if len(out) == N:
            break
    return out


def write_set(rnd: int, xs: list[dict]) -> None:
    lines = [f"# WHY-NOW C round {rnd}: the items marked (n, platform game id, ply, kind), W7's order"]
    lines += [f"{i + 1} {it['key']} ply {it['ply']} {it['kind']}" for i, it in enumerate(xs)]
    set_path(rnd).write_text("\n".join(lines) + "\n")


def read_set(rnd: int, items: list[dict]) -> list[dict]:
    by = {(it["key"], it["ply"], it["kind"]): it for it in items}
    out = []
    for line in set_path(rnd).read_text().splitlines():
        m = re.match(r"^(\d+) (\S+) ply (\d+) (\w)$", line)
        if m:
            out.append(by[(m.group(2), int(m.group(3)), m.group(4))])
    return out


def score(s: dict) -> str:
    if s["mate"] is not None:
        return f"mate in {s['mate']}" if s["mate"] > 0 else f"mated in {-s['mate']}"
    return f"{s['cp'] / 100:+.2f}"


def sans(fen: str, ucis: list[str], n: int = 10) -> str:
    import chess
    b = chess.Board(fen)
    out = []
    for u in ucis[:n]:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        num = f"{b.fullmove_number}. " if b.turn == chess.WHITE else (f"{b.fullmove_number}... " if not out else "")
        out.append(num + b.san(mv))
        b.push(mv)
    return " ".join(out)


def block(n: int, it: dict) -> str:
    import chess
    from tools.whynow.sentences import numbered
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    side = "White" if p_now.turn == chess.WHITE else "Black"
    out = [f"## Item {n}", ""]
    out.append(f"He plays {side}. Kind: " + ("his good move" if it["kind"] == "G" else "a chance he missed (their move before it was "
                                                                                          f"labelled {it['prev_label']})"))
    out += ["", f"Board before their move (they to move): {b0.fen()}", "", "```", str(b0), "```", "",
            f"Their move: {numbered(b0, u)}", "", f"Board after their move (he to move): {p_now.fen()}", "", "```", str(p_now), "```", ""]
    if it["kind"] == "G":
        out.append(f"His move: {numbered(p_now, m)} (labelled {it['label']})")
    else:
        played = chess.Move.from_uci(it["played"])
        out.append(f"The move he missed: {numbered(p_now, m)} (he played {numbered(p_now, played)}, labelled {it['label']})")
    out.append(f"The engine's stored line from here, that move first: {sans(it['fen'], it['line'])}")
    out += ["", "The test (Stockfish 18 at depth 14, run by the study; scores from his side, in pawns):"]
    if it["verdict"] == "illegal":
        out.append("- before their move (their move taken back, he to move): " + VERDICT_WORDS["illegal"] + ".")
    else:
        nb, nm, bb, bm = it["now"]["best"], it["now"]["m"], it["before"]["best"], it["before"]["m"]
        out.append(f"- now: the best move {sans(it['fen'], nb['pv'], 1)} scores {score(nb)}; that move scores {score(nm)}.")
        fb = it["before"]["fen"]
        out.append(f"- before their move (their move taken back, he to move; board {fb}): the best move {sans(fb, bb['pv'], 1)} scores "
                   f"{score(bb)}; that move scores {score(bm)}; the line after it there: {sans(fb, bm['pv'])}.")
        out.append(f"- the study's reading: {VERDICT_WORDS[it['verdict']]}.")
    out += ["", f"The sentence: \"{it['sentence']}\"", ""]
    return "\n".join(out)


def dossier(rnd: int, xs: list[dict], name: str, first: int = 1) -> Path:
    MARKS.mkdir(parents=True, exist_ok=True)
    p = MARKS / name
    p.write_text(f"# WHY-NOW markers, round {rnd}: {name}\n\n" + "\n".join(block(first + i, it) for i, it in enumerate(xs)))
    return p


def read_tsv(p: Path) -> dict[int, tuple[str, str, str]]:
    out = {}
    for line in p.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0].strip().isdigit():
            t, w = parts[1].strip().lower(), parts[2].strip().lower()
            if t in ("true", "partly", "false") and w in ("yes", "no"):
                out[int(parts[0])] = (t, w, parts[3].strip() if len(parts) > 3 else "")
    return out


def answers(rnd: int, j: int) -> dict[int, tuple[str, str, str]]:
    out = {}
    for p in sorted(MARKS.glob(f"r{rnd}.m{j}.b*.tsv")):
        out.update(read_tsv(p))
    return out


def splits(rnd: int) -> list[int]:
    a, b = answers(rnd, 1), answers(rnd, 2)
    return sorted(n for n in a if n in b and (a[n][0] != b[n][0] or a[n][1] != b[n][1]))


def majority(vals: list[str]) -> str:
    c = Counter(vals)
    v, k = c.most_common(1)[0]
    if k >= 2:
        return v
    return "partly"                 # three different answers count as partly (W7)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def tally(rnd: int, xs: list[dict]) -> None:
    a, b, c = answers(rnd, 1), answers(rnd, 2), answers(rnd, 3)
    rows = []
    for n, it in enumerate(xs, 1):
        if n not in a or n not in b:
            print(f"item {n}: an answer is missing")
            continue
        t = [a[n][0], b[n][0]]
        w = [a[n][1], b[n][1]]
        if t[0] != t[1] or w[0] != w[1]:
            if n not in c:
                print(f"item {n}: split, no third answer")
                continue
            t.append(c[n][0])
            w.append(c[n][1])
        rows.append((n, it, majority(t) if len(t) == 3 else t[0], majority(w) if len(w) == 3 else w[0], len(t) == 3))
    k = len(rows)
    nt = sum(1 for r in rows if r[2] == "true")
    np_ = sum(1 for r in rows if r[2] == "partly")
    nf = sum(1 for r in rows if r[2] == "false")
    ny = sum(1 for r in rows if r[3] == "yes")
    lo, hi = wilson(nt, k)
    wl, wh = wilson(ny, k)
    print(f"WHY-NOW C, round {rnd}: {k} items marked, {sum(1 for r in rows if r[4])} with a third marker")
    print(f"  true {nt}/{k} = {nt / k:.3f} [{lo:.3f}, {hi:.3f}]  partly {np_}  false {nf}  "
          f"{'MEETS' if k and nt / k >= 0.90 else 'BELOW'} the bar (0.90 true)")
    print(f"  why it works now: yes {ny}/{k} = {ny / k:.3f} [{wl:.3f}, {wh:.3f}]")
    for label, f in (("by kind", lambda it: it["kind"]), ("by change", lambda it: it["change"]["kind"]),
                     ("by verdict", lambda it: it["verdict"]), ("by tactic", lambda it: it["tactic"]["kind"])):
        print(f"  {label}:")
        groups = Counter(f(r[1]) for r in rows)
        for g in sorted(groups):
            rs = [r for r in rows if f(r[1]) == g]
            print(f"    {g:12} n {len(rs):3}  true {sum(1 for r in rs if r[2] == 'true'):3}  why-now yes "
                  f"{sum(1 for r in rs if r[3] == 'yes'):3}")
    print("  agreement of the two markers: true/partly/false "
          f"{sum(1 for n in a if n in b and a[n][0] == b[n][0])}/{len([n for n in a if n in b])}, why-now "
          f"{sum(1 for n in a if n in b and a[n][1] == b[n][1])}/{len([n for n in a if n in b])}")
    print("  items not true (n, game id, ply, kind, verdict, the notes):")
    for n, it, t, w, _ in rows:
        if t != "true" or w != "no":
            pass
        if t != "true":
            notes = " | ".join(x[n][2] for x in (a, b, c) if n in x and x[n][2])
            print(f"    {n} {it['key']} ply {it['ply']} {it['kind']} {t} / why-now {w}: {it['sentence']}  NOTES: {notes}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("sample", "dossier", "third", "tally"))
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args()
    items = load_items(a.round)
    if a.cmd == "sample":
        xs = sample(a.round, items)
        write_set(a.round, xs)
        print(f"round {a.round}: {len(xs)} items, " + ", ".join(f"{k} {v}" for k, v in Counter(x["kind"] for x in xs).items()))
        return 0
    xs = read_set(a.round, items)
    if a.cmd == "dossier":
        for i in range(0, len(xs), BATCH):
            print(dossier(a.round, xs[i:i + BATCH], f"r{a.round}.b{i // BATCH + 1}.md", first=i + 1))
    elif a.cmd == "third":
        sp = splits(a.round)
        MARKS.mkdir(parents=True, exist_ok=True)
        p = MARKS / f"r{a.round}.third.md"
        p.write_text(f"# WHY-NOW markers, round {a.round}: the third marker's items\n\n"
                     + "\n".join(block(n, xs[n - 1]) for n in sp))
        print(p, len(sp), "items:", sp)
    else:
        tally(a.round, xs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

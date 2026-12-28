"""CONCEPTS-0 D: his read of 20 quiet moves with a candidate claim (EXPLANATIONS.md "CONCEPTS-0", "His read"). No engine.

    .venv/bin/python tools/concepts0/read.py reserve        # before round 1: his half-B games kept from every marker (read.set.txt)
    .venv/bin/python tools/concepts0/read.py page           # .work/design/reads/CONCEPTS-0-read.html, the key apart in CONCEPTS-0-key.tsv

The reserve: his half-B M items with a candidate, one per game, by sha1("concepts0-read:" + key + ply). The page takes 20 of them that still have a candidate
under the final rules, by the same order, turning round the phases and taking a concept again only when the phase has no other.
The page is COST-4's (tools/cost4/read.py) with the concept's squares marked; checked headless by tools/concepts0/read_check.cjs.
"""
from __future__ import annotations

import html
import json
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/tools/", 1)[0])

import chess  # noqa: E402

from tools.concepts0 import common as C  # noqa: E402
from tools.concepts0 import detectors as D  # noqa: E402
from tools.concepts0.marks import PHASES, load  # noqa: E402
from tools.concepts0.reason import FILES, flat  # noqa: E402

READS = C.MAIN / ".work" / "design" / "reads"
QUESTION = ("Each card is a quiet move from one of your games where another quiet move was better. The claim names one thing the two moves differ on. Step through both "
            "lines on the board (arrow keys, Home and End; the squares the claim is about are framed). For each card: is this why the better move was better, and would you want the app to tell "
            "you this? Add a note where you like. The wording is a draft for this study, not the app's.")


def order(r: dict) -> str:
    return C.sha(f"concepts0-read:{r['key']}:{r['ply']}")


def cands() -> list[dict]:
    return sorted((r for r in load("his") if r["set"] == "M" and r["half"] == 1 and "concept" in r["r"]), key=order)


RESERVE = {"opening": 14, "middlegame": 10, "endgame": 8}      # more than 20: a later rule may only silence


def reserve() -> None:
    got, seen = [], set()
    per = Counter()
    for r in cands():
        if r["key"] not in seen and per[r["phase"]] < RESERVE[r["phase"]]:
            seen.add(r["key"])
            per[r["phase"]] += 1
            got.append(r)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "read.set.txt").write_text("".join(f"{i}\t{r['key']}\t{r['ply']}\t{r['phase']}\t{r['r']['concept']}\n" for i, r in enumerate(got, 1)))
    print(f"reserved {len(got)} of his games: {dict(per)}")


def pick(n: int = 20) -> list[dict]:
    keep = {line.split("\t")[1] for line in open(C.SCRATCH / "read.set.txt")}
    left = [r for r in cands() if r["key"] in keep]
    got, games, concepts = [], set(), Counter()
    k = 0
    while len(got) < n and left:
        ph = PHASES[k % 3]
        k += 1
        pool = [r for r in left if r["phase"] == ph and r["key"] not in games]
        if not pool:
            if not any(r["key"] not in games for r in left):
                break
            continue
        r = min(pool, key=lambda r: (concepts[r["r"]["concept"]], order(r)))
        got.append(r)
        games.add(r["key"])
        concepts[r["r"]["concept"]] += 1
    return sorted(got, key=order)


def steps(r: dict, line: list[str]) -> tuple[list[str], list[dict]]:
    b = chess.Board(r["fen"])
    c, side = r["r"]["concept"], r["r"]["side"] == "white"

    def sq():
        items = D.FUNCS[c](b, side)[1]
        if c == "majority":
            return []
        if c in FILES:
            return sorted(chess.square_name(chess.square(f, k)) for f in (flat(items)) for k in range(8))
        return sorted(chess.square_name(s) for s in flat(items))
    labels, st = [], [{"fen": b.board_fen(), "from": None, "to": None, "chk": None, "con": sq()}]
    for u in line:
        m = chess.Move.from_uci(u)
        labels.append(f"{b.fullmove_number}{'.' if b.turn else '...'} {b.san(m)}")
        b.push(m)
        st.append({"fen": b.board_fen(), "from": chess.square_name(m.from_square), "to": chess.square_name(m.to_square),
                   "chk": chess.square_name(b.king(b.turn)) if b.is_check() else None, "con": sq()})
    return labels, st


def page() -> None:
    got = pick()
    data, cards, key = {}, [], ["id\tgame\tply\tphase\tconcept\tlead\tpoints lost\tshare\tclaim"]
    for i, r in enumerate(got, 1):
        la, sa = steps(r, r["a"])
        lb, sb = steps(r, r["b"])
        data[str(i)] = {"flip": r["side"] == "black", "named": [la[0], lb[0]], "lines": [
            {"name": f"The better move: {la[0]}", "sub": "the engine's best line from the position before your move", "labels": la, "steps": sa},
            {"name": f"Your move: {lb[0]}", "sub": "your move, then the engine's best line for both sides", "labels": lb, "steps": sb}]}
        c = r["r"]
        s = c["side"].capitalize()
        opts = "".join(f'<div class="qrow"><span class="ql">{q}</span>' + "".join(f'<label class="opt"><input type="radio" name="{k}{i}" data-q="{k}" value="{v}">{v}</label>' for v in vs) + "</div>"
                       for k, q, vs in (("t", "Is this why the better move was better?", ("yes", "partly", "no")), ("b", "Would you want the app to tell you this?", ("yes", "no"))))
        cards.append(f'<section class="card" data-id="{i}"><header><span class="num">{i}</span><span class="mv">You played {html.escape(lb[0])}; {html.escape(la[0])} was better</span>'
                     f'<span class="meta">{r["phase"]}, you had {s if s.lower() == r["side"] else ("White" if r["side"] == "white" else "Black")}</span></header>'
                     f'<div class="box new"><div class="bl">The claim</div><div class="bt">{html.escape(c["claim"])}</div><div class="bl2">At the end of the better line, {s}: {html.escape(str(c["first"][1]))}. '
                     f'At the end of yours: {html.escape(str(c["second"][1]))}.</div></div>'
                     '<div class="stp"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap"><div class="bd" tabindex="0" aria-label="board"></div><div class="side"><div class="nav">'
                     '<button type="button" data-k="s" aria-label="start">&#8676;</button><button type="button" data-k="b" aria-label="back">&#8592;</button><button type="button" data-k="f" aria-label="forward">&#8594;</button>'
                     '<button type="button" data-k="e" aria-label="end">&#8677;</button><span class="pos"></span></div><div class="mvs"></div></div></div></div>'
                     f'<div class="qs">{opts}<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>')
        key.append(f"{i}\t{r['key']}\t{r['ply']}\t{r['phase']}\t{c['concept']}\t{c['lead']}\t{r['y']:.3f}\t{c['share']}\t{c['claim']}")
    out = ((C.ROOT / "tools" / "concepts0" / "read_page.html").read_text().replace("{CARDS}", "".join(cards)).replace("{N}", str(len(got))).replace("{QUESTION}", html.escape(QUESTION))
           .replace("{STORE}", "concepts0-read-v1").replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    READS.mkdir(parents=True, exist_ok=True)
    (READS / "CONCEPTS-0-read.html").write_text(out)
    (READS / "CONCEPTS-0-key.tsv").write_text("\n".join(key) + "\n")
    (C.SCRATCH / "read.key.tsv").write_text("\n".join(key) + "\n")
    print(f"the page: {len(got)} moves; phases {dict(Counter(r['phase'] for r in got))}; concepts {dict(Counter(r['r']['concept'] for r in got))}")


if __name__ == "__main__":
    if sys.argv[1] == "reserve":
        reserve()
    else:
        page()

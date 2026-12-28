"""COST-5 F: his read, 20 middlegame mistakes (EXPLANATIONS.md "COST-5", X14). No engine.

    python tools/cost5/read.py > review/scratch/cost5/read.out
    # writes .work/design/reads/COST-5-read.html, its key apart (COST-5-read.key.txt), and review/reads/COST-5-read.md

The 20: half B, set aside before round 1 (`marks.py readset`, read.set.txt), one per game; no marker or checker saw them. Each with its
sentence under the rules as they stand; one the rules no longer say stops the run. Each card: a board stepping through his move, the
punishment and the stored best line, the marks as the app draws them on the board after his move, and today's card beside the new one.
His answers: ok / partly / wrong, worth showing yes / no, a note, kept across a reload; "Copy my answers". Bars: 18 of 20 ok, 15 of 20
worth showing. Checked headless in Chromium and WebKit by tools/cost5/read_check.cjs. The page's parts are COST-2's and WHY-NOW-2's.
"""
from __future__ import annotations

import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost1 import cards as CA1  # noqa: E402
from tools.cost2 import read as RD2  # noqa: E402
from tools.cost5 import common as C  # noqa: E402
from tools.cost5 import engine as E  # noqa: E402
from tools.cost5 import marks as MK  # noqa: E402
from tools.whynow import read as RD1  # noqa: E402
from tools.whynow2 import read as RD3  # noqa: E402

STORE = "cost5-read-v1"
QUESTION = ("Each card is a middlegame mistake from one of your games. Today's card says nothing about why, or too little. The new sentence "
            "says what your move changed and what that allowed at once: the reply was tried again as if you had passed, and after the "
            "engine's best move, and the sentence is said only where the reply does not work there. The board steps through your move and the "
            "engine's best line after it, and on the second tab the line you missed; on the board after your move it draws what the app "
            "draws: the pieces the tactic hits (red), the square that changed (yellow), a check (dashed yellow). For each card: is the "
            "sentence true (ok, partly, wrong), and is it worth showing (yes, no)? Add a note where you like.")


def app_marks(it: dict) -> dict:
    """costModel.ts's costMarks: the checks (dashed yellow), the tactic's pieces (red), the changed square (yellow)."""
    m = it["r"]["marks"]
    n = len(m["check"])
    return {"arrows": [[a, b, RD3.YELLOW, n > 1, True] for a, b in m["check"]],
            "squares": [[s, RD3.RED] for s in m["red"]] + ([[m["yellow"], RD3.YELLOW]] if m["yellow"] else []),
            "legend": (["check"] if m["check"] else []) + (["attacked squares"] if m["red"] else []) + (["what changed"] if m["yellow"] else [])}


def card_data(it: dict) -> dict:
    labels, st = RD2.steps(it["fen"], [it["uci"], *it["after"]])
    st[1]["marks"] = app_marks(it)
    lines = [{"name": "Your move and the punishment", "sub": "your move, then the engine's best line for both sides; the card's marks on the "
              "board after your move", "labels": labels, "steps": st}]
    if it["pv"]:
        labels, st = RD2.steps(it["fen"], it["pv"])
        lines.append({"name": "The line you missed", "sub": "the engine's best line from the position before your move", "labels": labels, "steps": st})
    return {"flip": chess.Board(it["fen"]).turn == chess.BLACK, "lines": lines, "named": RD2.named_moves(it["r"]["sentence"])}


def new_card(it: dict) -> str:
    from zugzwang.core.cost import item as IT
    if IT.restates({"today": it["today"], "m5": it, "m5_said": it["r"]}):
        return it["r"]["sentence"]                             # as the app: in today's sentence's place
    return " ".join(x for x in (it["today"], it["r"]["sentence"]) if x)


def card_html(i: int, it: dict) -> str:
    esc = lambda t: html.escape(t or "", quote=True)  # noqa: E731
    radios = lambda q, vals: "".join(  # noqa: E731
        f'<label class="opt"><input type="radio" name="{q}-{i}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)
    url = RD1.link(it["key"])
    return f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{esc(CA1.move_label(it["fen"], it["uci"]))}</span><span class="meta">your middlegame {esc(it["label"])} ·
{f'<a href="{esc(url)}" target="_blank" rel="noopener">game</a>' if url else "a game played in the app"}, ply {it["ply"]}</span></header>
<div class="stp"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap">
<div class="bd" tabindex="0" aria-label="Board: click it, then use the arrow keys"></div><div class="side">
<div class="nav"><button type="button" data-k="s" aria-label="Start">|&lsaquo;</button><button type="button" data-k="b" aria-label="Back">&lsaquo;</button>
<button type="button" data-k="f" aria-label="Forward">&rsaquo;</button><button type="button" data-k="e" aria-label="End">&rsaquo;|</button><span class="pos"></span></div>
<div class="mvs"></div><div class="key">Click the board, then use &larr; &rarr;. A move with a purple border is one the sentence names.</div><div class="lgd"></div></div></div></div>
<div class="two"><div class="box"><div class="bl">Today's card</div><div class="bt">{esc(it["today"] or "(silent)")}</div></div>
<div class="box new"><div class="bl">With COST-5</div><div class="bt">{esc(new_card(it))}</div></div></div>
<div class="qs"><div class="qrow"><span class="ql">Is the new sentence true?</span>{radios("t", ("ok", "partly", "wrong"))}</div>
<div class="qrow"><span class="ql">Worth showing?</span>{radios("b", ("yes", "no"))}</div>
<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>'''


def swap(p: str, old: str, new: str) -> str:
    if old not in p:
        raise SystemExit(f"the page's part is not there: {old[:60]!r}")
    return p.replace(old, new)


def page(rows: list[tuple[int, dict]]) -> str:
    p = RD2.PAGE
    p = swap(p, "<title>COST-2: your read</title>", "<title>COST-5: your read</title>")
    p = swap(p, "<h1>Your read (COST-2)</h1>", "<h1>Your read (COST-5)</h1>")
    p = swap(p, "Your bars: 18 of 20 ok, 15 of 20 better. Nothing here is in the app.",
             "Your bars: 18 of 20 ok, 15 of 20 worth showing. The sentence is in the app's dev builds only; nothing here is in a packaged build.")
    p = swap(p, "COST-2 read v1 ({N} moves; id, true, better than today, note)", "COST-5 read v1 ({N} moves; id, true, worth showing, note)")
    p = swap(p, "+lines.join('\\n')+'\\nkey\\n'+KEY", "+lines.join('\\n')")
    p = swap(p, "const KEY={KEY};", "")
    p = swap(p, ".bl,.bl2{", RD3.CSS + ".bl,.bl2{")
    p = swap(p, "(function(){const D=__DATA__;", "(function(){const D=__DATA__;" + RD3.JS_DRAW)
    p = swap(p, "  mvs.innerHTML='';ln.labels.forEach(",
             "  bd.insertAdjacentHTML('beforeend',marksSvg(st,d.flip));const lg=card.querySelector('.lgd');"
             "lg.innerHTML=st.marks?st.marks.legend.map(n=>'<span><span class=\"sw '+(LG[n][1]==='sq'?'sq':'')+'\" style=\"background:'+LG[n][0]+'\"></span>'+n+'</span>').join(''):'';\n"
             "  mvs.innerHTML='';ln.labels.forEach(")
    data = {str(i): card_data(it) for i, it in rows}
    return (p.replace("{CARDS}", "".join(card_html(i, it) for i, it in rows)).replace("{N}", str(len(rows)))
            .replace("{QUESTION}", html.escape(QUESTION)).replace("{STORE}", STORE).replace("__DATA__", json.dumps(data, separators=(",", ":"))))


def main() -> int:
    from zugzwang.core.cost import allowed as A
    E.load_cache()
    items = MK.load("read")
    if MK.keys_of(MK.READ_SET) != [(x["key"], x["ply"]) for x in items]:
        raise SystemExit("the items are not read.set.txt's")
    for x in items:
        now = A.judge(x, E.search)
        if now.get("sentence") != x["r"]["sentence"]:
            raise SystemExit(f"{x['key']} ply {x['ply']}: the rules no longer say its sentence")
        x["r"] = now
    rows = [(i + 1, x) for i, x in enumerate(items)]
    d = C.MAIN / ".work" / "design" / "reads"
    d.mkdir(parents=True, exist_ok=True)
    (d / "COST-5-read.html").write_text(page(rows))
    (d / "COST-5-read.key.txt").write_text("\n".join(f"{i}\t{x['key']}\t{x['ply']}\t{x['r']['change']['kind']}\t{x['r']['named']}" for i, x in rows) + "\n")
    md = ["# COST-5: his read, 20 middlegame mistakes (2026-12-25)", "",
          "**For the owner.** " + QUESTION + " The page: ~/zugzwang/.work/design/reads/COST-5-read.html (\"Copy my answers\"). Your games, half B, "
          "none a marker or a checker saw. Bars: 18 of 20 ok, 15 of 20 worth showing.", "",
          "| # | your move | today's card | the new sentence | true | worth showing | note |", "|---|---|---|---|---|---|---|"]
    for i, x in rows:
        mv, url = CA1.move_label(x["fen"], x["uci"]), RD1.link(x["key"])
        md.append(f"| {i} | {f'[{mv}]({url})' if url else mv} (ply {x['ply']}, {x['label']}) | {x['today'] or '(silent)'} | {x['r']['sentence']} |  |  |  |")
    (C.ROOT / "review" / "reads" / "COST-5-read.md").write_text("\n".join(md) + "\n")
    print(f"COST-5 F, {C.now()}: his read, {len(rows)} moves from {len({x['key'] for x in items})} games (review/scratch/cost5/read.set.txt); "
          f"{sum(not x['today'] for x in items)} with no card today, {sum(bool(x['today']) for x in items)} with an under-explained one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

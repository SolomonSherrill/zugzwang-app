"""WHY-NOW E: his read of 20 sentences, each with boards that step through the moves (EXPLANATIONS.md "WHY-NOW", W9). No engine.
The run ends here.

    python tools/whynow/read.py > review/scratch/whynow/read.set.txt
    # writes .work/design/reads/WHY-NOW-read.html and review/reads/WHY-NOW-read.md

The 20: half B, games no marker item (rounds 1 and 2) came from, one per game, by W7's order, each with a sentence under the final rules
(round 2's, items_r2.jsonl). Each card: a board stepping from the position before their move through their move and his move along the
stored line ("Their move, then yours"), and a second "Had they not moved" (their move taken back, he to move: the same move and the fresh
line there, or "not legal there"); as .work/design/reads/gen_cost1_stepper.py: arrows and Home/End, the two moves the sentence names marked.
His answers: true (ok / partly / wrong), worth saying (yes / no), a note, kept in the browser across a reload; "Copy my answers". His bars:
18 of 20 ok, 15 of 20 worth saying. Checked headless in Chromium and WebKit by tools/cost2/read_check.cjs (the second question is "b").
"""
from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost2 import read as RD2  # noqa: E402
from tools.whynow import common as C  # noqa: E402
from tools.whynow import marks as MK  # noqa: E402
from tools.whynow.sentences import numbered  # noqa: E402

STORE = "whynow-read-v1"
N = 20
QUESTION = ("Each card is a move from one of your games (or the move you missed) with one sentence: what your opponent's last move "
            "changed that made the tactic work. The study played the same move in the position before their move (their move taken "
            "back, you to move); a sentence is said only where the move was illegal there, would have been a mistake there, or won less "
            "there, and the change could be named. Step through both boards. For each card: is the sentence true (ok, partly, wrong), "
            "and is it worth saying (yes, no)? Add a note where you like.")
KIND_WORDS = {"G": "your good move", "C": "a chance you missed"}


def kind_words(it: dict) -> str:
    return KIND_WORDS["G"] if it["kind"] == "G" else f"{KIND_WORDS['C']} (their move before it was a {it['prev_label']})"
VERDICT = {"illegal": "the move was not legal before their move", "fails": "before their move it would have been a mistake or a blunder",
           "less": "before their move it would have won less"}
_LINKS: dict = {}


def link(key: str) -> str:
    """The game's Link tag from the copy, else nothing (a game with no platform page)."""
    if not _LINKS:
        C.refuse_live(C.COPY)
        con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
        for ext, pgn in con.execute("SELECT external_id, pgn FROM games"):
            m = re.search(r'\[Link "([^"]+)"\]', pgn or "")
            if m and ext:
                _LINKS[str(ext)] = m.group(1)
        con.close()
    return _LINKS.get(key, "")


def draw(items: list[dict]) -> list[dict]:
    seen = MK.drawn_games(2)
    out, games = [], set()
    for it in sorted((x for x in items if x.get("sentence") and x["half"] == 1), key=lambda x: x["order"]):
        if it["key"] in games or it["key"] in seen:
            continue
        games.add(it["key"])
        out.append(it)
        if len(out) == N:
            break
    return out


def score(s: dict) -> str:
    return MK.score(s)


def card_data(it: dict) -> dict:
    b0 = chess.Board(it["prev_fen"])
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    lines = []
    labels, st = RD2.steps(it["prev_fen"], [it["prev_uci"], *it["line"]])
    mine = "your move" if it["kind"] == "G" else "the move you missed"
    lines.append({"name": "Their move, then yours", "sub": f"from the position before their move: their move, {mine}, then the "
                  "engine's stored line", "labels": labels, "steps": st})
    if it["verdict"] == "illegal":
        b = _null(it["prev_fen"])
        lines.append({"name": "Had they not moved", "sub": "their move taken back, you to move: your move was not legal here",
                      "labels": [], "steps": [{"fen": b.board_fen(), "from": None, "to": None, "chk": None}]})
    else:
        fb = it["before"]["fen"]
        labels2, st2 = RD2.steps(fb, it["before"]["m"]["pv"])
        lines.append({"name": "Had they not moved", "sub": "their move taken back, you to move: the same move, then the engine's line "
                      "there (depth 14)", "labels": labels2, "steps": st2})
    named = [numbered(b0, chess.Move.from_uci(it["prev_uci"])), numbered(p_now, m)]
    if it["verdict"] != "illegal":                      # the same move as written on the board before their move ("Rc3", not "Rxc3")
        named.append(numbered(chess.Board(it["before"]["fen"]), m))
    return {"flip": p_now.turn == chess.BLACK, "lines": lines, "named": named}


def _null(prev_fen: str) -> chess.Board:
    from tools.whynow.test import null_board
    return null_board(prev_fen)


def figures(it: dict) -> str:
    now = it.get("now")
    parts = []
    if now:
        parts.append(f"Now the move scores {score(now['m'])} for you (the engine's best: {score(now['best'])}).")
    if it["verdict"] == "illegal":
        parts.append("Before their move it was not legal.")
    else:
        parts.append(f"Before their move it scores {score(it['before']['m'])} (the best there: {score(it['before']['best'])}).")
    return " ".join(parts)


def test_text(it: dict) -> str:
    """The scores now and before; the study's reading where the scores do not already say it (illegal says itself)."""
    return figures(it) + ("" if it["verdict"] == "illegal" else f" The study's reading: {VERDICT[it['verdict']]}.")


def card_html(i: int, it: dict) -> str:
    esc = lambda t: html.escape(t or "", quote=True)  # noqa: E731
    radios = lambda q, vals: "".join(  # noqa: E731
        f'<label class="opt"><input type="radio" name="{q}-{i}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)
    p_now = chess.Board(it["fen"])
    mv = numbered(p_now, chess.Move.from_uci(it["uci"]))
    extra = ""
    if it["kind"] == "C":
        extra = f" · you played {esc(numbered(p_now, chess.Move.from_uci(it['played'])))} ({esc(it['label'])})"
    url = link(it["key"])
    return f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{esc(mv)}</span><span class="meta">{esc(kind_words(it))}{"" if it["kind"] == "C" else " (" + esc(it["label"]) + ")"}, {esc(it["phase"])}{extra} ·
{f'<a href="{esc(url)}" target="_blank" rel="noopener">game</a>' if url else "a game played in the app"}, ply {it["ply"]}</span></header>
<div class="stp"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap">
<div class="bd" tabindex="0" aria-label="Board: click it, then use the arrow keys"></div><div class="side">
<div class="nav"><button type="button" data-k="s" aria-label="Start">|&lsaquo;</button><button type="button" data-k="b" aria-label="Back">&lsaquo;</button>
<button type="button" data-k="f" aria-label="Forward">&rsaquo;</button><button type="button" data-k="e" aria-label="End">&rsaquo;|</button><span class="pos"></span></div>
<div class="mvs"></div><div class="key">Click the board, then use &larr; &rarr;. A move with a purple border is one the sentence names.</div></div></div></div>
<div class="box new"><div class="bl">The sentence</div><div class="bt">{esc(it["sentence"])}</div>
<div class="fig">{esc(test_text(it))}</div></div>
<div class="qs"><div class="qrow"><span class="ql">Is it true?</span>{radios("t", ("ok", "partly", "wrong"))}</div>
<div class="qrow"><span class="ql">Worth saying?</span>{radios("b", ("yes", "no"))}</div>
<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>'''


def main() -> int:
    items = MK.load_items(2)
    got = draw(items)
    rows = [(i + 1, it) for i, it in enumerate(got)]
    data = {str(i): card_data(it) for i, it in rows}
    key = "\n".join(f"{i}\t{it['key']}\t{it['ply']}\t{it['kind']}" for i, it in rows)
    page = RD2.PAGE
    page = page.replace("<title>COST-2: your read</title>", "<title>WHY-NOW: your read</title>")
    page = page.replace("<h1>Your read (COST-2)</h1>", "<h1>Your read (WHY-NOW)</h1>")
    page = page.replace("Your bars: 18 of 20 ok, 15 of 20 better.", "Your bars: 18 of 20 ok, 15 of 20 worth saying.")
    page = page.replace("COST-2 read v1 ({N} moves; id, true, better than today, note)", "WHY-NOW read v1 ({N} moves; id, true, worth saying, note)")
    page = page.replace("'start: before the move'", "'start: before their move'")
    page = page.replace(".bl,.bl2{", ".fig{color:var(--mut);font-size:12.5px;margin-top:6px}.bl,.bl2{")
    page = (page.replace("{CARDS}", "".join(card_html(i, it) for i, it in rows)).replace("{N}", str(len(rows)))
            .replace("{QUESTION}", html.escape(QUESTION)).replace("{KEY}", json.dumps(key)).replace("{STORE}", STORE)
            .replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    out = C.MAIN / ".work" / "design" / "reads" / "WHY-NOW-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    md = ["# WHY-NOW: his read, 20 sentences (2026-12-09)", "",
          "**For the owner; nothing here is in the app.** " + QUESTION + " The page, with boards that step through the moves and the "
          "answers kept across a reload: ~/zugzwang/.work/design/reads/WHY-NOW-read.html (\"Copy my answers\"). Your games, half B, none "
          "a marker saw. Your bars: 18 of 20 ok, 15 of 20 worth saying.", "",
          "| # | the move | kind | phase | the sentence | the test | true | worth saying | note |", "|---|---|---|---|---|---|---|---|---|"]
    for i, it in rows:
        p_now = chess.Board(it["fen"])
        mv = numbered(p_now, chess.Move.from_uci(it["uci"]))
        url = link(it["key"])
        md.append(f"| {i} | {f'[{mv}]({url})' if url else mv} (ply {it['ply']}) | {kind_words(it)} | {it['phase']} | "
                  f"{it['sentence']} | {test_text(it)} |  |  |  |")
    (C.ROOT / "review" / "reads").mkdir(parents=True, exist_ok=True)
    (C.ROOT / "review" / "reads" / "WHY-NOW-read.md").write_text("\n".join(md) + "\n")
    print("# WHY-NOW E (2026-12-09): his read, 20 sentences (half B, games no marker item of rounds 1 and 2 came from; one per game; "
          "order sha1(\"whynow-item:\" + game + \":\" + ply + \":\" + kind)); .work/design/reads/WHY-NOW-read.html, review/reads/WHY-NOW-read.md")
    for i, it in rows:
        print(f"{i} {it['key']} ply {it['ply']} {it['kind']} {it['phase']} {it['verdict']} {it['change']['kind']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

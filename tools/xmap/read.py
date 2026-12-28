"""EXPLAIN-MAP C (E13): his read: twenty silent moves of his from the top of the ranked list, half B, two from each of the top ten cells, one a
game, in sha1 order among the moves that lost at least their cell's mean. Each: its boards before and after, the move, the stored best
move and line (a stepper), the points lost; "would a sentence help here?" and "what would you want it to say?". No engine.

    python tools/xmap/read.py       # .work/design/reads/EXPLAIN-MAP-read.html, review/reads/EXPLAIN-MAP-read.md, review/scratch/xmap/c_read.set.txt
"""
from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.xmap import common as C  # noqa: E402
from tools.xmap.marks import san_line  # noqa: E402

CELLS, EACH, PLIES = 10, 2, 8
STORE = "explain-map-read-v1"
SYM = dict(zip("kqrbnp", "♚♛♜♝♞♟"))
QUESTION = ("In the app your testers have, the card beside these twenty moves of yours gives no explanation: only the move and its label (and, with the "
            "Maia model installed, how often players at your level find the best move). They come from the places where most of your points are lost while the card is silent (book moves left out). For each one: would a sentence help here (yes or "
            "no), and what would you want it to say? The first board is the position before your move, the second after it; below them, step through "
            "your move and the engine's stored line after it, and the engine's best move and its line. A point is a whole game: 0.25 lost is a "
            "quarter of a game. On ten of them your own dev app shows a trial cost line that testers do not see.")
FOLDED = " It is folded away under the move, so you can answer first and look after."


def legal(fen: str, ucis: list[str]) -> list[str]:
    b, out = chess.Board(fen), []
    for u in ucis[:PLIES]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(u)
        b.push(m)
    return out


def board(fen: str, flip: bool, move: str | None, label: str) -> str:
    b = chess.Board(fen)
    cells = []
    for row in range(8):
        for col in range(8):
            f, r = (7 - col, row) if flip else (col, 7 - row)
            s = chess.square(f, r)
            p = b.piece_at(s)
            hl = " hl" if move and chess.square_name(s) in (move[:2], move[2:4]) else ""
            pc = f'<span class="{"w" if p.color else "k"}">{SYM[p.symbol().lower()]}\ufe0e</span>' if p else ""
            cells.append(f'<div class="sq {"d" if (f + r) % 2 == 0 else "l"}{hl}">{pc}</div>')
    return f'<figure class="stp st2"><figcaption>{html.escape(label)}</figcaption><div class="bd sm" role="img" aria-label="{html.escape(label)}">{"".join(cells)}</div></figure>'


def pick() -> list[tuple[int, str, dict]]:
    cells = json.loads((C.SCRATCH / "b_map.json").read_text())["his moves"]["cells"]
    top = sorted((k for k, v in cells.items() if v["rank"]), key=lambda k: cells[k]["rank"])[:CELLS]
    base = defaultdict(list)
    for r in C.rows(C.BASELINE):
        k = " / ".join((r["label"], r["phase"], "tactical" if r["tactical"] else "quiet"))
        if r["corpus"] == "his" and r["whose"] == "his" and r["half"] == "B" and k in top:
            base[k].append(r)
    used, out = set(), []
    for k in top:
        mean = sum(r["loss"] or 0 for r in base[k]) / len(base[k])
        got = 0
        for r in sorted((r for r in base[k] if r["silent"] and (r["loss"] or 0) >= mean), key=lambda r: C.order("read", r["key"], r["ply"])):
            if r["key"] in used:
                continue
            used.add(r["key"])
            out.append((cells[k]["rank"], k, r))
            got += 1
            if got == EACH:
                break
    return out


def links(keys: set[str]) -> dict:
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro&immutable=1", uri=True)
    out = {}
    for ext, pgn in con.execute("SELECT external_id, pgn FROM games"):
        if str(ext) in keys and (m := re.search(r'\[Link "([^"]+)"\]', pgn or "")):
            out[str(ext)] = m.group(1)
    con.close()
    return out


def main() -> int:
    from tools.cost2 import read as RD2
    chosen = pick()
    chosen.sort(key=lambda x: C.order("read-page", x[2]["key"], x[2]["ply"]))      # the page does not show them by rank
    need = {(r["key"], r["ply"]) for _k, _c, r in chosen}
    said = {(r["key"], r["ply"]): r for r in C.rows(C.SAID) if r["corpus"] == "his" and (r["key"], r["ply"]) in need}
    url = links({k for k, _ in need})
    cards, data, keys, md, sets, ndev = [], {}, [], [], [], 0
    for i, (rank, cell, r) in enumerate(chosen, 1):
        m = said[(r["key"], r["ply"])]
        assert m["card"] is None and not m["effects"] and not m["compared"] and r["silent"], "not a silent move"
        flip = r["colour"] == "black"
        mine = legal(m["fen"], [m["played"], *m["after"]])
        best = legal(m["fen"], m["pv"] if m["pv"] and m["pv"][0] == m["best"] else [m["best"]] if m["best"] else [])
        la, sa = RD2.steps(m["fen"], mine)
        lb, sb = RD2.steps(m["fen"], best)
        b = chess.Board(m["fen"])
        b.push_uci(m["played"])
        data[str(i)] = {"flip": flip, "named": [la[0], *lb[:1]], "lines": [
            {"name": "Your move", "sub": "your move, then the engine's stored line after it", "labels": la, "steps": sa},
            {"name": "The best move", "sub": "the engine's stored best move and its line", "labels": lb, "steps": sb}]}
        ct = [t for t in (m["cost"].get("sentence"), m["cost"].get("line")) if t] if m["cost"] else []
        ndev += bool(ct)
        dev = f'<details class="dev"><summary>What your dev app shows here (a trial, not in the testers\' build)</summary>{"<br>".join(html.escape(t) for t in ct)}</details>\n' if ct else ""
        u = url.get(r["key"])
        where = f'<a href="{html.escape(u)}" target="_blank" rel="noopener">game</a>' if u else "a game played in the app"
        cards.append(f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span><span class="mv">{html.escape(la[0])}</span>
<span class="meta">{html.escape(r["label"])}, {r["phase"]} · it cost {r["loss"]:.2f} of a point · best {html.escape(lb[0] if lb else "?")} · {where}</span></header>
<div class="pair">{board(m["fen"], flip, None, "Before your move")}{board(b.fen(), flip, m["played"], "After " + la[0])}</div>
<div class="stp live"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap">
<div class="bd" tabindex="0" aria-label="Board: click it, then use the arrow keys"></div><div class="side">
<div class="nav"><button type="button" data-k="s" aria-label="Start">|&lsaquo;</button><button type="button" data-k="b" aria-label="Back">&lsaquo;</button>
<button type="button" data-k="f" aria-label="Forward">&rsaquo;</button><button type="button" data-k="e" aria-label="End">&rsaquo;|</button><span class="pos"></span></div>
<div class="mvs"></div><div class="key">Click the board, then use &larr; &rarr;.</div></div></div></div>
{dev}<div class="qs"><div class="qrow"><span class="ql">Would a sentence help here?</span><label class="opt"><input type="radio" name="t-{i}" value="yes" data-q="t"> yes</label>
<label class="opt"><input type="radio" name="t-{i}" value="no" data-q="t"> no</label></div>
<textarea class="note" rows="2" aria-label="What would you want it to say?" placeholder="What would you want it to say?"></textarea></div></section>''')
        keys.append(f"{i}\t{cell}\trank {rank}\t{r['key']}:{r['ply']}")
        sets.append(f"{i}\t{r['key']}\t{r['ply']}\t{cell}\t{rank}\t{r['loss']:.4f}")
        md.append(f"| {i} | {f'[{la[0]}]({u})' if u else la[0]} | {r['label']}, {r['phase']} | {san_line(m['fen'], best, 5)} | {r['loss']:.2f} | {rank} | {'yes' if ct else 'no'} |  |  |")
    swaps = [
        ("<title>COST-2: your read</title>", "<title>EXPLAIN-MAP: where the card says nothing</title>"),
        ("<h1>Your read (COST-2)</h1>", "<h1>Where the card says nothing (EXPLAIN-MAP)</h1>"),
        (" Your bars: 18 of 20 ok, 15 of 20 better.", FOLDED + " No bar and no pass or fail, and nothing waits for your answers: they are for choosing what later studies build."),
        (" Nothing here is in the app.", ""),
        ("COST-2 read v1 ({N} moves; id, true, better than today, note)", "EXPLAIN-MAP read v1 ({N} moves; id, would a sentence help, what it should say)"),
        ("x.id+'\\t'+(x.t||'-')+'\\t'+(x.b||'-')+'\\t'+clean(x.note)", "x.id+'\\t'+(x.t||'-')+'\\t'+clean(x.note)"),
        ("filter(x=>x.t&&x.b)", "filter(x=>x.t)"),
        ("const host=card.querySelector('.stp')", "const host=card.querySelector('.stp.live')"),
        (".bl,.bl2{", ".dev{margin:10px 0;font-size:13px;color:var(--mut)}.dev summary{cursor:pointer}.pair{display:flex;flex-wrap:wrap;gap:14px;margin:4px 0 14px}.st2{margin:0}.st2 figcaption{color:var(--mut);font-size:12px;margin-bottom:4px}"
         ".stp .bd.sm{width:256px;height:256px}.stp .bd.sm .sq{font-size:26px}.bl,.bl2{")]
    page = RD2.PAGE
    for a, b_ in swaps:
        assert page.count(a) == 1 or a == ".bl,.bl2{", (a, page.count(a))
        page = page.replace(a, b_, 1)
    page = (page.replace("{CARDS}", "".join(cards)).replace("{N}", str(len(cards))).replace("{QUESTION}", html.escape(QUESTION))
            .replace("{KEY}", json.dumps("\n".join(keys))).replace("{STORE}", STORE).replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    out = C.MAIN / ".work" / "design" / "reads" / "EXPLAIN-MAP-read.html"
    out.write_text(page)
    (C.ROOT / "review" / "reads" / "EXPLAIN-MAP-read.md").write_text("\n".join([
        "# EXPLAIN-MAP: his read, where the card says nothing (2026-12-25)", "",
        "**For the owner; nothing depends on these answers in this run.** " + QUESTION, "",
        "The page (boards, both lines, the answers kept across a reload, \"Copy my answers\"): `~/zugzwang/.work/design/reads/EXPLAIN-MAP-read.html`. "
        "The moves: half B, two from each of the ten cells of his where most points are lost while the card is silent, book moves left out "
        "(`review/scratch/xmap/b_map.out`; the set, `review/scratch/xmap/c_read.set.txt`).", "",
        "| # | his move | label, phase | the stored best move; its line | points lost | the cell's rank | a trial cost line in the dev app? | would a sentence help? | what should it say? |",
        "|---|---|---|---|---|---|---|---|---|", *md]) + "\n")
    (C.SCRATCH / "c_read.set.txt").write_text("\n".join(["id\tgame\tply\tcell\trank\tpoints lost", *sets]) + "\n")
    assert ndev == 10, ndev      # the introduction says ten
    print(f"{len(cards)} moves, {len({k for k, _ in need})} games; {out}")
    return 0 if len(cards) == CELLS * EACH else 1


if __name__ == "__main__":
    raise SystemExit(main())

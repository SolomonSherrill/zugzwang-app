"""POINTS-0 E (N9): his read. One chart (the kinds' shares, the first assignment, pooled, with 95 % intervals and each half's
point), then the top findings (up to 6, by their share of all his points, at most 2 from one cut; cut 2's two assignments are one cut),
each with 3 of his moves on a board that steps through the played line and the best line (.work/design/reads/gen_cost1_stepper.py's way,
through tools/cost2/read.py's page). His answers per finding: "this is me" (yes / partly / no), "I want Coach to train this" (yes / no),
a note; kept in the browser across a reload; "Copy my answers". No engine. The run ends here.

    python tools/points0/read.py > review/scratch/points0/read.set.txt
    # writes .work/design/reads/POINTS-0-read.html and review/reads/POINTS-0-read.md
"""
from __future__ import annotations

import gzip
import html
import json
import os
import re
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost2 import read as RD2  # noqa: E402
from tools.points0 import common as C  # noqa: E402
from tools.points0.analyse import KIND_NAMES, TOP_FAMILIES  # noqa: E402

STORE = "points0-read-v1"
MAX_FINDINGS = 6
PER_CUT = 2
MOVES = 3
TRAIN = 0.10
SINCE = "2025-12-09"          # N9: his games of the last 12 months first
PLIES = 6
CUT_NAMES = {"1": "phase", "2": "kind", "3": "the position before the move", "4": "findability at his level",
             "5": "time control, colour or opening"}
WORDS = {
    ("1 phase", "middlegame"): "Points lost in the middlegame",
    ("1 phase", "opening"): "Points lost in the opening (book moves included)",
    ("1 phase", "endgame"): "Points lost in the endgame",
    ("3 position before the move", "level"): "Points lost from level positions (your winning chances 30 % to 70 % before the move)",
    ("3 position before the move", "winning"): "Points lost from winning positions (70 % or more before the move): conversion",
    ("3 position before the move", "losing"): "Points lost from losing positions (under 30 %): defence",
    ("4 findability at his level", "hard"): "Points lost on hard moves: players at your level find the best move under 15 % of the time",
    ("4 findability at his level", "between"): "Points lost on moves players at your level find 15 % to 50 % of the time",
    ("4 findability at his level", "findable"): "Points lost on findable moves: most players at your level find the best move",
}
KIND_WORDS = {
    "quiet": "Quiet moves: no forcing line either way (the positional share)",
    "allowed": "Moves that allowed the opponent a proven forcing win",
    "hung": "Material hung outright (not a forcing combination)",
    "opening": "The opening, out of book",
    "forcing": "A forcing line either way, not one of the coach's moments",
    "missed": "A proven forcing win missed",
    "book": "Book moves",
    "time": "Moves with your clock low",
}
QUESTION = ("Where your points go: each move of yours loses some of your expected score (the engine's winning chances before the "
            "move, from your side, less after it; one point is a whole game). The chart splits all of it by kind. Each card below is one "
            "finding (a share that holds on both halves of your games) with three of your moves; step through your move and its line, "
            "then the best line. For each finding: is this you (yes, partly, no), and do you want Coach to train it (yes, no)? Add a "
            "note where you like.")

_LINKS: dict = {}


def link(key: str) -> str:
    if not _LINKS:
        C.refuse_live(C.COPY)
        con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
        for ext, pgn in con.execute("SELECT external_id, pgn FROM games"):
            m = re.search(r'\[Link "([^"]+)"\]', pgn or "")
            if m and ext:
                _LINKS[str(ext)] = m.group(1)
        con.close()
    return _LINKS.get(key, "")


def pick_findings(fj: dict) -> list[dict]:
    fl = sorted((f for f in fj["findings"] if f["finding"]), key=lambda f: -f["share"])
    out, per = [], {}
    for f in fl:
        cut = f["cut"][0]                  # "2" and "2b" are one cut
        if per.get(cut, 0) >= PER_CUT:
            continue
        per[cut] = per.get(cut, 0) + 1
        out.append(f)
        if len(out) == MAX_FINDINGS:
            break
    return out


def title(f: dict) -> str:
    if f["cut"].startswith("2"):
        return KIND_WORDS.get(f["cat"], f["cat"]) + (" (the move's character alone)" if f["cut"].startswith("2b") else "")
    return WORDS.get((f["cut"], f["cat"]), f"{f['cut']}: {f['cat']}")


def category(f: dict, m: dict, g: dict, top_f: set) -> str:
    c = f["cut"]
    if c.startswith("1"):
        return m["phase"]
    if c.startswith("2b"):
        return m["kind2"]
    if c.startswith("2"):
        return m["kind"]
    if c.startswith("3"):
        return m["position"]
    if c.startswith("4"):
        return m["find"]
    if c.startswith("5a"):
        return g["speed"]
    if c.startswith("5b"):
        return g["colour"]
    return (g["family"] or "none") if (g["family"] or "none") in top_f else "other"


def draw_moves(f, moves, games, top_f, shown: set):
    pool = [m for m in moves if m["L"] >= TRAIN and category(f, m, games[m["key"]], top_f) == f["cat"]]
    pool.sort(key=lambda m: C.read_order(m["key"], m["ply"]))
    recent = [m for m in pool if (games[m["key"]]["played_at"] or "") >= SINCE]
    # N9' (amended 2026-12-09, before his answers): a game already on an earlier card is skipped, so the cards show 18 moves
    recent = [m for m in recent if m["key"] not in shown]
    pool = [m for m in pool if m["key"] not in shown]
    src = recent if len({m["key"] for m in recent}) >= MOVES else pool
    got, seen = [], set()
    for m in src:
        if m["key"] in seen:
            continue
        seen.add(m["key"])
        got.append(m)
        if len(got) == MOVES:
            break
    return got, ("the last 12 months" if src is recent else "all your games")


def san(fen: str, uci: str) -> str:
    b = chess.Board(fen)
    mv = chess.Move.from_uci(uci)
    return (f"{b.fullmove_number}. " if b.turn == chess.WHITE else f"{b.fullmove_number}... ") + b.san(mv)


def legal_prefix(fen: str, ucis: list[str]) -> list[str]:
    b = chess.Board(fen)
    out = []
    for u in ucis:
        try:
            mv = chess.Move.from_uci(u)
        except ValueError:
            break
        if mv not in b.legal_moves:
            break
        b.push(mv)
        out.append(u)
    return out


def pct(p: float) -> str:
    return f"{round(100 * p)} %"


def move_lines(i: int, m: dict) -> list[dict]:
    played = legal_prefix(m["fen"], [m["played"], *m["reply"]])[:PLIES]
    best = legal_prefix(m["fen"], m["pv"] if m["pv"] and m["pv"][0] == m["best"] else [m["best"]])[:PLIES]
    la, sa = RD2.steps(m["fen"], played)
    lb, sb = RD2.steps(m["fen"], best)
    return [{"name": f"{i}: yours", "sub": f"move {i}: your move, then the engine's stored line", "labels": la, "steps": sa},
            {"name": f"{i}: the best", "sub": f"move {i}: the engine's best move and its stored line", "labels": lb, "steps": sb}]


def move_line_text(i: int, m: dict, g: dict) -> str:
    you = san(m["fen"], m["played"])
    best = san(m["fen"], m["best"]) if m["best"] else "?"
    pb = "" if m["p_best"] is None else f"; players at your level play {best.split(' ', 1)[1]} {pct(m['p_best'])} of the time"
    url = link(m["key"])
    where = f'<a href="{html.escape(url)}" target="_blank" rel="noopener">game</a>' if url else "a game played in the app"
    return (f"<li><b>{i}.</b> {html.escape(you)} ({html.escape(m['label'])}), the best {html.escape(best)}: it cost "
            f"{m['L']:.2f} of a point; your chances before it {pct(m['wp'])}; {html.escape(m['phase'])}; {html.escape(g['speed'])}, "
            f"{(g['played_at'] or '')[:10]}{html.escape(pb)} · {where}, ply {m['ply']}</li>")


def chart(fj_cut: list[dict]) -> str:
    """An SVG of the kinds' shares: a bar for the pooled share, its 95 % interval as a whisker, each half as a dot."""
    rows = sorted(fj_cut, key=lambda f: -f["share"])
    W, left, right, rh, top = 780, 330, 50, 30, 34
    H = top + rh * len(rows) + 30
    mx = max(f["hi"] for f in rows) * 1.08

    def x(v):
        return left + (W - left - right) * v / mx

    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Where your points go, by kind" '
         f'style="max-width:{W}px;display:block;margin:6px 0 4px">']
    for t in range(0, int(mx * 100) + 1, 10):
        xv = x(t / 100)
        s.append(f'<line x1="{xv:.1f}" x2="{xv:.1f}" y1="{top - 6}" y2="{H - 26}" stroke="#2A2B30"/>'
                 f'<text x="{xv:.1f}" y="{H - 10}" fill="#A1A1AA" font-size="11" text-anchor="middle">{t} %</text>')
    s.append(f'<circle cx="{left}" cy="14" r="4" fill="#18191C" stroke="#E4E4E7" stroke-width="1.5"/>'
             f'<text x="{left + 9}" y="18" fill="#A1A1AA" font-size="11">half A</text>'
             f'<circle cx="{left + 70}" cy="14" r="4" fill="#E4E4E7"/><text x="{left + 79}" y="18" fill="#A1A1AA" font-size="11">'
             f'half B</text><line x1="{left + 140}" x2="{left + 160}" y1="14" y2="14" stroke="#E4E4E7" stroke-width="1.5"/>'
             f'<text x="{left + 166}" y="18" fill="#A1A1AA" font-size="11">95 % interval</text>')
    for k, f in enumerate(rows):
        y = top + k * rh
        name = KIND_WORDS.get(f["cat"], f["cat"])
        name = name if len(name) <= 50 else name[:48] + "…"
        tip = (f"{KIND_NAMES.get(f['cat'], f['cat'])}: {100 * f['share']:.1f} % of your points "
               f"[{100 * f['lo']:.1f}, {100 * f['hi']:.1f}]; half A {100 * f['share_A']:.1f} %, half B {100 * f['share_B']:.1f} %")
        s.append(f'<g><title>{html.escape(tip)}</title><rect x="0" y="{y}" width="{W}" height="{rh}" fill="transparent"/>'
                 f'<text x="{left - 10}" y="{y + 19}" fill="#E4E4E7" font-size="12.5" text-anchor="end">{html.escape(name)}</text>'
                 f'<rect x="{left}" y="{y + 7}" width="{max(x(f["share"]) - left, 1):.1f}" height="16" rx="4" fill="#7B7BF0"/>'
                 f'<line x1="{x(f["lo"]):.1f}" x2="{x(f["hi"]):.1f}" y1="{y + 15}" y2="{y + 15}" stroke="#E4E4E7" stroke-width="1.5"/>'
                 f'<circle cx="{x(f["share_A"]):.1f}" cy="{y + 15}" r="4" fill="#18191C" stroke="#E4E4E7" stroke-width="1.5"/>'
                 f'<circle cx="{x(f["share_B"]):.1f}" cy="{y + 15}" r="4" fill="#E4E4E7" stroke="#18191C" stroke-width="1"/>'
                 f'<text x="{max(x(f["hi"]), x(f["share_A"]), x(f["share_B"])) + 8:.1f}" y="{y + 19}" fill="#A1A1AA" '
                 f'font-size="12">{100 * f["share"]:.0f} %</text></g>')
    s.append("</svg>")
    return "".join(s)


def card_html(i: int, f: dict, ms: list[dict], games: dict, cov: dict | None, src: str) -> str:
    def radios(q, vals):
        return "".join(f'<label class="opt"><input type="radio" name="{q}-{i}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)

    fig = (f"{100 * f['share']:.1f} % of all your points lost [95 %: {100 * f['lo']:.1f} to {100 * f['hi']:.1f}]; half A "
           f"{100 * f['share_A']:.1f} %, half B {100 * f['share_B']:.1f} %; rank {f['rank']} by {CUT_NAMES[f['cut'][0]]}.")
    covt = ""
    if cov:
        covt = (f"Today the app shows you again {cov['any']} of its {cov['n']} costly moves (a loss of 0.10 or more): "
                f"{cov['practice']} in Practice, {cov['moment']} as a coach moment, {cov['trainer']} in the opening trainer.")
    items = "".join(move_line_text(j + 1, m, games[m["key"]]) for j, m in enumerate(ms))
    return f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{html.escape(title(f))}</span></header>
<div class="box new"><div class="bl">The finding</div><div class="bt">{html.escape(fig)}</div><div class="fig">{html.escape(covt)}</div></div>
<div class="stp"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap">
<div class="bd" tabindex="0" aria-label="Board: click it, then use the arrow keys"></div><div class="side">
<div class="nav"><button type="button" data-k="s" aria-label="Start">|&lsaquo;</button><button type="button" data-k="b" aria-label="Back">&lsaquo;</button>
<button type="button" data-k="f" aria-label="Forward">&rsaquo;</button><button type="button" data-k="e" aria-label="End">&rsaquo;|</button><span class="pos"></span></div>
<div class="mvs"></div><div class="key">Click the board, then use &larr; &rarr;. The tabs: each of the three moves, yours and the best. A move with a purple border is yours or the best.</div></div></div></div>
<ul class="ms">{items}</ul><div class="fig">Three of your moves in it with a loss of 0.10 or more, from {src}, each from a game no earlier card uses.</div>
<div class="qs"><div class="qrow"><span class="ql">Is this you?</span>{radios("t", ("yes", "partly", "no"))}</div>
<div class="qrow"><span class="ql">Do you want Coach to train this?</span>{radios("b", ("yes", "no"))}</div>
<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>'''


def main() -> int:
    games = {}
    for line in gzip.open(C.GAMES, "rt"):
        g = json.loads(line)
        if "drop" not in g and "error" not in g:
            games[g["key"]] = g
    moves = [json.loads(line) for line in gzip.open(C.MOVES, "rt")]
    fam = Counter(games[m["key"]]["family"] or "none" for m in moves)
    top_f = {f for f, _ in fam.most_common(TOP_FAMILIES)}
    fj = json.load(open(C.SCRATCH / "b_findings.json"))
    cov = json.load(open(C.SCRATCH / "c_coverage.json"))
    kinds = [f for f in fj["findings"] if f["cut"] == "2 kind"]
    chosen = pick_findings(fj)
    rows, data, keylines, setlines, shown = [], {}, [], [], set()
    for i, f in enumerate(chosen, 1):
        ms, src = draw_moves(f, moves, games, top_f, shown)
        shown |= {m["key"] for m in ms}
        rows.append((i, f, ms, src))
        lines, named = [], []
        for j, m in enumerate(ms, 1):
            lines += move_lines(j, m)
            named.append(san(m["fen"], m["played"]))
            if m["best"]:
                named.append(san(m["fen"], m["best"]))
        data[str(i)] = {"flip": False, "lines": lines, "named": named,
                        "flips": [chess.Board(m["fen"]).turn == chess.BLACK for m in ms]}
        keylines.append(f"{i}\t{f['cut']}\t{f['cat']}\t" + "\t".join(f"{m['key']}:{m['ply']}" for m in ms))
        for m in ms:
            setlines.append(f"{i} {f['cut']} | {f['cat']} | {m['key']} ply {m['ply']} L {m['L']:.4f} {m['kind']} {m['phase']} ({src})")
    page = RD2.PAGE
    page = page.replace("<title>COST-2: your read</title>", "<title>POINTS-0: where your points go</title>")
    page = page.replace("<h1>Your read (COST-2)</h1>", "<h1>Where your points go (POINTS-0)</h1>")
    page = page.replace(" Your bars: 18 of 20 ok, 15 of 20 better.", "")
    page = page.replace("{CARDS}", '<div class="card chartc"><div class="bl">All your points lost, by kind (every move of yours in '
                        f'{len({m["key"] for m in moves})} games; hover a row for its figures)</div>{chart(kinds)}</div>' + "{CARDS}")
    page = page.replace("COST-2 read v1 ({N} moves; id, true, better than today, note)",
                        "POINTS-0 read v1 ({N} findings; id, this is me, train this, note)")
    page = page.replace(".bl,.bl2{", ".fig{color:var(--mut);font-size:12.5px;margin-top:6px}ul.ms{margin:8px 0 0;padding-left:18px;"
                        "color:var(--txt);font-size:13px}ul.ms li{margin:2px 0}.bl,.bl2{")
    page = page.replace("const cards=[...document.querySelectorAll('.card')];",
                        "const cards=[...document.querySelectorAll('.card[data-id]')];")
    page = page.replace("b.onclick=()=>{li=i;at=0;draw();};tabs.appendChild(b);",
                        "b.onclick=()=>{li=i;at=0;d.flip=!!(d.flips&&d.flips[Math.floor(i/2)]);draw();};tabs.appendChild(b);")
    page = page.replace("pos.textContent=at===0?'start: before the move'", "pos.textContent=at===0?'start: before your move'")
    page = page.replace(" draw();}\ncards.forEach(mount);", " d.flip=!!(d.flips&&d.flips[0]);draw();}\ncards.forEach(mount);")
    page = (page.replace("{CARDS}", "".join(card_html(i, f, ms, games, cov.get(f"{f['cut']}|{f['cat']}"), src) for i, f, ms, src in rows))
            .replace("{N}", str(len(rows))).replace("{QUESTION}", html.escape(QUESTION)).replace("{KEY}", json.dumps("\n".join(keylines)))
            .replace("{STORE}", STORE).replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    out = C.MAIN / ".work" / "design" / "reads" / "POINTS-0-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    md = ["# POINTS-0: his read, where his points go (2026-12-09)", "",
          "**For the owner; nothing here is in the app.** " + QUESTION + " The page, with the chart, boards that step through each "
          "move's two lines and the answers kept across a reload: ~/zugzwang/.work/design/reads/POINTS-0-read.html (\"Copy my "
          "answers\"). Figures: review/scratch/points0/b_shares.out and c_coverage.out.", "",
          "## All his points lost, by kind (the first assignment; pooled share, 95 % interval, each half)", "",
          "| kind | share | 95 % interval | half A | half B |", "|---|---|---|---|---|"]
    for f in sorted(kinds, key=lambda f: -f["share"]):
        md.append(f"| {KIND_NAMES[f['cat']]} | {100 * f['share']:.1f} % | {100 * f['lo']:.1f} to {100 * f['hi']:.1f} | "
                  f"{100 * f['share_A']:.1f} % | {100 * f['share_B']:.1f} % |")
    md += ["", "## The findings", "", "| # | finding | share | his moves | this is me | train this | note |",
           "|---|---|---|---|---|---|---|"]
    for i, f, ms, src in rows:
        mm = "; ".join((f"[{san(m['fen'], m['played'])}]({link(m['key'])})" if link(m["key"]) else san(m["fen"], m["played"])) +
                       f" (best {san(m['fen'], m['best']).split(' ', 1)[1] if m['best'] else '?'}, {m['L']:.2f})" for m in ms)
        md.append(f"| {i} | {title(f)} | {100 * f['share']:.1f} % [{100 * f['lo']:.1f}, {100 * f['hi']:.1f}] | {mm} |  |  |  |")
    (C.ROOT / "review" / "reads").mkdir(parents=True, exist_ok=True)
    (C.ROOT / "review" / "reads" / "POINTS-0-read.md").write_text("\n".join(md) + "\n")
    print("# POINTS-0 E (2026-12-09): his read (N9): the findings by share of all his points, at most 2 per cut; 3 moves each, L >= 0.10, "
          "different games, order sha1(\"points0-read:\" + game + \":\" + ply), the last 12 months first; "
          ".work/design/reads/POINTS-0-read.html, review/reads/POINTS-0-read.md")
    print("\n".join(setlines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

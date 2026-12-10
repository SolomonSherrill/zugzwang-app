"""SKILLS-0 G (COACH.md "SKILLS-0", S11, S11′): his read. F's page on top; then one card per area (S3; none passed D, each marked
with its markers' rate) and per kept subgroup (S5, S5′), each with 3 of his moves (a loss of 0.10 or more, three different games, no game
an earlier card used, the last 12 months when there are 3, sha1("skills0-read:" + key + ":" + ply) order, none a marker saw) on a board
that steps through his line and the better one. His answers per card: the label is right (yes / partly / no), something I can work on
(yes / no), a note; kept in the browser across a reload; "Copy my answers". No engine. The run ends here.

    python tools/skills0/read.py > review/scratch/skills0/read.set.txt
    # writes .work/design/reads/SKILLS-0-read.html and review/reads/SKILLS-0-read.md
"""
from __future__ import annotations

import html
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from tools.cost2 import read as RD2  # noqa: E402
from tools.points0.read import legal_prefix, san  # noqa: E402
from tools.skills0 import areas as AR  # noqa: E402
from tools.skills0 import common as C  # noqa: E402
from tools.skills0 import labels as LB  # noqa: E402
from tools.skills0 import marks as MK  # noqa: E402
from tools.skills0 import page as PG  # noqa: E402

STORE = "skills0-read-v1"
MOVES = 3
SINCE = "2025-12-09"
PLIES = 6
QUESTION = ("Your skills, measured. Each costly move of yours (one that cost a tenth of a game or more) was given one area by rules, "
            "and split into subgroups; two readers then checked 20 of your moves per label. {HELD} Each card below is one area or one kept subgroup, with three of your moves no reader saw: step "
            "through your move and its line, then the better line. For each move: is the label right (yes, partly, no), and is it "
            "something you can work on (yes, no)? Add a note where you like.")


def lambda_safe(s: str) -> str:
    """The page's later str.replace calls look for {CARDS}, {N}, {KEY}…: none can occur in the escaped page (its braces are CSS's)."""
    for tok in ("{CARDS}", "{N}", "{QUESTION}", "{KEY}", "{STORE}", "__DATA__"):
        assert tok not in s, tok
    return s


def link(key: str) -> str:
    from tools.points0.read import link as L
    return L(key)


def cards(kept: dict, summ: dict) -> list[dict]:
    out = []
    for a in sorted(LB.AREAS, key=lambda a: -summ["areas"][a]["share"]):
        t = kept["tally"][f"area:{a}"]
        lab, d = MK.AREA_DEF[a]
        out.append({"id": f"area:{a}", "area": a, "split": None, "name": None,
                    "title": LB.AREA_NAMES[a] + (" (a kept area)" if a in kept["kept_areas"] else " (an area)"),
                    "label": lab, "def": MK.redef({"id": f"area:{a}", "split": None, "name": a, "def": d}) if f"area:{a}" in MK.REMARK else d, "fig": f"The label held on {t['yes']} of {t['n']} moves two readers checked (the "
                    f"bar: 17 of 20): {'kept' if a in kept['kept_areas'] else 'not kept'}. Its rule gives it "
                    f"{100 * summ['areas'][a]['share']:.1f} % of all your points lost."})
    for k in kept["kept_subgroups"]:
        s = summ["subgroups"][k]
        t = kept["tally"][f"sub:{k}"]
        lab, d = MK.sub_def(s["area"], s["split"], s["name"])
        if f"sub:{k}" in MK.REMARK:                 # S8′: the definition the second round's markers had
            d = MK.redef({"id": f"sub:{k}", "split": s["split"], "name": s["name"], "def": d})
        f = next(x for x in kept["final"] if x["cat"] == f"{LB.AREA_NAMES[s['area']]}: {s['name']}")
        out.append({"id": f"sub:{k}", "area": s["area"], "split": s["split"], "name": s["name"],
                    "title": f"{LB.AREA_NAMES[s['area']]}: {PG.SUB_NAMES.get(s['name'], s['name'])} (a kept subgroup)", "label": lab,
                    "def": d, "fig": f"Kept: the label held on {t['yes']} of {t['n']} checked moves, both halves of your games agree; "
                    f"{100 * f['share']:.1f} % of all your points lost [95 %: {100 * f['lo']:.1f} to {100 * f['hi']:.1f}], {f['trend']}."})
    return out


def draw(card, by, games, top_fams, seen_marks, shown) -> tuple[list[dict], str]:
    pool = []
    for key, mvs in by.items():
        if key in shown:
            continue
        for mv in mvs:
            if mv.get("area") != card["area"] or (key, mv["ply"]) in seen_marks:
                continue
            if card["split"] and AR.subgroup(mv, card["split"], top_fams) != card["name"]:
                continue
            pool.append(mv)
    pool.sort(key=lambda mv: C.order("read", mv["key"], mv["ply"]))
    recent = [mv for mv in pool if (games[mv["key"]]["played_at"] or "") >= SINCE]
    src = recent if len({mv["key"] for mv in recent}) >= MOVES else pool
    got, keys = [], set()
    for mv in src:
        if mv["key"] in keys:
            continue
        keys.add(mv["key"])
        got.append(mv)
        if len(got) == MOVES:
            break
    return got, ("the last 12 months" if src is recent else "all your games")


def move_lines(i: int, m: dict) -> list[dict]:
    played = legal_prefix(m["fen"], [m["played"], *(m.get("reply") or [])])[:PLIES]
    best = legal_prefix(m["fen"], m["pv"] if m.get("pv") and m["pv"][0] == m["best"] else [m["best"]])[:PLIES]
    la, sa = RD2.steps(m["fen"], played)
    lb, sb = RD2.steps(m["fen"], best)
    return [{"name": f"{i}: yours", "sub": f"move {i}: your move, then the engine's stored line", "labels": la, "steps": sa},
            {"name": f"{i}: the better", "sub": f"move {i}: the engine's best move and its stored line", "labels": lb, "steps": sb}]


def move_text(i: int, m: dict, g: dict) -> str:
    you = san(m["fen"], m["played"])
    best = san(m["fen"], m["best"]) if m["best"] else "?"
    url = link(m["key"])
    where = f'<a href="{html.escape(url)}" target="_blank" rel="noopener">game</a>' if url else "a game played in the app"
    return (f"<li><b>{i}.</b> {html.escape(you)} ({html.escape(m['label'] or '')}), the better {html.escape(best)}: it cost "
            f"{m['L']:.2f} of a game; your chances before it {round(100 * m['wp'])} %; {html.escape(m['phase'])}; "
            f"{html.escape(g['speed'])}, {(g['played_at'] or '')[:10]} · {where}, ply {m['ply']}</li>")


def card_html(i: int, c: dict, ms: list[dict], games: dict, src: str) -> str:
    def radios(q, j, vals):
        return "".join(f'<label class="opt"><input type="radio" name="{q}-{i}-{j}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)
    # S11: his answers per move
    answers = "".join(f'''<div class="qs ans" data-aid="{i}.{j}"><div class="bl2">Move {j}: {html.escape(san(m["fen"], m["played"]))}</div>
<div class="qrow"><span class="ql">Is the label right?</span>{radios("t", j, ("yes", "partly", "no"))}</div>
<div class="qrow"><span class="ql">Is it something you can work on?</span>{radios("b", j, ("yes", "no"))}</div>
<textarea class="note" rows="1" placeholder="A note (optional)"></textarea></div>''' for j, m in enumerate(ms, 1))
    items = "".join(move_text(j + 1, m, games[m["key"]]) for j, m in enumerate(ms))
    return f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{html.escape(c["title"])}</span></header>
<div class="box new"><div class="bl">The label: {html.escape(c["label"])}</div><div class="bt">{html.escape(c["def"][0].upper() + c["def"][1:])}</div>
<div class="fig">{html.escape(c["fig"])}</div></div>
<div class="stp"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap">
<div class="bd" tabindex="0" aria-label="Board: click it, then use the arrow keys"></div><div class="side">
<div class="nav"><button type="button" data-k="s" aria-label="Start">|&lsaquo;</button><button type="button" data-k="b" aria-label="Back">&lsaquo;</button>
<button type="button" data-k="f" aria-label="Forward">&rsaquo;</button><button type="button" data-k="e" aria-label="End">&rsaquo;|</button><span class="pos"></span></div>
<div class="mvs"></div><div class="key">Click the board, then use &larr; &rarr;. The tabs: each of the three moves, yours and the better. A move with a purple border is yours or the better one.</div></div></div></div>
<ul class="ms">{items}</ul><div class="fig">Three of your moves with this label and a loss of 0.10 or more, from {src}, none a reader saw, each from a game no earlier card uses.</div>
{answers}</section>'''


def main() -> int:
    kept = json.loads((C.DATA / "d_kept.json").read_text())
    summ = json.loads((C.DATA / "b_summary.json").read_text())
    games_l, by = AR.load()
    games = {g["key"]: g for g in games_l}
    fam_count = Counter(mv["family"] for g in games_l for mv in by[g["key"]] if mv.get("area") == "openings")
    top_fams = {f for f, _ in fam_count.most_common(AR.TOP_FAMILIES) if f}
    seen_marks = set()
    for line in [*(C.SCRATCH / "d_items.set.txt").read_text().splitlines()[1:],
                 *(C.SCRATCH / "d_marks" / "round1" / "d_items_v1.set.txt").read_text().splitlines()[1:]]:
        for tok in line.split("\t")[2].split():
            k, p, _ = tok.rsplit(":", 2)
            seen_marks.add((k, int(p)))
    cs = cards(kept, summ)
    na, ns = len(kept["kept_areas"]), len(kept["kept_subgroups"])
    held = (f"{'One area' if na == 1 else f'{na} areas' if na else 'No area'} held often enough (the bar: 17 of 20: "
            + ", ".join(LB.AREA_NAMES[a] for a in kept["kept_areas"]) + f"), and {ns} subgroups did.")
    question = QUESTION.replace("{HELD}", held)
    rows, data, keylines, setlines, shown = [], {}, [], [], set()
    for i, c in enumerate(cs, 1):
        ms, src = draw(c, by, games, top_fams, seen_marks, shown)
        shown |= {m["key"] for m in ms}
        rows.append((i, c, ms, src))
        lines, named = [], []
        for j, m in enumerate(ms, 1):
            lines += move_lines(j, m)
            named.append(san(m["fen"], m["played"]))
            if m["best"]:
                named.append(san(m["fen"], m["best"]))
        data[str(i)] = {"flip": False, "lines": lines, "named": named,
                        "flips": [chess.Board(m["fen"]).turn == chess.BLACK for m in ms]}
        keylines += [f"{i}.{j}\t{c['id']}\t{m['key']}:{m['ply']}" for j, m in enumerate(ms, 1)]
        for m in ms:
            setlines.append(f"{i} {c['id']} | {m['key']} ply {m['ply']} L {m['L']:.4f} {m['area']} {m['phase']} ({src})")
    page = RD2.PAGE
    page = page.replace("<title>COST-2: your read</title>", "<title>SKILLS-0: your skills</title>")
    page = page.replace("<h1>Your read (COST-2)</h1>", "<h1>Your skills (SKILLS-0)</h1>")
    page = page.replace(" Your bars: 18 of 20 ok, 15 of 20 better.", "")
    frame = ('<div class="card chartc"><div class="bl">The page (F): your skills as the study measured them, in the app\'s look '
             '(open it alone: SKILLS-0-page.html)</div><div style="width:100%;overflow:hidden;height:{H}px"><iframe title="Your skills page" '
             'srcdoc="{DOC}" style="width:1440px;height:960px;border:0;transform:scale({S});transform-origin:0 0"></iframe></div></div>')
    doc = html.escape(PG.build(), quote=True)
    page = page.replace("{CARDS}", frame.replace("{H}", "576").replace("{S}", "0.6").replace("{DOC}", lambda_safe(doc)) + "{CARDS}")
    page = page.replace("COST-2 read v1 ({N} moves; id, true, better than today, note)",
                        "SKILLS-0 read v1 ({N} moves; id card.move, the label is right, something I can work on, note)")
    page = page.replace(".bl,.bl2{", ".fig{color:var(--mut);font-size:12.5px;margin-top:6px}ul.ms{margin:8px 0 0;padding-left:18px;"
                        "color:var(--txt);font-size:13px}ul.ms li{margin:2px 0}.bl,.bl2{")
    page = page.replace("const cards=[...document.querySelectorAll('.card')];",
                        "const cards=[...document.querySelectorAll('.card[data-id]')];const units=[...document.querySelectorAll('.ans')];")
    # S11: the answers are per move (each .ans block, id "card.move"); the boards stay per card
    for a, b in (("function state(c){const id=c.dataset.id;", "function state(c){const id=c.dataset.aid;"),
                 ("function save(){const s={};cards.forEach(", "function save(){const s={};units.forEach("),
                 ("textContent=cards.map(state)", "textContent=units.map(state)"),
                 ("cards.forEach(c=>{const v=saved[c.dataset.id];", "units.forEach(c=>{const v=saved[c.dataset.aid];"),
                 ("addEventListener('click',async()=>{const s=cards.map(state);", "addEventListener('click',async()=>{const s=units.map(state);")):
        assert a in page, a
        page = page.replace(a, b)
    page = page.replace("b.onclick=()=>{li=i;at=0;draw();};tabs.appendChild(b);",
                        "b.onclick=()=>{li=i;at=0;d.flip=!!(d.flips&&d.flips[Math.floor(i/2)]);draw();};tabs.appendChild(b);")
    page = page.replace("pos.textContent=at===0?'start: before the move'", "pos.textContent=at===0?'start: before your move'")
    page = page.replace(" draw();}\ncards.forEach(mount);", " d.flip=!!(d.flips&&d.flips[0]);draw();}\ncards.forEach(mount);")
    page = (page.replace("{CARDS}", "".join(card_html(i, c, ms, games, src) for i, c, ms, src in rows))
            .replace("{N}", str(sum(len(ms) for _, _, ms, _ in rows))).replace("{QUESTION}", html.escape(question)).replace("{KEY}", json.dumps("\n".join(keylines)))
            .replace("{STORE}", STORE).replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    out = C.MAIN / ".work" / "design" / "reads" / "SKILLS-0-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    md = ["# SKILLS-0: his read, his skills (2026-12-09)", "",
          "**For the owner; nothing here is in the app.** " + question + " The page, with the skills page on top, boards that step "
          "through each move's two lines and the answers kept across a reload: ~/zugzwang/.work/design/reads/SKILLS-0-read.html "
          "(\"Copy my answers\"). Figures: review/scratch/skills0/d_kept.out, c_rating.out, e_words.out.", "",
          "| # | card | his move | the label is right | something I can work on | note |", "|---|---|---|---|---|---|"]
    for i, c, ms, src in rows:
        for j, m in enumerate(ms, 1):
            mv = (f"[{san(m['fen'], m['played'])}]({link(m['key'])})" if link(m["key"]) else san(m["fen"], m["played"]))
            better = san(m['fen'], m['best']).split(' ', 1)[1] if m['best'] else '?'
            what = f"{c['title']}: {c['fig']}" if j == 1 else "(as above)"
            md.append(f"| {i}.{j} | {what} | {mv} (better {better}, cost {m['L']:.2f}) |  |  |  |")
    (C.ROOT / "review" / "reads").mkdir(parents=True, exist_ok=True)
    (C.ROOT / "review" / "reads" / "SKILLS-0-read.md").write_text("\n".join(md) + "\n")
    print("# SKILLS-0 G (2026-12-09): his read (S11, S11′): one card per area and per kept subgroup; 3 moves each, L >= 0.10, different "
          "games, none a marker saw, order sha1(\"skills0-read:\" + game + \":\" + ply), the last 12 months first; "
          ".work/design/reads/SKILLS-0-read.html, review/reads/SKILLS-0-read.md")
    print("\n".join(setlines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

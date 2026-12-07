"""COST-1 F: his read of 20 moves (EXPLANATIONS.md "COST-1", P11). No engine. The run ends here.

    python tools/cost1/read.py .work/cost1/items3.jsonl review/scratch/cost1/marks.set.txt review/scratch/cost1/marks2.set.txt \
        > review/scratch/cost1/read.set.txt
        # .work/design/reads/COST-1-read.html and review/reads/COST-1-read.md

The 20: half B, games no marker item came from, one per game, by the order sha1("cost1-item:" + game id + ply + kind): mistakes 5 per
phase, 3 good moves, 2 missed chances, each with a COST-1 sentence. Each card: the board before the move (the move drawn), the move,
the stored line(s), today's card beside the card with COST-1's sentence. His answers: true (ok / partly / wrong), better than
today's (yes / no), a note; kept in the browser (localStorage) across a reload; "Copy my answers". His bars: 18 of 20 ok, 15 of 20
better. The page is checked headless in Chromium and WebKit by tools/cost1/read_check.cjs.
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
import chess.svg  # noqa: E402

from tools.cost1 import cards as CA  # noqa: E402
from tools.cost1 import common as C  # noqa: E402
from tools.cost1 import marks as MK  # noqa: E402

STORE = "cost1-read-v1"
COL = {"square light": "#EBECD0", "square dark": "#779556", "square light lastmove": "#F5F682", "square dark lastmove": "#B9CA43"}
WANT = {("M", "opening"): 5, ("M", "middlegame"): 5, ("M", "endgame"): 5, ("G", None): 3, ("C", None): 2}
QUESTION = ("Each card is a move from one of your games: today's card, and the card with COST-1's new sentence, which says what the "
            "move's line leads to. For each: is the new sentence true (ok, partly, wrong), and is the new card better than today's "
            "(yes, no)? Add a note where you like. \"You\" is you.")
KIND_WORDS = {"M": "your mistake", "C": "a missed chance (their move before it was a mistake)", "G": "your good move"}
_LINKS: dict = {}


def link(key: str) -> str:
    """The game's Link tag from the copy, else the platform's address by id."""
    if not _LINKS:
        con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
        for ext, pgn in con.execute("SELECT external_id, pgn FROM games"):
            m = re.search(r'\[Link "([^"]+)"\]', pgn or "")
            if m and ext:
                _LINKS[str(ext)] = m.group(1)
        con.close()
    if key in _LINKS:
        return _LINKS[key]
    if key.startswith(("local-", "friends:")):
        return ""                       # a game with no platform page
    return f"https://lichess.org/{key}" if not key.isdigit() else f"https://www.chess.com/game/{key}"


def draw(items: list[dict], excl_games: set[str]) -> list[tuple[str, dict]]:
    cands = []
    for it in items:
        if it["half"] != 1 or it["key"] in excl_games:
            continue
        for k in it["kinds"]:
            if k == "M" and it.get("m_kind") == "explained":
                continue
            if CA.new_sentences(it, k):
                cands.append((C.item_order(it["key"], it["ply"], k), k, it))
    cands.sort(key=lambda x: x[0])
    have, used, out = {}, set(), []
    for _order, k, it in cands:
        slot = (k, it["phase"]) if k == "M" else (k, None)
        if have.get(slot, 0) >= WANT.get(slot, 0) or it["key"] in used:
            continue
        have[slot] = have.get(slot, 0) + 1
        used.add(it["key"])
        out.append((k, it))
    order = {("M", "opening"): 0, ("M", "middlegame"): 1, ("M", "endgame"): 2, ("G", None): 3, ("C", None): 4}
    out.sort(key=lambda x: (order[(x[0], x[1]["phase"] if x[0] == "M" else None)], C.item_order(x[1]["key"], x[1]["ply"], x[0])))
    return out


def card_html(i: int, k: str, it: dict) -> str:
    esc = lambda t: html.escape(t, quote=True)  # noqa: E731
    b = chess.Board(it["fen"])
    mv = chess.Move.from_uci(it["uci"])
    svg = chess.svg.board(b, arrows=[chess.svg.Arrow(mv.from_square, mv.to_square, color="#5DB85Cdd")], flipped=b.turn == chess.BLACK,
                          size=320, colors=COL, coordinates=True)
    lines = []
    for r in MK.ROLES[k]:
        ln = it["lines"].get(r)
        if ln is not None:
            lines.append(f"<dt>{esc(MK.ROLE_WORDS[r])}</dt><dd>{esc(MK.numbered(ln['root'], ln['ucis'], 20))}</dd>")
    radios = lambda q, vals: "".join(  # noqa: E731
        f'<label class="opt"><input type="radio" name="{q}-{i}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)
    prev = (f" · after their {esc(CA.move_label(it['prev_fen'], it['prev_uci']))} ({esc(it['prev_label'])})"
            if k == "C" or "C" in it["kinds"] and k == "M" else "")
    return f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{esc(CA.move_label(it["fen"], it["uci"]))}</span><span class="meta">{esc(KIND_WORDS[k])} ({esc(it["label"])}), {esc(it["phase"])}{prev} ·
{f'<a href="{esc(link(it["key"]))}" target="_blank" rel="noopener">game</a>' if link(it["key"]) else "a game played in the app"}, ply {it["ply"]}</span></header>
<div class="boards"><figure>{svg}<figcaption>Before the move (green)</figcaption></figure></div>
<dl>{"".join(lines)}</dl>
<div class="two"><div class="box"><div class="bl">Today's card</div><div class="bt">{esc(it.get("today") or "(no card)")}</div></div>
<div class="box new"><div class="bl">With COST-1</div><div class="bt">{esc(CA.card(it, k) or "")}</div></div></div>
<div class="qs"><div class="qrow"><span class="ql">Is the new sentence true?</span>{radios("t", ("ok", "partly", "wrong"))}</div>
<div class="qrow"><span class="ql">Better than today's card?</span>{radios("b", ("yes", "no"))}</div>
<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>'''


def main() -> int:
    items = [json.loads(line) for line in open(sys.argv[1])]
    excl = set()
    for p in sys.argv[2:]:
        for line in open(p):
            m = re.match(r"^\S+-\d{3} (\S+) ply \d+", line)
            if m:
                excl.add(m.group(1))
    got = draw(items, excl)
    rows = [(i + 1, k, it) for i, (k, it) in enumerate(got)]
    key = "\n".join(f"{i}\t{it['key']}\t{it['ply']}\t{k}" for i, k, it in rows)
    page = PAGE.replace("{CARDS}", "".join(card_html(i, k, it) for i, k, it in rows)).replace("{N}", str(len(rows))) \
        .replace("{QUESTION}", html.escape(QUESTION)).replace("{KEY}", json.dumps(key)).replace("{STORE}", STORE)
    out = C.MAIN / ".work" / "design" / "reads" / "COST-1-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    md = ["# COST-1: his read, 20 moves (2026-12-04)", "",
          "**For the owner; nothing here is in the app.** " + QUESTION.replace('\\"', '"') + " The page, with the boards and the "
          "answers kept across a reload: ~/zugzwang/.work/design/reads/COST-1-read.html (\"Copy my answers\"). Your games, half B, "
          "none a marker saw. Your bars: 18 of 20 ok, 15 of 20 better.", "",
          "| # | your move | kind | phase | today's card | with COST-1 | true | better | note |", "|---|---|---|---|---|---|---|---|---|"]
    for i, k, it in rows:
        mv = CA.move_label(it["fen"], it["uci"])
        url = link(it["key"])
        md.append(f"| {i} | {f'[{mv}]({url})' if url else mv} (ply {it['ply']}) | {KIND_WORDS[k]} | "
                  f"{it['phase']} | {it.get('today') or '(no card)'} | {CA.card(it, k)} |  |  |  |")
    (C.ROOT / "review" / "reads" / "COST-1-read.md").write_text("\n".join(md) + "\n")
    print(f"# COST-1 F (2026-12-04): his read, {len(rows)} moves (half B, games no marker item came from; one per game; order "
          f"sha1(\"cost1-item:\" + game + ply + kind)); the page .work/design/reads/COST-1-read.html, review/reads/COST-1-read.md")
    for i, k, it in rows:
        print(f"{i} {it['key']} ply {it['ply']} {k} {it['phase']}")
    return 0


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>COST-1: your read</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:760px;margin:0 auto;padding:28px 20px 200px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 12px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:16px;font-weight:600}.meta{color:var(--mut);font-size:12.5px}a{color:var(--acc)}
.boards{display:flex;gap:14px;flex-wrap:wrap}figure{margin:0;max-width:320px}figure svg{display:block;width:320px;height:320px;border-radius:4px}
figcaption{color:var(--mut);font-size:12.5px;margin-top:4px}
dl{margin:10px 0}dt{color:var(--mut);font-size:12px;letter-spacing:.02em;margin-top:8px}dd{margin:2px 0 0;font:13px ui-monospace,monospace;overflow-wrap:anywhere}
.two{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}@media(max-width:620px){.two{grid-template-columns:1fr}}
.box{background:#18191C;border:1px solid var(--line);border-radius:8px;padding:8px 10px}.box.new{border-color:#4B4BB0}
.bl{color:var(--mut);font-size:12px;margin-bottom:4px}.bt{font-size:14.5px;overflow-wrap:anywhere}
.qs{margin-top:12px}.qrow{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 8px}.ql{color:var(--mut);font-size:12.5px;min-width:190px}
label.opt{display:inline-flex;gap:5px;align-items:center;cursor:pointer}
textarea{width:100%;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:13px -apple-system,system-ui,sans-serif}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:760px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}
.q{color:var(--mut);font-size:12.5px}
#out{display:none;margin-top:8px;font:12.5px ui-monospace,monospace}
</style></head><body><main><h1>Your read (COST-1)</h1>
<p class="lead">{QUESTION} Your bars: 18 of 20 ok, 15 of 20 better. Nothing here is in the app. Your answers stay in this browser if you reload; when you are done, "Copy my answers" and paste the text back.</p>
{CARDS}</main>
<div class="bar"><div class="in"><b id="tally">0 of {N} answered</b><button id="copy">Copy my answers</button><span id="msg" class="q"></span></div>
<div class="in"><textarea id="out" rows="8" readonly></textarea></div></div>
<script>
const KEY={KEY};const STORE='{STORE}';
const cards=[...document.querySelectorAll('.card')];
function load(){try{return JSON.parse(localStorage.getItem(STORE)||'{}');}catch(e){return {};}}
function state(c){const id=c.dataset.id;const t=c.querySelector('input[data-q=t]:checked');const b=c.querySelector('input[data-q=b]:checked');
return {id,t:t?t.value:'',b:b?b.value:'',note:c.querySelector('.note').value};}
function save(){const s={};cards.forEach(c=>{const x=state(c);if(x.t||x.b||x.note)s[x.id]={t:x.t,b:x.b,note:x.note};});
try{localStorage.setItem(STORE,JSON.stringify(s));}catch(e){document.getElementById('msg').textContent='This browser will not keep the answers; copy them before you close it.';}}
function tally(){document.getElementById('tally').textContent=cards.map(state).filter(x=>x.t&&x.b).length+' of {N} answered';}
const saved=load();
cards.forEach(c=>{const v=saved[c.dataset.id];if(v){if(v.t){const r=c.querySelector('input[data-q=t][value="'+v.t+'"]');if(r)r.checked=true;}
 if(v.b){const r=c.querySelector('input[data-q=b][value="'+v.b+'"]');if(r)r.checked=true;}c.querySelector('.note').value=v.note||'';}
 c.querySelectorAll('input').forEach(i=>i.addEventListener('change',()=>{save();tally();}));
 c.querySelector('.note').addEventListener('input',()=>{save();});});
document.getElementById('copy').addEventListener('click',async()=>{const s=cards.map(state);
const clean=t=>t.replace(/[\t\r\n]+/g,' ').trim();
const lines=s.map(x=>x.id+'\t'+(x.t||'-')+'\t'+(x.b||'-')+'\t'+clean(x.note));
const txt='COST-1 read v1 ({N} moves; id, true, better than today, note)\n'+lines.join('\n')+'\nkey\n'+KEY;
const ta=document.getElementById('out');ta.value=txt;ta.style.display='block';
try{await navigator.clipboard.writeText(txt);document.getElementById('msg').textContent='Copied.';}catch(e){ta.select();document.getElementById('msg').textContent='Select and copy the text below.';}});
tally();
</script></body></html>"""


if __name__ == "__main__":
    sys.exit(main())

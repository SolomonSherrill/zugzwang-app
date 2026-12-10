"""BRIL-4B D (BRILLIANT.md "BRIL-4B", Q7-Q8): the owner's read of every brilliant the two rules add, 19. Bd6 first and not counted.

Reads review/scratch/bril4/count.json (C's additions, rule 1 alone and rule 2 alone) and the copy (positions, stored lines, games);
writes .work/design/reads/BRIL-4B-read.html (boards that step through the played move's own stored line and each other stored
line; his verdict brilliant / borderline / not and a note, kept across a reload; "Copy my answers") and review/reads/BRIL-4B-read.md.
Order: the additions of 1 and of 2 (a move both add once, marked both), sorted by key and ply, then random.Random(20261209).shuffle.

    ZUGZWANG_DB=<copy> ZUGZWANG_DATA_DIR=<tmp> python tools/bril4/read.py <named key> <ply>

The named case (19. Bd6) is keyed in BRILLIANT.md "BRIL-4"; its key goes on the command line, not in this published file.
"""
from __future__ import annotations

import html
import json
import math
import os
import random
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

SEED = 20261209
HTML = ROOT.parent.parent / ".work/design/reads/BRIL-4B-read.html" if ROOT.parent.name == ".work" else \
    ROOT / ".work/design/reads/BRIL-4B-read.html"
MD = ROOT / "review/reads/BRIL-4B-read.md"
COUNT = ROOT / "review/scratch/bril4/count.json"
RULES = {"1": "rule 1: the move's own line is the only mate", "2": "rule 2: the ceiling without the move"}


def bar(n: int) -> int:
    return math.ceil(0.6 * n - 1e-9)


def score_white(cp, mate, white_moved: bool) -> str:
    """A stored line's score (the mover's side) from White's side: pawns, or a mate."""
    s = 1 if white_moved else -1
    if mate is not None:
        m = mate * s
        return f"White mates in {m}" if m > 0 else f"Black mates in {-m}"
    if cp is None:
        return "?"
    return f"{cp * s / 100:+.2f}"


def walk(fen: str, ucis) -> tuple[list[str], list[str], list[list[str]]]:
    """The line's SAN with numbers, each step's FEN (the start first) and each step's last move squares."""
    b = chess.Board(fen)
    sans, fens, last = [], [b.fen()], [[]]
    for i, u in enumerate(ucis):
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        num = f"{b.fullmove_number}." if b.turn == chess.WHITE else (f"{b.fullmove_number}..." if i == 0 else "")
        sans.append(num + b.san(mv))
        b.push(mv)
        fens.append(b.fen())
        last.append([chess.square_name(mv.from_square), chess.square_name(mv.to_square)])
    return sans, fens, last


def link_of(pgn: str, source: str, key: str) -> str:
    hdr = dict(re.findall(r'\[(\w+) "([^"]*)"\]', pgn or ""))
    for k in ("Link", "Site"):
        v = hdr.get(k, "")
        if v.startswith("http"):
            return v
    return f"https://www.chess.com/game/live/{key}" if source and "chess" in source else ""


def main(named: tuple[str, int]) -> None:
    """*named*: the owner's named case (19. Bd6), keyed in BRILLIANT.md "BRIL-4" and given on the command line."""
    added = json.loads(COUNT.read_text())
    by_key: dict[tuple, dict] = {}
    for rule in ("1", "2"):
        for r in added[rule]:
            k = (r["key"], r["ply"])
            it = by_key.setdefault(k, dict(r, rules=[]))
            it["rules"].append(rule)
    assert named in by_key, "the named case is not among rule 1's additions"
    bd6 = by_key.pop(named)
    keys = sorted(by_key)
    random.Random(SEED).shuffle(keys)
    order = [bd6] + [by_key[k] for k in keys]
    n_rule = {r: sum(1 for it in order[1:] if r in it["rules"]) for r in ("1", "2")}

    db = sqlite3.connect(f"file:{os.environ['ZUGZWANG_DB']}?mode=ro", uri=True)
    items = []
    for n, it in enumerate(order):
        g = db.execute("SELECT g.player_color, g.played_at, g.pgn, g.source, g.start_white_rating, g.start_black_rating"
                       " FROM analysis_runs r JOIN games g ON g.id = r.game_id WHERE r.id = ?", (it["run"],)).fetchone()
        colour, played_at, pgn, source, wr, br = g
        fen, uci, lines_json, b_cp, b_mate = db.execute(
            "SELECT fen_before, played_uci, lines_json, score_before_cp, score_before_mate FROM move_analyses"
            " WHERE run_id = ? AND ply = ?", (it["run"], it["ply"])).fetchone()
        board = chess.Board(fen)
        white = board.turn == chess.WHITE
        lines = [ln for ln in json.loads(lines_json or "[]") if ln.get("uci")]
        own = next((ln for ln in lines if ln["uci"][0] == uci), None)
        shown = []
        for idx, ln in enumerate(lines, 1):
            sans, fens, last = walk(fen, ln["uci"])
            shown.append(dict(name=("The move played, its own line" if ln is own else f"Without it: stored line {idx}"),
                              played=ln is own, sans=sans, fens=fens, last=last,
                              score=score_white(ln.get("cp"), ln.get("mate"), white), rank=idx))
        shown.sort(key=lambda s: (not s["played"], s["rank"]))
        hdr = dict(re.findall(r'\[(\w+) "([^"]*)"\]', pgn or ""))
        mover = "white" if white else "black"
        items.append(dict(n=n, key=it["key"], ply=it["ply"], move=it["move"], rules=it["rules"], path=it["path"],
                          off=it["off_label"], phase=it["phase"], mover=mover, you=(colour == mover),
                          rating=hdr.get("WhiteElo" if white else "BlackElo") or (wr if white else br) or "?",
                          opp=hdr.get("BlackElo" if white else "WhiteElo") or (br if white else wr) or "?",
                          date=(played_at or "")[:10], url=link_of(pgn, source, it["key"]), flipped=not white,
                          before=score_white(b_cp, b_mate, white), lines=shown))
    write_html(items, n_rule)
    write_md(items, n_rule)
    print(f"wrote {HTML} and {MD}: 1 + {len(items) - 1} items; rule 1 {n_rule['1']} (bar {bar(n_rule['1'])}),"
          f" rule 2 {n_rule['2']} (bar {bar(n_rule['2'])})")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def write_md(items, n_rule) -> None:
    out = ["# BRIL-4B — his read: the brilliants the two rules add (2026-12-09)", "",
           "Generated by `tools/bril4/read.py` from `review/scratch/bril4/count.json` (part C) and the copy; the page to judge on is",
           "`.work/design/reads/BRIL-4B-read.html`. Scores are White's view, in pawns, from the stored depth-14 lines.",
           f"Order: 19. Bd6 first (not counted), then every addition of rule 1 and of rule 2, sorted by key and ply and shuffled with"
           f" `random.Random({SEED})`.", "",
           f"**Bars (60 % brilliant per rule, rounded up; 19. Bd6 not counted):** rule 1 (`BRILLIANT_MATE_IS_THE_MOVE`) "
           f"{bar(n_rule['1'])} of {n_rule['1']}; rule 2 (`BRILLIANT_CEILING_WITHOUT_MOVE`) {bar(n_rule['2'])} of {n_rule['2']}.", "",
           "| # | game, ply | move | rule | path | label today | the lines (White's view) | verdict | note |",
           "|---|---|---|---|---|---|---|---|---|"]
    for it in items:
        rules = "named case, not counted" if it["n"] == 0 else " and ".join(it["rules"])
        lines = "<br>".join(f"{'**played**' if s['played'] else 'other'}: {' '.join(s['sans'][:8])} ({s['score']})"
                            for s in it["lines"])
        game = f"[{it['key']}]({it['url']}) ply {it['ply']}" if it["url"] else f"{it['key']} ply {it['ply']}"
        out.append(f"| {it['n']} | {game} | {it['move']} | {rules} | {it['path']} | {it['off']} | {lines} | | |")
    out.append("")
    MD.write_text("\n".join(out))


def write_html(items, n_rule) -> None:
    data = [{k: it[k] for k in ("n", "move", "rules", "flipped", "lines")} for it in items]
    cards = []
    for it in items:
        who = "You" if it["you"] else "Your opponent"
        tag = ('<span class="tag named">your named case (not counted)</span>' if it["n"] == 0 else
               "".join(f'<span class="tag r{r}">{esc(RULES[r])}</span>' for r in it["rules"]))
        link = f'<a href="{esc(it["url"])}" target="_blank" rel="noopener">game {esc(it["key"])}</a>' if it["url"] else \
            f"game {esc(it['key'])}"
        tabs = "".join(f'<button class="ln{" played" if s["played"] else ""}" data-l="{i}">'
                       f'<span class="lname">{esc(s["name"])}</span> <span class="lsc">{esc(s["score"])}</span></button>'
                       for i, s in enumerate(it["lines"]))
        cards.append(f'''
<section class="card" id="c{it['n']}" data-n="{it['n']}">
  <header><span class="num">{it['n'] if it['n'] else '★'}</span><span class="mv">{esc(it['move'])}</span>{tag}
    <span class="meta">{who} ({it['mover'].title()}, {esc(it['rating'])}) vs {esc(it['opp'])} · {esc(it['date'])} · {link}, ply {it['ply']}
    · {esc(it['phase'])} · before the move {esc(it['before'])} · labelled today: <b>{esc(it['off'])}</b></span></header>
  <div class="body">
    <div class="bwrap"><div class="board" aria-label="board"></div>
      <div class="ctl"><button class="first" aria-label="start">⏮</button><button class="prev" aria-label="back">◀</button>
      <span class="step"></span><button class="next" aria-label="forward">▶</button><button class="last" aria-label="end">⏭</button></div></div>
    <div class="side"><div class="tabs">{tabs}</div><div class="moves"></div></div>
  </div>
  <div class="verdict" role="radiogroup" aria-label="Verdict">
    <button data-v="brilliant">Brilliant</button><button data-v="borderline">Borderline</button><button data-v="not">Not brilliant</button>
    <input type="text" placeholder="Note (optional)" maxlength="300">
  </div>
</section>''')
    page = PAGE.replace("@@CARDS@@", "".join(cards)).replace("@@DATA@@", json.dumps(data)) \
        .replace("@@N1@@", str(n_rule["1"])).replace("@@N2@@", str(n_rule["2"])) \
        .replace("@@B1@@", str(bar(n_rule["1"]))).replace("@@B2@@", str(bar(n_rule["2"]))) \
        .replace("@@TOTAL@@", str(len(items) - 1))
    HTML.parent.mkdir(parents=True, exist_ok=True)
    HTML.write_text(page)


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Brilliant: the move that is the mate, and the ceiling without the move (BRIL-4B)</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--brill:#26C2A3;--border:#E6A23C;--not:#E5484D;--lt:#EBECD0;--dk:#779556;--hl:#F5F682;--hd:#B9CA43}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:860px;margin:0 auto;padding:28px 20px 140px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 14px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 10px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:18px;font-weight:600}.meta{color:var(--mut);font-size:12.5px;flex-basis:100%}a{color:var(--acc)}
.tag{font-size:11.5px;border-radius:5px;padding:1px 7px;border:1px solid #3F4046}.tag.r1{color:#9FE3D4;border-color:#2C6E61}.tag.r2{color:#C9C3FF;border-color:#4C4796}.tag.named{color:#F5D38A;border-color:#7A5E1F}
.body{display:flex;gap:16px;flex-wrap:wrap}.bwrap{width:320px}
.board{display:grid;grid-template-columns:repeat(8,40px);grid-template-rows:repeat(8,40px);border-radius:4px;overflow:hidden;width:320px;height:320px}
.sq{display:flex;align-items:center;justify-content:center;font-size:31px;line-height:1;position:relative;user-select:none}
.sq.l{background:var(--lt)}.sq.d{background:var(--dk)}.sq.l.h{background:var(--hl)}.sq.d.h{background:var(--hd)}
.pw{color:#fff;text-shadow:0 0 2px #000,0 0 1px #000}.pb{color:#111;text-shadow:0 0 1px #fff}
.co{position:absolute;font-size:9px;color:#0008;left:2px;bottom:1px;font-family:ui-monospace,monospace}
.ctl{display:flex;gap:6px;align-items:center;margin-top:6px}.ctl button{background:#2A2B30;color:var(--txt);border:1px solid #3F4046;border-radius:6px;padding:3px 9px;cursor:pointer}
.step{color:var(--mut);font-size:12px;min-width:70px;text-align:center}
.side{flex:1;min-width:260px}.tabs{display:flex;flex-direction:column;gap:5px}
.tabs button{text-align:left;background:#1C1D21;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:5px 9px;cursor:pointer;font:inherit;font-size:13px}
.tabs button.played .lname{color:#9FE3D4}.tabs button[aria-pressed=true]{border-color:var(--acc);background:#25263A}.lsc{float:right;color:var(--mut);font-variant-numeric:tabular-nums}
.moves{margin-top:10px;line-height:1.9;font-size:13.5px;display:flex;flex-wrap:wrap;gap:0 2px}.moves span{padding:1px 4px;border-radius:4px;cursor:pointer;margin-right:2px}.moves span.cur{background:var(--acc);color:#fff}
.verdict{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}.verdict button{background:#2A2B30;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 12px;cursor:pointer;font:inherit}
.verdict button[aria-pressed=true][data-v=brilliant]{background:var(--brill);color:#0b2620;border-color:var(--brill)}
.verdict button[aria-pressed=true][data-v=borderline]{background:var(--border);color:#2b1d05;border-color:var(--border)}
.verdict button[aria-pressed=true][data-v=not]{background:var(--not);color:#fff;border-color:var(--not)}
.verdict input{flex:1;min-width:180px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 10px;font:inherit}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:860px;margin:0 auto;display:flex;gap:14px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}.ok{color:var(--brill)}.no{color:var(--mut)}
textarea{width:100%;margin-top:8px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:12.5px ui-monospace,monospace;display:none}
</style></head><body><main>
<h1>Brilliant: the move that is the mate, and the ceiling without the move</h1>
<p class="lead">You said 19. Bd6 should have been brilliant. Two rules would change what counts, both built and switched off:
<b>rule 1</b>: when the move's own line is a forced mate and no other line mates, "you already had a mate" and "you were already
winning by too much" no longer block it; <b>rule 2</b>: "already winning by too much" is judged on the best line <i>without</i> the
move. These are every brilliant each rule adds on a copy of your games (@@TOTAL@@ moves after 19. Bd6). Step through the move's own
line and the lines without it; scores are White's view, in pawns. A rule ships if at least 60 % of its moves read as brilliant to you:
rule 1 needs @@B1@@ of @@N1@@, rule 2 @@B2@@ of @@N2@@. 19. Bd6 comes first and is not counted. Your answers stay if you reload; press
"Copy my answers" when you're done and paste them to me.</p>
@@CARDS@@
</main>
<div class="bar"><div class="in"><b id="count"></b><span id="s1"></span><span id="s2"></span>
<button id="copy">Copy my answers</button><span id="copied"></span></div><textarea id="out" rows="8" readonly></textarea></div>
<script>
const DATA=@@DATA@@;const N1=@@N1@@,N2=@@N2@@,B1=@@B1@@,B2=@@B2@@,TOTAL=@@TOTAL@@;
const K='zz-bril4b-read-v1';let st={};try{st=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){st={}}
const save=()=>{try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}};
const G={K:'♚',Q:'♛',R:'♜',B:'♝',N:'♞',P:'♟'};
function grid(fen){const rows=fen.split(' ')[0].split('/');const g=[];for(const r of rows){const row=[];for(const ch of r){if(/\d/.test(ch)){for(let i=0;i<+ch;i++)row.push(null)}else row.push(ch)}g.push(row)}return g}
function draw(el,fen,last,flipped){const g=grid(fen);el.innerHTML='';for(let i=0;i<8;i++)for(let j=0;j<8;j++){const r=flipped?7-i:i,c=flipped?7-j:j;
const sq=String.fromCharCode(97+c)+(8-r);const d=document.createElement('div');d.className='sq '+((r+c)%2?'d':'l')+(last.includes(sq)?' h':'');
const p=g[r][c];if(p){const s=document.createElement('span');s.className=p===p.toUpperCase()?'pw':'pb';s.textContent=G[p.toUpperCase()];d.appendChild(s)}
if((flipped?i===7:i===7)){const co=document.createElement('span');co.className='co';co.textContent=sq[0];d.appendChild(co)}d.title=sq;el.appendChild(d)}}
document.querySelectorAll('.card').forEach(card=>{const n=+card.dataset.n;const it=DATA.find(d=>d.n===n);let li=0,k=0;
const board=card.querySelector('.board'),moves=card.querySelector('.moves'),step=card.querySelector('.step');
function show(){const L=it.lines[li];k=Math.max(0,Math.min(k,L.fens.length-1));draw(board,L.fens[k],L.last[k],it.flipped);
step.textContent=k+' / '+(L.fens.length-1);moves.querySelectorAll('span').forEach((s,i)=>s.classList.toggle('cur',i===k-1));
card.querySelectorAll('.tabs button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===li)))}
function pick(i){li=i;k=0;const L=it.lines[li];moves.innerHTML='';L.sans.forEach((s,i2)=>{const e=document.createElement('span');e.textContent=s;e.onclick=()=>{k=i2+1;show()};moves.appendChild(e)});show()}
card.querySelectorAll('.tabs button').forEach((b,i)=>b.onclick=()=>pick(i));
card.querySelector('.first').onclick=()=>{k=0;show()};card.querySelector('.prev').onclick=()=>{k--;show()};
card.querySelector('.next').onclick=()=>{k++;show()};card.querySelector('.last').onclick=()=>{k=1e9;show()};pick(0)});
function render(){let n=0;const b={1:0,2:0};document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n,s=st[k]||{};
c.querySelectorAll('.verdict button').forEach(x=>x.setAttribute('aria-pressed',String(s.v===x.dataset.v)));
const i=c.querySelector('input');if(document.activeElement!==i)i.value=s.note||'';if(+k===0)return;if(s.v)n++;
const it=DATA.find(d=>d.n===+k);if(s.v==='brilliant')for(const r of it.rules)b[r]++});
document.getElementById('count').textContent=n+' of '+TOTAL+' judged';
const e1=document.getElementById('s1');e1.textContent='rule 1: '+b[1]+' of '+N1+' brilliant ('+B1+' needed)';e1.className=b[1]>=B1?'ok':'no';
const e2=document.getElementById('s2');e2.textContent='rule 2: '+b[2]+' of '+N2+' brilliant ('+B2+' needed)';e2.className=b[2]>=B2?'ok':'no'}
document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n;c.querySelectorAll('.verdict button').forEach(x=>x.onclick=()=>{st[k]={...(st[k]||{}),v:x.dataset.v};save();render()});
c.querySelector('input').oninput=e=>{st[k]={...(st[k]||{}),note:e.target.value};save();render()}});
document.getElementById('copy').onclick=async()=>{const lines=[];document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n,s=st[k]||{},it=DATA.find(d=>d.n===+k);
lines.push((+k===0?'0 (19. Bd6, not counted)':k)+'. '+it.move+' ['+(+k===0?'named':'rule '+it.rules.join('+'))+']: '+(s.v||'—')+(s.note?' ('+s.note+')':''))});
const t='BRIL-4B answers\n'+lines.join('\n');const o=document.getElementById('out');o.value=t;o.style.display='block';
try{await navigator.clipboard.writeText(t);document.getElementById('copied').textContent='Copied.'}catch(e){o.select();document.getElementById('copied').textContent='Select and copy the text below.'}};
render();
</script></body></html>"""


if __name__ == "__main__":
    main((sys.argv[1], int(sys.argv[2])))

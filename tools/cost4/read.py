"""COST-4 F: his read of 20 moves, each with a board that steps through its lines (EXPLANATIONS.md "COST-4", V8). No engine. The run
ends here.

    python tools/cost4/read.py > review/scratch/cost4/read.set.txt   # writes .work/design/reads/COST-4-read.html, review/reads/COST-4-read.md

The 20: half B, his moves with a COST-4 sentence: middlegame mistakes 8, good moves 6, missed chances 6; one per game; by the order
sha1("cost4-item:" + game id + ":" + ply + ":" + set). None a marker saw: no game of COST-4's sets (its markers' rounds), no move any
earlier round showed (`common.seen_items`), and no game a checker's answer names (`common.checker_games`); games of COST-1 to COST-3 give
their other moves (EXPLANATIONS.md "COST-4 D": half B's unseen games were spent). The middlegame mistakes missed COST-4's bar: they are
in the read, marked "not in the app" (V8); with none left in half B outside COST-4's games, theirs may come from the games of COST-4's
markers' sets (never a move a round showed), and half B held 5: the other 3 come from half A by the same order, marked so (both
decided, for the owner to confirm). Each card: the board stepping through each line (as gen_cost1_stepper.py: arrows and
Home/End, the moves the new text names marked; a good move's second-best line too), today's card beside the new one; his answers true
(ok / partly / wrong), better than today's (yes / no), a note, kept in the browser across a reload; "Copy my answers". His bars: 18 of 20
ok, 15 of 20 better. Checked headless in Chromium and WebKit by tools/cost4/read_check.cjs.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402

from collections import Counter  # noqa: E402

from tools.cost1 import read as RD1  # noqa: E402
from tools.cost4 import common as C  # noqa: E402
from zugzwang.core.cost import cards1 as CA1  # noqa: E402
from zugzwang.core.cost import reason as RS  # noqa: E402

STORE = "cost4-read-v1"
SET_FILE = "read.set.txt"
WANT = {"M": 8, "G": 6, "C": 6}
ORDER = {"M": 0, "G": 1, "C": 2}
QUESTION = ("Each card is a move from one of your games, with today's card and the new COST-4 text. The new text names the tactic behind "
            "the material, the move's own immediate cost first; a good move against the next best move; a missed chance with their "
            "mistake and the move that punishes it. Step through each line on its board. For each card: is the new text true (ok, "
            "partly, wrong), and is it better than today's (yes, no)? Add a note where you like. \"You\" is you. The new card is what "
            "the app would show: today's card, where there is one, then the new text after it.")
KIND_WORDS = {"M": "your middlegame mistake", "C": "a missed chance (their move before it was a mistake)", "G": "your good move"}
NOT_IN_APP = {"M": "Not in the app: middlegame mistakes missed COST-4's bar (31 of 40 the real reason)."}
LINE_NAMES = {"punish": "The punishment", "missed": "The line you missed", "own": "The line", "second": "The next best"}
LINE_SUBS = {"punish": "your move, then the engine's best line for both sides",
             "missed": "the engine's best line from the position before your move", "own": "your move, then the engine's best line",
             "second": "the second-best stored line from the position before your move"}
LINK = RD1.link


def new_for(k: str, it: dict) -> str:
    return " ".join(RS.sentences(it, k))


def draw() -> tuple[list[tuple[str, dict]], dict]:
    """Half B, none a marker saw (see the module's text), one per game, by the item order; each with a COST-4 sentence."""
    items = list(C.items())
    known = {it["key"] for it in items}
    checked = C.checker_games(known)
    excl_games = C.cost4_games(SET_FILE) | checked
    excl_items = C.seen_items(SET_FILE)
    cands, half_a = [], []
    for it in items:
        if (it["key"], it["ply"]) in excl_items or it["key"] in checked:
            continue
        if C.half(it["key"]) != 1:
            # decided, for the owner to confirm: half B held 5 middlegame mistakes no round showed; the rest from half A by the same
            # order (below the bar and not in the app either way)
            if "M" in RS.sets_of(it):
                half_a.append((C.item_order(it["key"], it["ply"], "M"), "M", it))
            continue
        for k in RS.sets_of(it):
            # decided, for the owner to confirm: the middlegame mistakes (below the bar, "not in the app") may come from the games of
            # COST-4's markers' sets (their other moves): half B held no other (one found)
            if k in WANT and (k == "M" or it["key"] not in excl_games):
                cands.append((C.item_order(it["key"], it["ply"], k), k, it))
    cands.sort(key=lambda x: x[0])
    have, used, got = Counter(), set(), []
    for want_k in ("C", "G", "M"):                      # the scarcest first
        for _o, k, it in cands:
            if k != want_k or have[k] >= WANT[k] or it["key"] in used or not new_for(k, it):
                continue
            have[k] += 1
            used.add(it["key"])
            got.append((k, it))
    for _o, k, it in sorted(half_a, key=lambda x: x[0]):
        if have["M"] >= WANT["M"]:
            break
        if it["key"] in used or not new_for("M", it):
            continue
        have["M"] += 1
        used.add(it["key"])
        it["_half_a"] = True
        got.append(("M", it))
    got.sort(key=lambda x: (ORDER[x[0]], C.item_order(x[1]["key"], x[1]["ply"], x[0])))
    return got, {"games": len(excl_games), "items": len(excl_items)}


def steps(root: str, ucis: list[str]) -> tuple[list[str], list[dict]]:
    b = chess.Board(root)
    labels, st = [], [{"fen": b.board_fen(), "from": None, "to": None, "chk": None}]
    for u in ucis:
        m = chess.Move.from_uci(u)
        n = b.fullmove_number
        labels.append(f"{n}. {b.san(m)}" if b.turn == chess.WHITE else f"{n}... {b.san(m)}")
        b.push(m)
        st.append({"fen": b.board_fen(), "from": chess.square_name(m.from_square), "to": chess.square_name(m.to_square),
                   "chk": chess.square_name(b.king(b.turn)) if b.is_check() else None})
    return labels, st


def named_moves(text: str) -> list[str]:
    return sorted(set(re.findall(r"\b\d+\.(?:\.\.)? [^\s,.;:)]+", text or "")))


def card_data(k: str, it: dict, new: str) -> dict:
    roles = ("own", "second") if k == "G" else (("missed", "punish") if k == "C" else ("punish", "missed"))
    lines = []
    for r in roles:
        lj = it.get("second") if r == "second" else it["lines"].get(r)
        if lj is None or not lj["ucis"]:
            continue
        labels, st = steps(lj["root"], lj["ucis"])
        lines.append({"name": LINE_NAMES[r], "sub": LINE_SUBS[r], "labels": labels, "steps": st})
    return {"flip": chess.Board(it["fen"]).turn == chess.BLACK, "lines": lines, "named": named_moves(new)}


def card_html(i: int, k: str, it: dict, new: str) -> str:
    esc = lambda t: html.escape(t or "", quote=True)  # noqa: E731
    radios = lambda q, vals: "".join(  # noqa: E731
        f'<label class="opt"><input type="radio" name="{q}-{i}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)
    prev = (" · half A" if it.get("_half_a") else "") + (f" · after their {esc(CA1.move_label(it['prev_fen'], it['prev_uci']))} ({esc(it['prev_label'])})"
            if k == "C" or ("C" in it["kinds"] and k == "M") else "")
    url = LINK(it["key"])
    today = f'<div class="bt">{esc(it.get("today") or "(no card)")}</div>'
    newlab = "With COST-4" + (f' <span class="nia">{esc(NOT_IN_APP[k])}</span>' if k in NOT_IN_APP else "")
    return f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{esc(CA1.move_label(it["fen"], it["uci"]))}</span><span class="meta">{esc(KIND_WORDS[k])} ({esc(it["label"])}), {esc(it["phase"])}{prev} ·
{f'<a href="{esc(url)}" target="_blank" rel="noopener">game</a>' if url else "a game played in the app"}, ply {it["ply"]}</span></header>
<div class="stp"><div class="tabs" role="tablist"></div><div class="sub"></div><div class="wrap">
<div class="bd" tabindex="0" aria-label="Board: click it, then use the arrow keys"></div><div class="side">
<div class="nav"><button type="button" data-k="s" aria-label="Start">|&lsaquo;</button><button type="button" data-k="b" aria-label="Back">&lsaquo;</button>
<button type="button" data-k="f" aria-label="Forward">&rsaquo;</button><button type="button" data-k="e" aria-label="End">&rsaquo;|</button><span class="pos"></span></div>
<div class="mvs"></div><div class="key">Click the board, then use &larr; &rarr;. A move with a purple border is one the new text names.</div></div></div></div>
<div class="two"><div class="box"><div class="bl">Today's card</div>{today}</div>
<div class="box new"><div class="bl">{newlab}</div><div class="bt">{esc(new)}</div></div></div>
<div class="qs"><div class="qrow"><span class="ql">Is the new text true?</span>{radios("t", ("ok", "partly", "wrong"))}</div>
<div class="qrow"><span class="ql">Better than today's?</span>{radios("b", ("yes", "no"))}</div>
<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>'''




def main() -> int:
    got, excl = draw()
    rows = [(i + 1, k, it, new_for(k, it)) for i, (k, it) in enumerate(got)]
    data = {str(i): card_data(k, it, new) for i, k, it, new in rows}
    key = "\n".join(f"{i}\t{it['key']}\t{it['ply']}\t{k}" for i, k, it, _n in rows)
    page = (PAGE.replace("{CARDS}", "".join(card_html(i, k, it, new) for i, k, it, new in rows)).replace("{N}", str(len(rows)))
            .replace("{QUESTION}", html.escape(QUESTION)).replace("{KEY}", json.dumps(key)).replace("{STORE}", STORE)
            .replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    out = C.MAIN / ".work" / "design" / "reads" / "COST-4-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    md = ["# COST-4: his read, 20 moves (2026-12-09)", "",
          "**For the owner; nothing here is in the app.** " + QUESTION.replace('\\"', '"') + " The page, with a board that steps "
          "through each line and the answers kept across a reload: ~/zugzwang/.work/design/reads/COST-4-read.html (\"Copy my answers\"). "
          "Your games, half B, no move and no game a COST-4 marker saw. Your bars: 18 of 20 ok, 15 of 20 better. The middlegame "
          "mistakes are marked: they missed COST-4's bar and are not in the app.", "",
          "| # | your move | kind | phase | today's card | new | true | better | note |", "|---|---|---|---|---|---|---|---|---|"]
    for i, k, it, new in rows:
        mv = CA1.move_label(it["fen"], it["uci"])
        url = LINK(it["key"])
        today = it.get("today") or "(no card)"
        nia = (" (not in the app)" if k in NOT_IN_APP else "") + (" (half A)" if it.get("_half_a") else "")
        md.append(f"| {i} | {f'[{mv}]({url})' if url else mv} (ply {it['ply']}) | {KIND_WORDS[k]} ({it['label']}){nia} | {it['phase']} | "
                  f"{today} | {new} |  |  |  |")
    (C.ROOT / "review" / "reads").mkdir(parents=True, exist_ok=True)
    (C.ROOT / "review" / "reads" / "COST-4-read.md").write_text("\n".join(md) + "\n")
    print(f"# COST-4 F (2026-12-09): his read, {len(rows)} moves (half B, and half A for the middlegame mistakes half B lacked; no game of COST-4's sets or a checker's ({excl['games']}), no "
          f"move an earlier round showed ({excl['items']}); one per game; order sha1(\"cost4-item:\" + game + ply + set)): "
          + ", ".join(f"{k} {n}" for k, n in sorted(Counter(k for _i, k, _it, _n in rows).items()))
          + "; the page .work/design/reads/COST-4-read.html, review/reads/COST-4-read.md")
    for i, k, it, _n in rows:
        print(f"{i} {it['key']} ply {it['ply']} {k} {it['phase']}" + (" half-A" if it.get("_half_a") else ""))
    return 0


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>COST-4: your read</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:820px;margin:0 auto;padding:28px 20px 200px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 12px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:16px;font-weight:600}.meta{color:var(--mut);font-size:12.5px}a{color:var(--acc)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}@media(max-width:620px){.two{grid-template-columns:1fr}}
.box{background:#18191C;border:1px solid var(--line);border-radius:8px;padding:8px 10px}.box.new{border-color:#4B4BB0}
.bl,.bl2{color:var(--mut);font-size:12px;margin-bottom:4px}.bl2{margin-top:8px}.bt{font-size:14.5px;overflow-wrap:anywhere}
.qs{margin-top:12px}.qrow{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 8px}.ql{color:var(--mut);font-size:12.5px;min-width:190px}
label.opt{display:inline-flex;gap:5px;align-items:center;cursor:pointer}
textarea{width:100%;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:13px -apple-system,system-ui,sans-serif}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:820px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}
.q{color:var(--mut);font-size:12.5px}#out{display:none;margin-top:8px;font:12.5px ui-monospace,monospace}
.stp{margin:10px 0 4px}.stp .tabs{display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap}.stp .tabs button{background:none;border:1px solid var(--line);color:var(--mut);border-radius:6px;padding:4px 10px;font:inherit;cursor:pointer}
.stp .tabs button[aria-selected=true]{color:var(--txt);border-color:var(--acc);background:rgba(123,123,240,.12)}
.stp .sub{color:var(--mut);font-size:12px;margin:-2px 0 8px}
.stp .wrap{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap}
.stp .bd{width:336px;height:336px;display:grid;grid-template-columns:repeat(8,1fr);grid-template-rows:repeat(8,1fr);border-radius:4px;overflow:hidden;outline:none;flex:none}
.stp .bd:focus-visible{box-shadow:0 0 0 2px var(--acc)}
.stp .sq{position:relative;display:flex;align-items:center;justify-content:center;font-size:34px;line-height:1;font-family:"Apple Symbols","Segoe UI Symbol","Noto Sans Symbols 2",sans-serif}
.stp .l{background:#D9D5CC}.stp .d{background:#8F897D}.stp .l.hl{background:#E2D7A6}.stp .d.hl{background:#ADA073}.stp .chk{box-shadow:inset 0 0 0 3px #F87171}
.stp .w{color:#fff;text-shadow:0 0 1px #16171A,0 1px 0 #16171A,0 -1px 0 #16171A,1px 0 0 #16171A,-1px 0 0 #16171A}.stp .k{color:#16171A}
.stp .co{position:absolute;font-size:9px;font-weight:600;font-family:system-ui,sans-serif}.stp .co.r{left:3px;top:2px}.stp .co.f{right:3px;bottom:1px}
.stp .side{flex:1;min-width:240px}.stp .nav{display:flex;gap:6px;align-items:center;margin-bottom:8px}.stp .nav button{width:34px;height:30px;background:none;border:1px solid var(--line);color:var(--txt);border-radius:6px;cursor:pointer;font:inherit}
.stp .pos{color:var(--mut);font-size:12px;margin-left:6px}.stp .mvs{display:flex;flex-wrap:wrap;gap:4px}
.stp .mvs button{background:none;border:1px solid transparent;color:var(--txt);border-radius:5px;padding:2px 6px;font:inherit;font-size:13px;cursor:pointer}
.stp .mvs button.cur{background:#2A2B30;border-color:#45464E;font-weight:600}.stp .mvs button.nm{border-color:var(--acc)}
.stp .key{color:var(--mut);font-size:12px;margin-top:8px}
.nia{display:block;color:#F0B37B;font-size:12px;margin-top:2px}
</style></head><body><main><h1>Your read (COST-4)</h1>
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
 c.querySelectorAll('.qs input').forEach(i=>i.addEventListener('change',()=>{save();tally();}));
 c.querySelector('.note').addEventListener('input',()=>{save();});});
document.getElementById('copy').addEventListener('click',async()=>{const s=cards.map(state);
const clean=t=>t.replace(/[\t\r\n]+/g,' ').trim();
const lines=s.map(x=>x.id+'\t'+(x.t||'-')+'\t'+(x.b||'-')+'\t'+clean(x.note));
const txt='COST-4 read v1 ({N} moves; id, true, better than today, note)\n'+lines.join('\n')+'\nkey\n'+KEY;
const ta=document.getElementById('out');ta.value=txt;ta.style.display='block';
try{await navigator.clipboard.writeText(txt);document.getElementById('msg').textContent='Copied.';}catch(e){ta.select();document.getElementById('msg').textContent='Select and copy the text below.';}});
tally();
(function(){const D=__DATA__;const SYM={k:'♚',q:'♛',r:'♜',b:'♝',n:'♞',p:'♟︎'};
function grid(fen){const g=[];fen.split('/').forEach(r=>{const row=[];for(const ch of r){if(/\d/.test(ch)){for(let i=0;i<+ch;i++)row.push(null);}else row.push(ch);}g.push(row);});return g;}
function sqName(f,r){return 'abcdefgh'[f]+(r+1);}
function mount(card){const d=D[card.dataset.id];if(!d||!d.lines.length)return;const host=card.querySelector('.stp');let li=0,at=0;
 const tabs=host.querySelector('.tabs'),sub=host.querySelector('.sub'),bd=host.querySelector('.bd'),mvs=host.querySelector('.mvs'),pos=host.querySelector('.pos');
 d.lines.forEach((ln,i)=>{const b=document.createElement('button');b.type='button';b.textContent=ln.name;b.setAttribute('role','tab');b.onclick=()=>{li=i;at=0;draw();};tabs.appendChild(b);});
 function draw(){const ln=d.lines[li];[...tabs.children].forEach((b,i)=>b.setAttribute('aria-selected',String(i===li)));sub.textContent=ln.sub;
  const st=ln.steps[at],g=grid(st.fen);bd.innerHTML='';
  for(let row=0;row<8;row++)for(let col=0;col<8;col++){const f=d.flip?7-col:col,r=d.flip?row:7-row;const p=g[7-r][f];const name=sqName(f,r);
   const c=document.createElement('div');c.className='sq '+((f+r)%2===0?'d':'l')+((name===st.from||name===st.to)?' hl':'');
   if(p){c.innerHTML='<span class="'+(p===p.toUpperCase()?'w':'k')+'">'+SYM[p.toLowerCase()]+'</span>';}
   if(st.chk===name)c.classList.add('chk');
   const lc=(f+r)%2===0?'#D9D5CC':'#8F897D';
   if(col===0)c.insertAdjacentHTML('beforeend','<span class="co r" style="color:'+lc+'">'+(r+1)+'</span>');
   if(row===7)c.insertAdjacentHTML('beforeend','<span class="co f" style="color:'+lc+'">'+'abcdefgh'[f]+'</span>');
   bd.appendChild(c);}
  mvs.innerHTML='';ln.labels.forEach((lab,i)=>{const b=document.createElement('button');b.type='button';b.textContent=lab;
   if(i+1===at)b.className='cur';if(d.named.includes(lab))b.classList.add('nm');b.onclick=()=>{at=i+1;draw();};mvs.appendChild(b);});
  pos.textContent=at===0?'start: before the move':('after '+ln.labels[at-1]+' ('+at+' of '+ln.labels.length+')');}
 const go=k=>{const n=d.lines[li].labels.length;at=k==='s'?0:k==='e'?n:Math.max(0,Math.min(n,at+(k==='b'?-1:1)));draw();};
 host.querySelectorAll('.nav button').forEach(b=>b.onclick=()=>{go(b.dataset.k);bd.focus();});
 bd.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'){go('b');e.preventDefault();}else if(e.key==='ArrowRight'){go('f');e.preventDefault();}
  else if(e.key==='Home'){go('s');e.preventDefault();}else if(e.key==='End'){go('e');e.preventDefault();}});
 draw();}
cards.forEach(mount);})();
</script></body></html>"""


if __name__ == "__main__":
    sys.exit(main())

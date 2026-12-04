"""EFFECTS-2B F: the final read of 20 lines (EVAL.md "EFFECTS-2, part two", "F"). No engine. The run ends here.

    python tools/effects2/read2b.py          # after choose.py read: .work/design/reads/EFFECTS-2-read.html, review/reads/EFFECTS-2-read.md

The 20 lines (`choose.py read`, .work/effects2/read2b.key.jsonl): the kept selector's lines from half B, his games (source owner or his;
every form), at least one effect, no game any marker, labeller or page saw, one per game, in the order of sha1("effects2b-read:" + key + ":"
+ ply + ":" + form). Each card: the board before and after, the move, the engine's line (the stored line, 12 plies) and the line as it would
read in Review ("{move} {line}."). His answers: true (ok / partly / wrong), worth showing as written (yes / no), a note; the page keeps them
in the browser (localStorage) across a reload, and "Copy my answers" copies one line per item and the key. His bars: 18 of 20 ok, 15 of 20
worth showing. The page checked headless in Chromium and WebKit by tools/effects2/read2b_check.cjs.
"""
from __future__ import annotations

import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import chess.svg  # noqa: E402

from tools.effects1 import common as E1  # noqa: E402
from tools.effects1 import marks as MK1  # noqa: E402
from tools.effects1 import read as R1  # noqa: E402
from tools.effects2 import common as E  # noqa: E402

STORE = "effects2b-read-v1"
QUESTION = ("Each card is a move from one of your games, with the line the app would show under it in Review. For each line: is it "
            "true (ok, partly, wrong), and is it worth showing as written (yes, no)? Add a note where you like. \"Your\" is the side "
            "that moved.")


def rows() -> list[dict]:
    return [json.loads(l) for l in open(E.DATA / "read2b.key.jsonl")]


def write_md(rs: list[dict]):
    md = ["# EFFECTS-2B: the final read, 20 lines (2026-12-04)", "",
          "**For the owner; nothing here is in the app.** " + QUESTION.replace('\\"', '"') + " The page: "
          "~/zugzwang/.work/design/reads/EFFECTS-2-read.html (boards, the three answers, kept across a reload, \"Copy my answers\"). "
          "Your games, half B, none a marker, labeller or page saw. Your bars: 18 of 20 ok, 15 of 20 worth showing.", "",
          "| # | position | the move | the line as in Review | the engine's line | true | worth showing | note |",
          "|---|---|---|---|---|---|---|---|"]
    for r in rs:
        line = MK1.numbered_line(r["fen"], [r["uci"]] + r["stored_after"][:11])
        md.append(f"| {r['id']} | [your game, ply {r['ply']}]({R1.link(r['key'])}) | {r['san']} | {r['sentence']} | {line} |  |  |  |")
    (E1.ROOT / "review" / "reads" / "EFFECTS-2-read.md").write_text("\n".join(md) + "\n")


def write_page(rs: list[dict]):
    esc = lambda t: html.escape(t, quote=True)  # noqa: E731
    secs = []
    for r in rs:
        P = chess.Board(r["fen"])
        mv = chess.Move.from_uci(r["uci"])
        flipped = P.turn == chess.BLACK
        s1 = chess.svg.board(P, arrows=[chess.svg.Arrow(mv.from_square, mv.to_square, color="#5DB85Cdd")], flipped=flipped, size=300,
                             colors=R1.COL, coordinates=True)
        a = P.copy()
        a.push(mv)
        s2 = chess.svg.board(a, flipped=flipped, size=300, colors=R1.COL, coordinates=True, lastmove=mv)
        line = MK1.numbered_line(r["fen"], [r["uci"]] + r["stored_after"][:11])
        i = r["id"]
        radios = lambda q, vals: "".join(  # noqa: E731
            f'<label class="opt"><input type="radio" name="{q}-{i}" value="{v}" data-q="{q}"> {v}</label>' for v in vals)
        secs.append(f'''<section class="card" data-id="{i}"><header><span class="num">{i}</span>
<span class="mv">{esc(r['san'])}</span><span class="meta">your game · <a href="{esc(R1.link(r['key']))}" target="_blank" rel="noopener">game</a>, ply {r['ply']}</span></header>
<div class="boards"><figure>{s1}<figcaption>Before the move (green)</figcaption></figure><figure>{s2}<figcaption>After it</figcaption></figure></div>
<dl><dt>The engine's line</dt><dd>{esc(line)}</dd><dt>The line as it would read in Review</dt><dd class="say">{esc(r['sentence'])}</dd></dl>
<div class="qs"><div class="qrow"><span class="ql">True?</span>{radios("t", ("ok", "partly", "wrong"))}</div>
<div class="qrow"><span class="ql">Worth showing as written?</span>{radios("w", ("yes", "no"))}</div>
<textarea class="note" rows="2" placeholder="A note (optional)"></textarea></div></section>''')
    key = "\n".join(f"{r['id']}\t{r['key']}\t{r['ply']}\t{r['form']}\t{r['uci']}" for r in rs)
    out = E1.MAIN / ".work" / "design" / "reads" / "EFFECTS-2-read.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.replace("{CARDS}", "".join(secs)).replace("{N}", str(len(rs))).replace("{QUESTION}", esc(QUESTION))
                   .replace("{KEY}", json.dumps(key)).replace("{STORE}", STORE))
    return out


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EFFECTS-2B: the final read</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:760px;margin:0 auto;padding:28px 20px 180px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 12px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:16px;font-weight:600}.meta{color:var(--mut);font-size:12.5px}a{color:var(--acc)}
.boards{display:flex;gap:14px;flex-wrap:wrap}figure{margin:0;max-width:300px}figure svg{display:block;width:300px;height:300px;border-radius:4px}
figcaption{color:var(--mut);font-size:12.5px;margin-top:4px}
dl{margin:10px 0}dt{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em;margin-top:8px}dd{margin:2px 0 0}
dd.say{font-size:15px;background:#18191C;border:1px solid var(--line);border-radius:8px;padding:8px 10px}
.qs{margin-top:10px}.qrow{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 8px}.ql{color:var(--mut);font-size:12.5px;min-width:170px}
label.opt{display:inline-flex;gap:5px;align-items:center;cursor:pointer}
textarea{width:100%;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:13px -apple-system,system-ui,sans-serif}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:760px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}
.q{color:var(--mut);font-size:12.5px}
#out{display:none;margin-top:8px;font:12.5px ui-monospace,monospace}
</style></head><body><main><h1>The final read (EFFECTS-2B)</h1>
<p class="lead">{QUESTION} Nothing here is in the app. Your answers stay in this browser if you reload; when you are done, "Copy my answers" and paste the text back.</p>
{CARDS}</main>
<div class="bar"><div class="in"><b id="tally">0 of {N} answered</b><button id="copy">Copy my answers</button><span id="msg" class="q"></span></div>
<div class="in"><textarea id="out" rows="8" readonly></textarea></div></div>
<script>
const KEY={KEY};const STORE='{STORE}';
const cards=[...document.querySelectorAll('.card')];
function load(){try{return JSON.parse(localStorage.getItem(STORE)||'{}');}catch(e){return {};}}
function state(c){const id=c.dataset.id;const t=c.querySelector('input[data-q=t]:checked');const w=c.querySelector('input[data-q=w]:checked');
return {id,t:t?t.value:'',w:w?w.value:'',note:c.querySelector('.note').value};}
function save(){const s={};cards.forEach(c=>{const x=state(c);if(x.t||x.w||x.note)s[x.id]={t:x.t,w:x.w,note:x.note};});
try{localStorage.setItem(STORE,JSON.stringify(s));}catch(e){document.getElementById('msg').textContent='This browser will not keep the answers; copy them before you close it.';}}
function tally(){document.getElementById('tally').textContent=cards.map(state).filter(x=>x.t&&x.w).length+' of {N} answered';}
const saved=load();
cards.forEach(c=>{const v=saved[c.dataset.id];if(v){if(v.t){const r=c.querySelector('input[data-q=t][value="'+v.t+'"]');if(r)r.checked=true;}
 if(v.w){const r=c.querySelector('input[data-q=w][value="'+v.w+'"]');if(r)r.checked=true;}c.querySelector('.note').value=v.note||'';}
 c.querySelectorAll('input').forEach(i=>i.addEventListener('change',()=>{save();tally();}));
 c.querySelector('.note').addEventListener('input',()=>{save();});});
document.getElementById('copy').addEventListener('click',async()=>{const s=cards.map(state);
const clean=t=>t.replace(/[\t\r\n]+/g,' ').trim();
const lines=s.map(x=>x.id+'\t'+(x.t||'-')+'\t'+(x.w||'-')+'\t'+clean(x.note));
const txt='EFFECTS-2B read v1 ({N} lines; id, true, worth showing, note)\n'+lines.join('\n')+'\nkey\n'+KEY;
const ta=document.getElementById('out');ta.value=txt;ta.style.display='block';
try{await navigator.clipboard.writeText(txt);document.getElementById('msg').textContent='Copied.';}catch(e){ta.select();document.getElementById('msg').textContent='Select and copy the text below.';}});
tally();
</script></body></html>"""


def main() -> int:
    rs = rows()
    write_md(rs)
    out = write_page(rs)
    print(f"# EFFECTS-2B F (2026-12-04): the final read, {len(rs)} lines; the page {out.relative_to(E1.MAIN)}, review/reads/EFFECTS-2-read.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

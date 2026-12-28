"""EFFECTS-2 D: his ticks page (EVAL.md "EFFECTS-2", "D"). No engine.

    python tools/effects2/ticks.py <passing sets, comma-separated>   # e.g. N1,N2,N3,N4,N5,N6,G1,G2,G3,G4,G5,W1

The sample: his games (source "owner" or "his"; every form) on half A, a move with at least one effect that passed C; none from a game any
markers' round saw (EVAL-0's, EFFECTS-1's, EFFECTS-2's: games left out whole); one per game; in the order of sha1("effects2-ticks:" + key
+ ":" + ply + ":" + form). 100 moves; the 25 with the smallest sha1("effects2-split:" + key + ":" + ply + ":" + form) teach, the other 75
are held back; moves the growth rule adds are held back. If the held-back moves' effects number under 150, 10 more moves (the next in the draw's order) at a time until they
reach 150, at most 130 moves in all. Writes .work/design/reads/EFFECTS-2-ticks.html, review/reads/EFFECTS-2-ticks.md,
review/scratch/effects2/ticks.set.txt (the key), .work/effects2/ticks.key.jsonl.

An effect is shown when it passed C: a new effect when its set (N1-N6) passed; EFFECTS-1's effects (its six families passed EFFECTS-1 D)
when every fixed class it falls in (G1-G5, W1) passed, and W2's renamed phrase when N2 passed.
"""
from __future__ import annotations

import html
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import chess.svg  # noqa: E402

from tools.effects1 import common as E1  # noqa: E402
from tools.effects1 import marks as MK1  # noqa: E402
from tools.effects1 import read as R1  # noqa: E402
from tools.effects2 import common as E  # noqa: E402
from tools.effects2 import effects as EF  # noqa: E402

N, TEACH, MIN_HELD, STEP, MAX_N = 100, 25, 150, 10, 130
QUESTION = ("For each move, tick the effects you would include in the move's line, and star the main one (or tick \"none\"). "
            "The question is whether to include it, not whether it is the best thing to say (your words: sentences get judged on "
            "\"whether including\" rather than the best thing to say). The line can say several effects, the main one first.")


def shown(e: dict, ok: set[str]) -> bool:
    if e["tag"].startswith("N"):
        return e["tag"] in ok
    cls = [("N2" if c == "W2" else c) for c in e["classes"]]
    return all(c in ok for c in cls)


def seen_games() -> set[str]:
    out = set()
    for p in (E1.EVAL0 / "effect_marks.key.jsonl", E1.DATA / "worth_marks.key.jsonl", E1.DATA / "remark.key.jsonl",
              E1.DATA / "judge.key.jsonl", E.DATA / "marks.key.jsonl", E.DATA / "marks2.key.jsonl"):
        if p.exists():
            out |= {json.loads(l)["key"] for l in open(p)}
    for l in open(E1.ROOT / "review" / "scratch" / "effects1" / "read.set.txt"):
        if not l.startswith("#"):
            out.add(l.split("\t")[2])
    return out


def draw(ok: set[str]):
    d = EF.load()
    seen = seen_games()
    pool = []
    for n in range(len(d["i"])):
        if d["half"][n] != 0 or d["source"][n] not in ("owner", "his"):
            continue
        key, ply, form = d["keys"][n]
        if key in seen:
            continue
        effs = [e for e in d["effects"][n] if shown(e, ok)]
        if effs:
            pool.append((E.sha(f"effects2-ticks:{key}:{ply}:{form}"), n, effs))
    pool.sort()
    picked, games = [], set()
    for _, n, effs in pool:
        key = d["keys"][n][0]
        if key in games:
            continue
        games.add(key)
        picked.append((n, effs))
        if len(picked) >= MAX_N:
            break

    def teaching(sel):
        order = sorted(sel, key=lambda x: E.sha("effects2-split:" + ":".join(map(str, d["keys"][x[0]]))))
        return {x[0] for x in order[:TEACH]}

    teach = teaching(picked[:N])                       # the 25 teach from the first 100; moves added by the growth rule are held back
    size = N
    while True:
        sel = picked[:size]
        held = sum(len(effs) for n, effs in sel if n not in teach)
        if held >= MIN_HELD or size + STEP > MAX_N or size >= len(picked):
            break
        size += STEP
    return d, sel, teach, held, len(pool)


def main() -> int:
    ok = {s for s in sys.argv[1].split(",") if s}
    d, sel, teach, held, pool = draw(ok)
    items = {}
    want = {d["keys"][n] for n, _ in sel}
    for l in open(E1.EVAL0 / "moves.jsonl"):
        it = json.loads(l)
        k = (it["key"], it["ply"], it["form"])
        if k in want:
            items[k] = it
    rows = []
    for m, (n, effs) in enumerate(sel, 1):
        it = items[d["keys"][n]]
        rows.append({"id": f"T{m:03d}", "key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"],
                     "uci": it["uci"], "san": it["san"], "role": "teaching" if n in teach else "held back",
                     "effects": [{"tag": e["tag"], "phrase": e["phrase"], "classes": e["classes"], "good": e["good"]} for e in effs],
                     "line": EF.say(d["line"][n]), "stored_after": it["stored_after"]})
    E.DATA.mkdir(parents=True, exist_ok=True)
    with open(E.DATA / "ticks.key.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    E.SCRATCH.mkdir(parents=True, exist_ok=True)
    (E.SCRATCH / "ticks.set.txt").write_text("# id\trole\tsource\tplatform game id\tply\tform\tmove\teffects (tag: phrase)\n" + "".join(
        f"{r['id']}\t{r['role']}\t{r['source']}\t{r['key']}\t{r['ply']}\t{r['form']}\t{r['uci']}\t"
        + " | ".join(f"{e['tag']}: {e['phrase']}" for e in r["effects"]) + "\n" for r in rows))
    write_md(rows)
    write_page(rows)
    nt = sum(r["role"] == "teaching" for r in rows)
    print(f"# EFFECTS-2 D (2026-12-03): the ticks page; sets shown {','.join(sorted(ok))}")
    print(f"his half-A moves with an effect that passed C, none from a game the markers saw: {pool}; drawn {len(rows)} moves (one per game), "
          f"teaching {nt}, held back {len(rows) - nt}; effects on the page {sum(len(r['effects']) for r in rows)}, on held-back moves {held}")
    print("effects per move: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(len(r['effects']) for r in rows).items())))
    print("effects by tag: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(e['tag'] for r in rows for e in r['effects']).items())))
    print("by form: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r['form'] for r in rows).items())))
    return 0


def write_md(rows):
    md = ["# EFFECTS-2: his ticks, which effects to include (2026-12-03)", "",
          "**For the owner; nothing here is in the app.** " + QUESTION + " The page: ~/zugzwang/.work/design/reads/EFFECTS-2-ticks.html "
          "(boards, tick boxes, a star, \"Copy my answers\"). \"Your\" is the side that moved. His games, half A, none the markers saw.", "",
          "| # | position | the move | its effects (tick the ones to include; star the main one) | the engine's line |", "|---|---|---|---|---|"]
    for r in rows:
        line = MK1.numbered_line(r["fen"], [r["uci"]] + r["stored_after"][:11])   # as the page (D's checker, round 1)
        effs = "<br>".join(f"{k}. {e['phrase']}" for k, e in enumerate(r["effects"], 1))
        md.append(f"| {r['id']} | [his game, ply {r['ply']}]({R1.link(r['key'])}) | {r['san']} | {effs} | {line} |")
    (E1.ROOT / "review" / "reads" / "EFFECTS-2-ticks.md").write_text("\n".join(md) + "\n")


def write_page(rows):
    esc = lambda t: html.escape(t, quote=True)  # noqa: E731
    secs = []
    for r in rows:
        P = chess.Board(r["fen"])
        mv = chess.Move.from_uci(r["uci"])
        flipped = P.turn == chess.BLACK
        s1 = chess.svg.board(P, arrows=[chess.svg.Arrow(mv.from_square, mv.to_square, color="#5DB85Cdd")], flipped=flipped, size=300,
                             colors=R1.COL, coordinates=True)
        a = P.copy()
        a.push(mv)
        s2 = chess.svg.board(a, flipped=flipped, size=300, colors=R1.COL, coordinates=True, lastmove=mv)
        line = MK1.numbered_line(r["fen"], [r["uci"]] + r["stored_after"][:11])
        effs = "".join(
            f'<li data-k="{k}"><label class="inc"><input type="checkbox" class="tick" data-k="{k}"> include it</label>'
            f'<button class="star" data-k="{k}" aria-pressed="false" title="the main one">&#9733;</button>'
            f'<span class="ph">{esc(e["phrase"])}</span></li>' for k, e in enumerate(r["effects"], 1))
        secs.append(f'''<section class="card" data-id="{r['id']}" data-n="{len(r['effects'])}"><header><span class="num">{r['id']}</span>
<span class="mv">{esc(r['san'])}</span><span class="meta">his game · <a href="{esc(R1.link(r['key']))}" target="_blank" rel="noopener">game</a>, ply {r['ply']}</span></header>
<div class="boards"><figure>{s1}<figcaption>Before the move (green)</figcaption></figure><figure>{s2}<figcaption>After it</figcaption></figure></div>
<dl><dt>The engine's line</dt><dd>{esc(line)}</dd></dl>
<p class="q">What the move does: tick the effects to include, star the main one.</p><ul class="effs">{effs}</ul>
<label class="none"><input type="checkbox" class="nonebox"> none of them</label></section>''')
    key = "\n".join(f"{r['id']}\t{'T' if r['role'] == 'teaching' else 'H'}\t{r['key']}\t{r['ply']}\t{r['form']}\t{r['uci']}\t"
                    + " | ".join(f"{k}={e['tag']}" for k, e in enumerate(r["effects"], 1)) for r in rows)
    out = E1.MAIN / ".work" / "design" / "reads" / "EFFECTS-2-ticks.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.replace("{CARDS}", "".join(secs)).replace("{N}", str(len(rows))).replace("{QUESTION}", esc(QUESTION))
                   .replace("{KEY}", json.dumps(key)))


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EFFECTS-2: which effects to include</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3;--star:#E6A23C}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:760px;margin:0 auto;padding:28px 20px 160px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 12px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:16px;font-weight:600}.meta{color:var(--mut);font-size:12.5px}a{color:var(--acc)}
.boards{display:flex;gap:14px;flex-wrap:wrap}figure{margin:0;max-width:300px}figure svg{display:block;width:300px;height:300px;border-radius:4px}
figcaption{color:var(--mut);font-size:12.5px;margin-top:4px}
dl{margin:10px 0}dt{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em}dd{margin:2px 0 0}
.q{color:var(--mut);font-size:12.5px;margin:10px 0 6px}
ul.effs{list-style:none;margin:0;padding:0}ul.effs li{display:flex;align-items:center;gap:10px;padding:6px 8px;border:1px solid var(--line);border-radius:8px;margin:0 0 6px;background:#18191C}
label.inc{white-space:nowrap;color:var(--mut);font-size:12.5px;display:flex;gap:6px;align-items:center}
.star{background:#2A2B30;color:var(--mut);border:1px solid #3F4046;border-radius:7px;padding:2px 8px;cursor:pointer;font:inherit}
.star[aria-pressed=true]{background:var(--star);color:#2b1d05;border-color:var(--star)}
.ph{flex:1}label.none{display:inline-flex;gap:6px;align-items:center;color:var(--mut);font-size:12.5px;margin-top:4px}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:760px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}
textarea{width:100%;margin-top:8px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:12.5px ui-monospace,monospace;display:none}
</style></head><body><main><h1>Which effects to include (EFFECTS-2)</h1>
<p class="lead">{QUESTION} "Your" is the side that moved. Nothing here is in the app. When you are done, "Copy my answers" and paste the text back.</p>
{CARDS}</main>
<div class="bar"><div class="in"><b id="tally">0 of {N} answered</b><button id="copy">Copy my answers</button><span id="msg" class="q"></span></div>
<div class="in"><textarea id="out" rows="8" readonly></textarea></div></div>
<script>
const KEY={KEY};
const cards=[...document.querySelectorAll('.card')];
function state(c){const inc=[...c.querySelectorAll('.tick')].filter(x=>x.checked).map(x=>+x.dataset.k);
const s=c.querySelector('.star[aria-pressed=true]');return {id:c.dataset.id,inc,star:s?+s.dataset.k:0,none:c.querySelector('.nonebox').checked};}
function answered(x){return x.none||x.inc.length>0;}
function tally(){const s=cards.map(state);document.getElementById('tally').textContent=s.filter(answered).length+' of {N} answered';}
cards.forEach(c=>{
 c.querySelectorAll('.tick').forEach(t=>t.addEventListener('change',()=>{if(t.checked)c.querySelector('.nonebox').checked=false;
   else{c.querySelector('.star[data-k="'+t.dataset.k+'"]').setAttribute('aria-pressed','false');}tally();}));
 c.querySelectorAll('.star').forEach(b=>b.addEventListener('click',()=>{const on=b.getAttribute('aria-pressed')!=='true';
   c.querySelectorAll('.star').forEach(x=>x.setAttribute('aria-pressed','false'));
   if(on){b.setAttribute('aria-pressed','true');c.querySelector('.tick[data-k="'+b.dataset.k+'"]').checked=true;c.querySelector('.nonebox').checked=false;}tally();}));
 c.querySelector('.nonebox').addEventListener('change',e=>{if(e.target.checked){c.querySelectorAll('.tick').forEach(t=>t.checked=false);
   c.querySelectorAll('.star').forEach(x=>x.setAttribute('aria-pressed','false'));}tally();});});
const K='zz-effects2-ticks-v1';let st=[];try{st=JSON.parse(localStorage.getItem(K)||'[]')}catch(e){}
st.forEach(x=>{const c=cards.find(y=>y.dataset.id===x.id);if(!c)return;c.querySelectorAll('.tick').forEach(t=>t.checked=x.inc.includes(+t.dataset.k));
 c.querySelectorAll('.star').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.k===x.star)));c.querySelector('.nonebox').checked=x.none;});
const keep=()=>{try{localStorage.setItem(K,JSON.stringify(cards.map(state)))}catch(e){}};document.addEventListener('click',keep);document.addEventListener('change',keep);
document.getElementById('copy').addEventListener('click',async()=>{const s=cards.map(state);
const lines=s.map(x=>x.id+'\t'+(x.none?'none':(x.inc.length?'include '+x.inc.join(','):'-'))+'\t'+(x.star?'main '+x.star:'main -'));
const txt='EFFECTS-2 ticks v1 ({N} moves; in the key, T teaching, H held back)\n'+lines.join('\n')+'\nkey\n'+KEY;
const ta=document.getElementById('out');ta.value=txt;ta.style.display='block';
try{await navigator.clipboard.writeText(txt);document.getElementById('msg').textContent='Copied.';}catch(e){ta.select();document.getElementById('msg').textContent='Select and copy the text below.';}});
tally();
</script></body></html>"""

if __name__ == "__main__":
    sys.exit(main())

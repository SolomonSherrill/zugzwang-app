"""EFFECTS-1 E: the owner's read (EVAL.md "EFFECTS-1", "E: the owner's read"). No engine.

    python tools/effects1/read.py <family,family,...>   # the families that passed D

20 half-B lines from the passing families, none of D's items, one per game, in the order of sha1("effects1-read:" + key + ":" + ply +
":" + form), shared among the families in proportion to their half-B line counts (at least 2 each; largest remainder). D's games are left
out whole, not only D's items (decided item 16). Writes
review/reads/EFFECTS-1-effects.md (an empty verdict column), .work/design/reads/EFFECTS-1-effects.html (the boards, the move, the line as
it would read under the move in Review: "What it does: ..."; ok / partly / wrong; worth saying yes / no; "Copy results") and
review/scratch/effects1/read.set.txt (the keys).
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

from tools.effects1 import common as E  # noqa: E402
from tools.effects1 import fixes as X  # noqa: E402
from tools.effects1 import judge as J  # noqa: E402
from tools.effects1 import marks as MK  # noqa: E402

N = 20
COL = {"square light": "#EBECD0", "square dark": "#779556", "square light lastmove": "#F5F682", "square dark lastmove": "#B9CA43"}


def what_it_does(sentence: str, san: str) -> str:
    """The line as Review would show it under the move: "What it does: gives your knights more safe squares."."""
    body = sentence[len(san) + 1:]
    return "What it does: " + body.replace(" but ", ", but ")


_LINKS: dict[str, str] = {}


def link(key: str) -> str:
    """The game's own Link tag from EVAL-0's copy (live or daily on chess.com); a Lichess sample game's id otherwise."""
    if not _LINKS:
        import re
        import sqlite3
        con = sqlite3.connect(f"file:{E.COPY}?mode=ro", uri=True)
        for ext, pgn in con.execute("SELECT external_id, pgn FROM games"):
            m = re.search(r'\[Link "([^"]+)"\]', pgn or "")
            if m:
                _LINKS[str(ext)] = m.group(1)
        con.close()
    return _LINKS.get(key) or (f"https://lichess.org/{key}" if not key.isdigit() else f"https://www.chess.com/game/live/{key}")


def main() -> int:
    fams = [f for f in sys.argv[1].split(",") if f]
    lines, rule = J.half_b_lines()
    judged = {(s["key"], s["ply"], s["form"]) for s in (json.loads(l) for l in open(E.DATA / "judge.key.jsonl"))}
    judged_games = {k for k, _, _ in judged}
    pool = [s for s in lines if s["family"] in fams and (s["key"], s["ply"], s["form"]) not in judged]
    counts = Counter(s["family"] for s in lines if s["family"] in fams)
    total = sum(counts.values())
    # largest remainder with a floor of 2: each family its whole share (at least 2), then the seats left by the largest remainders
    exact = {f: N * counts[f] / total for f in fams}
    share = {f: max(2, int(exact[f])) for f in fams}
    while sum(share.values()) < N:
        share[max(fams, key=lambda f: (exact[f] - share[f], f))] += 1
    while sum(share.values()) > N:
        share[min((f for f in fams if share[f] > 2), key=lambda f: (exact[f] - share[f], f))] -= 1
    pool.sort(key=lambda s: E.sha(f"effects1-read:{s['key']}:{s['ply']}:{s['form']}"))
    picked, games, got = [], set(), Counter()
    for s in pool:
        if got[s["family"]] >= share[s["family"]] or s["key"] in games or s["key"] in judged_games:
            continue
        picked.append(s)
        games.add(s["key"])
        got[s["family"]] += 1
    md = ["# EFFECTS-1: what a move does, 20 for the owner to read (2026-12-03)", "",
          "**For the owner; nothing here is in the app.** Each line says what the move does to the board, from the families that passed "
          "the markers' round (" + ", ".join(X.FAMILY_NAMES[f] for f in fams) + "), as it would read under the move in Review. "
          "\"Your\" is the side that moved. Drawn from half B (his games and the Lichess sample; seed string effects1-read:, one per game, "
          "no game the markers saw). **His bar: 18 of 20 ok.**", "",
          "**The questions:** is the line true (ok / partly / wrong), and is it worth saying (yes / no)?", "",
          "| # | position | the move | what it does | the engine's line | ok / partly / wrong | worth saying |", "|---|---|---|---|---|---|---|"]
    keys, cards = [], []
    for n, s in enumerate(picked, 1):
        P = chess.Board(s["fen"])
        mv = chess.Move.from_uci(s["uci"])
        line = MK.numbered_line(s["fen"], [s["uci"]] + s["stored_after"][:11])
        who = {"his": "his game", "owner": "his game", "lichess": "a Lichess game"}[s["source"]]
        wid = what_it_does(s["sentence"], s["san"])
        md.append(f"| F{n} | [{who}, ply {s['ply']}]({link(s['key'])}) | {s['san']} | {wid} | {line} | | |")
        keys.append(f"F{n}\t{s['source']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t{s['family']}")
        flipped = P.turn == chess.BLACK
        s1 = chess.svg.board(P, arrows=[chess.svg.Arrow(mv.from_square, mv.to_square, color="#5DB85Cdd")], flipped=flipped, size=300,
                             colors=COL, coordinates=True)
        a = P.copy()
        a.push(mv)
        s2 = chess.svg.board(a, flipped=flipped, size=300, colors=COL, coordinates=True, lastmove=mv)
        cards.append((n, s, wid, line, s1, s2, who))
    (E.ROOT / "review" / "reads").mkdir(parents=True, exist_ok=True)
    (E.ROOT / "review" / "reads" / "EFFECTS-1-effects.md").write_text("\n".join(md) + "\n")
    (E.SCRATCH / "read.set.txt").write_text("# row\tsource\tplatform game id\tply\tform\tmove\tfamily\n" + "\n".join(keys) + "\n")
    esc = lambda t: html.escape(t, quote=True)  # noqa: E731
    secs = [f'''<section class="card" data-n="{n}"><header><span class="num">F{n}</span><span class="mv">{esc(s['san'])}</span>
<span class="meta">{esc(who)} · <a href="{esc(link(s['key']))}" target="_blank" rel="noopener">game</a>, ply {s['ply']} · {esc(X.FAMILY_NAMES[s['family']])}</span></header>
<div class="boards"><figure>{s1}<figcaption>Before the move (green)</figcaption></figure><figure>{s2}<figcaption>After it</figcaption></figure></div>
<div class="review"><span class="mvchip">{esc(s['san'])}</span><p class="wid">{esc(wid)}</p></div>
<dl><dt>The engine's line</dt><dd>{esc(line)}</dd></dl>
<div class="verdict"><span class="q">True?</span><button data-g="v" data-v="ok">OK</button><button data-g="v" data-v="partly">Partly</button><button data-g="v" data-v="wrong">Wrong</button>
<span class="q">Worth saying?</span><button data-g="w" data-v="yes">Yes</button><button data-g="w" data-v="no">No</button>
<input type="text" placeholder="What is off (optional)" maxlength="240"></div></section>''' for n, s, wid, line, s1, s2, who in cards]
    out = E.MAIN / ".work" / "design" / "reads" / "EFFECTS-1-effects.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE.replace("{CARDS}", "".join(secs)).replace("{N}", str(len(picked))))
    print(f"half-B lines from these families {len(pool) + sum(1 for s in lines if s['family'] in fams and (s['key'], s['ply'], s['form']) in judged)}; "
          f"without D's items {len(pool)}; without D's {len(judged_games)} games {sum(1 for s in pool if s['key'] not in judged_games)}")
    print(f"the rule {rule}; wrote review/reads/EFFECTS-1-effects.md and {out} ({len(picked)} rows; by family "
          + ", ".join(f"{X.FAMILY_NAMES[f]} {got[f]}" for f in fams) + "; half-B lines by family "
          + ", ".join(f"{X.FAMILY_NAMES[f]} {counts[f]}" for f in fams) + ")")
    return 0


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EFFECTS-1: what a move does</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3;--part:#E6A23C;--bad:#E5484D}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:760px;margin:0 auto;padding:28px 20px 140px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 12px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:16px;font-weight:600}.meta{color:var(--mut);font-size:12.5px}a{color:var(--acc)}
.boards{display:flex;gap:14px;flex-wrap:wrap}figure{margin:0;max-width:300px}figure svg{display:block;width:300px;height:300px;border-radius:4px}
figcaption{color:var(--mut);font-size:12.5px;margin-top:4px}
.review{display:flex;gap:10px;align-items:flex-start;background:#18191C;border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:12px 0 4px}
.mvchip{background:#2A2B30;border-radius:6px;padding:1px 8px;font-weight:600;white-space:nowrap}.wid{margin:0}
dl{margin:10px 0}dt{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em}dd{margin:2px 0 0}
.verdict{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.q{color:var(--mut);font-size:12.5px}
.verdict button{background:#2A2B30;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 12px;cursor:pointer;font:inherit}
.verdict button[aria-pressed=true][data-v=ok],.verdict button[aria-pressed=true][data-v=yes]{background:var(--ok);color:#0b2620;border-color:var(--ok)}
.verdict button[aria-pressed=true][data-v=partly]{background:var(--part);color:#2b1d05;border-color:var(--part)}
.verdict button[aria-pressed=true][data-v=wrong],.verdict button[aria-pressed=true][data-v=no]{background:var(--bad);color:#fff;border-color:var(--bad)}
.verdict input{flex:1;min-width:180px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 10px;font:inherit}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:760px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}
textarea{width:100%;margin-top:8px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:12.5px ui-monospace,monospace;display:none}
</style></head><body><main><h1>What a move does (EFFECTS-1)</h1>
<p class="lead">Each line says what the move does to the board, as it would read under the move in Review. "Your" is the side that
moved. Mark each: is it true (OK, partly, wrong), and is it worth saying? Then "Copy results". Nothing here is in the app.</p>
{CARDS}</main>
<div class="bar"><div class="in"><b id="tally">0 of {N} marked</b><button id="copy">Copy results</button><span id="msg" class="q"></span></div>
<div class="in"><textarea id="out" rows="8" readonly></textarea></div></div>
<script>
const cards=[...document.querySelectorAll('.card')];
function state(c){const v=c.querySelector('[data-g=v][aria-pressed=true]');const w=c.querySelector('[data-g=w][aria-pressed=true]');
return {n:c.dataset.n,v:v?v.dataset.v:'',w:w?w.dataset.v:'',note:c.querySelector('input').value.trim()};}
function tally(){const s=cards.map(state);const done=s.filter(x=>x.v&&x.w).length;const ok=s.filter(x=>x.v==='ok').length;
document.getElementById('tally').textContent=done+' of {N} marked · ok '+ok;}
cards.forEach(c=>{c.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{
c.querySelectorAll('[data-g='+b.dataset.g+']').forEach(x=>x.setAttribute('aria-pressed','false'));b.setAttribute('aria-pressed','true');tally();}));
c.querySelector('input').addEventListener('input',tally);});
const K='zz-effects1-read-v1';let st=[];try{st=JSON.parse(localStorage.getItem(K)||'[]')}catch(e){}
st.forEach(x=>{const c=cards.find(y=>y.dataset.n===x.n);if(!c)return;for(const g of ['v','w'])if(x[g])c.querySelector('[data-g='+g+'][data-v='+x[g]+']').setAttribute('aria-pressed','true');c.querySelector('input').value=x.note||''});
const keep=()=>{try{localStorage.setItem(K,JSON.stringify(cards.map(state)))}catch(e){}};document.addEventListener('click',keep);document.addEventListener('input',keep);
document.getElementById('copy').addEventListener('click',async()=>{const s=cards.map(state);
const txt='EFFECTS-1 read\\n'+s.map(x=>'F'+x.n+'\\t'+(x.v||'-')+'\\t'+(x.w||'-')+'\\t'+x.note).join('\\n');
const ta=document.getElementById('out');ta.value=txt;ta.style.display='block';
try{await navigator.clipboard.writeText(txt);document.getElementById('msg').textContent='Copied.';}catch(e){ta.select();document.getElementById('msg').textContent='Select and copy the text below.';}});
tally();
</script></body></html>"""

if __name__ == "__main__":
    sys.exit(main())

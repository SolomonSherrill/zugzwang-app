"""BRIL-5 his read (BRILLIANT.md "BRIL-5", Q13): one page, three sections (D, M, X), and the key apart.

Reads changed.jsonl (measure.py), the cached depth-22 searches and this run's own copy. Seed 20261226. The page names no game; the key does.

    python tools/bril5/read.py      -> .work/design/reads/BRIL-5-read.html, review/reads/BRIL-5-key.md"""
from __future__ import annotations

import html
import json
import math
import random
import sys

from common import MAIN, OUT, ROOT, WORK, Deep, chess
from data import his, lichess, show

sys.path.insert(0, str(ROOT))
from tools.bril4 import read as B4  # noqa: E402  (the board, its styles, walk)
from zugzwang.core import labelling as L  # noqa: E402
from zugzwang.core.move_effects.features import king_zone  # noqa: E402

from cause_pgn import FEN as RETI_FEN  # noqa: E402
from reti import labels as reti_labels  # noqa: E402

SEED = 20261226
HTML = MAIN / ".work" / "design" / "reads" / "BRIL-5-read.html"
KEY = ROOT / "review" / "reads" / "BRIL-5-key.md"
SECTIONS = {
    "D": ("D. A move better than the engine's best", "The review's search (depth 14, about 7 moves each) put another move first. A deeper one (depth 22, about 11 moves each) "
          "scores the move played higher: by at least 2 points of winning chances, sometimes no more than that, or it mates and the other move doesn't. The rule "
          "then calls it best, or brilliant or great if it earns that. Is the <b>new label</b> right?"),
    "M": ("M. A piece left hanging to threaten mate", "Another piece can be taken (red square), but the move also threatens mate in one, and taking the piece doesn't work. The rule can't tell "
          "whether you meant it: some of these are recaptures or a king stepping out of check. Is the move brilliant?"),
    "X": ("X. The exchange given up for an attack", "A rook is given up for a knight or a bishop, and each of the side's next two moves gives check, attacks a square by the king (marked blue) or opens "
          "a line to one. That is all the rule asks of the attack, so it may be a small one. Is the move brilliant?"),
}
D = Deep()


def white_score(s, white: bool) -> str:
    return "not searched" if s is None else B4.score_white(s[0], s[1], white) if s[1] != 0 else "checkmate"


def line(name, fen, ucis, score, played) -> dict:
    sans, fens, last = B4.walk(fen, ucis)
    return {"name": name, "played": played, "sans": sans, "fens": fens, "last": last, "score": score}


def item(r: dict, runs: dict) -> dict:
    white = " w " in r["fen"]
    fen, uci = r["fen"], r["uci"]
    deep = lambda *u: D.cache.get(L._fen_after(fen, *u), {}).get("pv", [])
    shown = []
    if r["rule"] == "D":
        shown = [line("The move played, looked at deeper", fen, [uci, *deep(uci)][:14], white_score(r["deep_played"], white), True),
                 line("The engine's best move, looked at deeper", fen, [r["best"], *deep(r["best"])][:14], white_score(r["deep_best"], white), False)]
    else:
        run = runs[(r["who"] == "sample", r["key"], r["run"])]
        ma = run.plies[r["i"]]
        own = L.nearly_best_line(ma)
        others = [ln for ln in ma.lines if ln["uci"][0] != uci]
        me = next((ln for ln in ma.lines if ln["uci"][0] == uci), None)
        shown.append(line("The move played, the engine's line", fen, own, white_score((me["cp"], me["mate"]) if me else r["before"], white), True))
        for cap in r.get("hanging", []):
            after = chess.Board(L._fen_after(fen, uci, cap))
            mate = next((m for m in after.legal_moves if _mates(after, m)), None)
            tail, sc = ([mate.uci()], "checkmate") if mate else (deep(uci, cap), white_score(D(after.fen()), white))
            shown.append(line("If the piece is taken", fen, [uci, cap, *tail][:14], sc, False))
        if others:
            shown.append(line("The best other move", fen, others[0]["uci"], white_score((others[0]["cp"], others[0]["mate"]), white), False))
    b = chess.Board(fen)
    if r["rule"] == "X":                    # the king's squares move with him
        for s in shown:
            s["marks"] = [[chess.square_name(q) for q in chess.scan_forward(king_zone(chess.Board(f), not b.turn))] for f in s["fens"]]
    marks = {"M": sorted({c[2:4] for c in r.get("hanging", [])})}
    return {"rule": r["rule"], "move": r["san"].replace("... ", "...").replace(". ", "."), "flipped": not white, "lines": shown, "marks": marks.get(r["rule"], []), "old": r["old"], "new": r["new"],
            "who": {"his": "You", "opponent": "Your opponent", "sample": "A player on Lichess", "public": "Réti, Vienna 1910"}[r["who"]], "mover": "White" if white else "Black",
            "rating": r["rating"], "phase": r["phase"], "before": white_score(r["before"], white), "after": white_score(r["after"], white),
            "deep": white_score(r["deep_played"], white), "key": r}


def _mates(board, m) -> bool:
    board.push(m)
    try:
        return board.is_checkmate()
    finally:
        board.pop()


def reti() -> dict:
    off, on, played, best = reti_labels(D)
    return {"rule": "D", "key": "public", "run": 0, "ply": 16, "i": 0, "san": "9. Qd8+", "fen": RETI_FEN, "uci": "d3d8", "best": "d1e1", "old": off,
            "new": on, "before": [89, None], "after": [None, 2], "who": "public", "phase": "opening", "rating": None,
            "deep_played": played, "deep_best": best, "counted": True}


def pick(rule: str, rows: list[dict], named: set) -> list[dict]:
    """A seeded 20 (all when fewer), his named moves among them, then a seeded order; X keeps both of its reasons."""
    rng = random.Random(f"{SEED}:{rule}")
    rows = sorted(rows, key=lambda r: (r["key"], r["ply"]))
    first = [r for r in rows if (r["key"], r["ply"]) in named]
    rest = [r for r in rows if r not in first]
    if rule == "X":
        for why in ("mate", "king"):
            pool = [r for r in rest if r.get("why") == why]
            if pool and not any(r.get("why") == why for r in first):
                first.append(rng.choice(pool))
        rest = [r for r in rest if r not in first]
    want = 19 if rule == "D" else 20
    got = first + rng.sample(rest, min(max(want - len(first), 0), len(rest)))
    rng.shuffle(got)
    return got


def bar(rule: str, n: int) -> int | None:
    return None if rule == "D" else 12 if n >= 20 else math.ceil(0.6 * n - 1e-9)


def main(named: set) -> None:
    changed = json.loads((OUT / "changed.jsonl").read_text())
    rows = changed["his"] + changed.get("lichess", [])
    newest = {(r.key, r.run_id) for r in his(WORK / "relabel.db")}
    rows = [r for r in rows if r["who"] == "sample" or (r["key"], r["run"]) in newest]          # a game analysed twice is shown once
    chosen = {"D": [reti()] + pick("D", [r for r in changed["his"] if r["rule"] == "D" and (r["key"], r["run"]) in newest], named),
              "M": pick("M", [r for r in rows if r["rule"] == "M"], named), "X": pick("X", [r for r in rows if r["rule"] == "X"], named)}
    need = {(r["who"] == "sample", r["key"], r["run"]) for v in chosen.values() for r in v}
    runs = {(False, x.key, x.run_id): x for x in his(WORK / "relabel.db", newest=False) if (False, x.key, x.run_id) in need}
    if any(k[0] for k in need):
        runs.update({(True, x.key, 0): x for x in lichess() if (True, x.key, 0) in need})
    items, body = [], []
    for rule, rs in chosen.items():
        title, lead = SECTIONS[rule]
        n, bb = len(rs), bar(rule, len(rs))
        total = sum(r["rule"] == rule for r in rows)
        mine = [r["san"].replace("... ", "...") for r in rs if (r["key"], r["ply"]) in named]
        rng = f"all {n}" if n == total else f"{n} of the {total}"
        lead += (f" These are {rng} the rule adds in your games and 200 Lichess games" + ("." if n == total else
                 f": your {' and '.join(mine)}, and {n - len(mine)} drawn at random." if mine else ", drawn at random.") if rule != "D" else
                 f" Réti's comes first; the other {n - 1} are drawn at random from the {sum(r['rule'] == 'D' for r in rows if r['who'] != 'sample')} the rule changes in your games.") + (f" It ships if at least <b>{bb} of {n}</b> read as brilliant to you." if bb else "")
        body.append(f'<h2 id="s{rule}">{html.escape(title)}</h2><p class="lead">{lead}</p>')
        for k, r in enumerate(rs, 1):
            it = item(r, runs)
            it["n"] = f"{rule}{k}"
            items.append(it)
            body.append(card(it))
        if not rs:
            body.append('<p class="lead">The rule adds no move, so there is nothing to read.</p>')
    counts = {rule: len(rs) for rule, rs in chosen.items()}
    HTML.parent.mkdir(parents=True, exist_ok=True)
    HTML.write_text(page(items, "".join(body), counts))
    out = ["# BRIL-5: his read's key", "", f"D is drawn from his library only (the Lichess sample's D changes are in d.set.txt). `tools/bril5/read.py`, seed {SEED}, from `review/scratch/bril5/changed.jsonl`. The page: `.work/design/reads/BRIL-5-read.html`.",
           "Scores are the mover's side. Bars: " + "; ".join(f"{r} {b} of {counts[r]}" for r in ("M", "X") for b in [bar(r, counts[r])] if b) + "; D on his yes or no.", "",
           "| # | game, ply | move | whose | label today -> new | before -> after (depth 14) | depth 22: the move / the engine's best | why |", "|---|---|---|---|---|---|---|---|"]
    for it in items:
        r = it["key"]
        why = r.get("why") or (" ".join(r["hanging"]) if r.get("hanging") else "")
        out.append(f"| {it['n']} | {r['key']} {r['ply']} | {r['san']} | {r['who']} | {r['old']} -> {r['new']} | {show(*r['before'])} -> {show(*r['after'])} | "
                   f"{show(*r['deep_played']) if r['deep_played'] else '-'} / {show(*r['deep_best']) if r['deep_best'] else '-'} | {why} |")
    KEY.write_text("\n".join(out) + "\n")
    print(f"wrote {HTML} and {KEY}: {counts}, bars {({r: bar(r, n) for r, n in counts.items()})}")


def page(items: list[dict], body: str, counts: dict) -> str:
    data = [{k: it[k] for k in ("n", "rule", "move", "flipped", "lines", "marks")} for it in items]
    return PAGE.replace("@@CSS@@", B4.PAGE.split("<style>")[1].split("</style>")[0]).replace("@@CARDS@@", body) \
        .replace("@@DATA@@", json.dumps(data)).replace("@@N@@", json.dumps(counts)).replace("@@BARS@@", json.dumps({r: bar(r, n) for r, n in counts.items()}))


def card(it: dict) -> str:
    e = B4.esc
    tabs = "".join(f'<button class="ln{" played" if s["played"] else ""}"><span class="lname">{e(s["name"])}</span> <span class="lsc">{e(s["score"])}</span></button>' for s in it["lines"])
    choices = (("yes", "Yes, the new label is right"), ("no", "No")) if it["rule"] == "D" else (("brilliant", "Brilliant"), ("borderline", "Borderline"), ("not", "Not brilliant"))
    rating = f", {it['rating']}" if it["rating"] else ""
    return f'''
<section class="card" id="c{it['n']}" data-n="{it['n']}">
  <header><span class="num">{it['n']}</span><span class="mv">{e(it['move'])}</span><span class="tag">{e(it['old'])} → <b>{e(it['new'])}</b></span>
    <span class="meta">{e(it['who'])} ({it['mover']}{rating}) · {e(it['phase'])} · the review: {e(it['before'])} before the move, {e(it['after'])} after it · looked at deeper: {e(it['deep'])}</span></header>
  <div class="body"><div class="bwrap"><div class="board" aria-label="board"></div>
      <div class="ctl"><button class="first" aria-label="start">⏮</button><button class="prev" aria-label="back">◀</button>
      <span class="step"></span><button class="next" aria-label="forward">▶</button><button class="last" aria-label="end">⏭</button></div></div>
    <div class="side"><div class="tabs">{tabs}</div><div class="moves"></div></div></div>
  <div class="verdict" role="group" aria-label="Your answer">{"".join(f'<button data-v="{v}">{t}</button>' for v, t in choices)}
    <input type="text" placeholder="Note (optional)" aria-label="Note" maxlength="300"></div>
</section>'''


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Brilliant and best: three rules to read (BRIL-5)</title><style>@@CSS@@
h2{font-size:17px;margin:34px 0 4px}.sq.m::after{content:"";position:absolute;inset:0;box-shadow:inset 0 0 0 3px #3B82F6;opacity:.75}
.sq.m.hang::after{box-shadow:inset 0 0 0 4px #E5484D;opacity:1}
.verdict button[aria-pressed=true][data-v=yes]{background:var(--brill);color:#0b2620;border-color:var(--brill)}
.verdict button[aria-pressed=true][data-v=no]{background:var(--not);color:#fff;border-color:var(--not)}
</style></head><body><main>
<h1>Brilliant and best: three rules to read</h1>
<p class="lead">All three are built and switched off; each turns on only if you say so here. Step through the lines with the arrows. Scores are White's view, in pawns.
Your answers stay if you reload. When you're done, press "Copy my answers" and paste them to me.</p>
@@CARDS@@
</main>
<div class="bar"><div class="in"><b id="count"></b><span id="tD"></span><span id="tM"></span><span id="tX"></span>
<button id="copy">Copy my answers</button><span id="copied"></span></div><textarea id="out" rows="8" readonly></textarea></div>
<script>
const DATA=@@DATA@@,N=@@N@@,BARS=@@BARS@@;
const K='zz-bril5-read-v1';let st={};try{st=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){st={}}
const save=()=>{try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}};
const G={K:'♚',Q:'♛',R:'♜',B:'♝',N:'♞',P:'♟'};
const by=n=>DATA.find(d=>d.n===n);
function grid(fen){return fen.split(' ')[0].split('/').map(r=>{const row=[];for(const ch of r){if(/\d/.test(ch)){for(let i=0;i<+ch;i++)row.push(null)}else row.push(ch)}return row})}
function draw(el,fen,last,it){const g=grid(fen);el.innerHTML='';for(let i=0;i<8;i++)for(let j=0;j<8;j++){const r=it.flipped?7-i:i,c=it.flipped?7-j:j;
const sq=String.fromCharCode(97+c)+(8-r);const d=document.createElement('div');
d.className='sq '+((r+c)%2?'d':'l')+(last.includes(sq)?' h':'')+(it.marks.includes(sq)?' m'+(it.rule==='M'?' hang':''):'');
const p=g[r][c];if(p){const s=document.createElement('span');s.className=p===p.toUpperCase()?'pw':'pb';s.textContent=G[p.toUpperCase()]+'︎';d.appendChild(s)}
if(i===7){const co=document.createElement('span');co.className='co';co.textContent=sq[0];d.appendChild(co)}d.title=sq;el.appendChild(d)}}
document.querySelectorAll('.card').forEach(card=>{const it=by(card.dataset.n);let li=0,k=0;
const board=card.querySelector('.board'),moves=card.querySelector('.moves'),step=card.querySelector('.step');
function show(){const l=it.lines[li];k=Math.max(0,Math.min(k,l.fens.length-1));draw(board,l.fens[k],l.last[k],{...it,marks:l.marks?l.marks[k]:it.marks});
step.textContent=k+' / '+(l.fens.length-1);moves.querySelectorAll('span').forEach((s,i)=>s.classList.toggle('cur',i===k-1));
card.querySelectorAll('.tabs button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===li)))}
function pick(i){li=i;k=0;moves.innerHTML='';it.lines[li].sans.forEach((s,i2)=>{const e=document.createElement('span');e.textContent=s;e.onclick=()=>{k=i2+1;show()};moves.appendChild(e)});show()}
card.querySelectorAll('.tabs button').forEach((b,i)=>b.onclick=()=>pick(i));
card.querySelector('.first').onclick=()=>{k=0;show()};card.querySelector('.prev').onclick=()=>{k--;show()};
card.querySelector('.next').onclick=()=>{k++;show()};card.querySelector('.last').onclick=()=>{k=1e9;show()};pick(0)});
const GOOD={D:'yes',M:'brilliant',X:'brilliant'};
function render(){let n=0;const g={D:0,M:0,X:0};document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n,s=st[k]||{},r=k[0];
c.querySelectorAll('.verdict button').forEach(x=>x.setAttribute('aria-pressed',String(s.v===x.dataset.v)));
const i=c.querySelector('input');if(document.activeElement!==i)i.value=s.note||'';if(s.v)n++;if(s.v===GOOD[r])g[r]++});
document.getElementById('count').textContent=n+' of '+DATA.length+' answered';
for(const r of ['D','M','X']){const e=document.getElementById('t'+r);if(!N[r]){e.textContent=r+': none';continue}
e.textContent=r+': '+g[r]+' of '+N[r]+(r==='D'?' yes':' brilliant ('+BARS[r]+' needed)');e.className=BARS[r]&&g[r]>=BARS[r]?'ok':'no'}}
document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n;c.querySelectorAll('.verdict button').forEach(x=>x.onclick=()=>{st[k]={...(st[k]||{}),v:x.dataset.v};save();render()});
c.querySelector('input').oninput=e=>{st[k]={...(st[k]||{}),note:e.target.value};save();render()}});
document.getElementById('copy').onclick=async()=>{const t='BRIL-5 answers\n'+DATA.map(it=>{const s=st[it.n]||{};return it.n+'. '+it.move+': '+(s.v||'—')+(s.note?' ('+s.note+')':'')}).join('\n');
const o=document.getElementById('out');o.value=t;o.style.display='block';
const say=m=>{document.getElementById('copied').textContent=m};o.focus();o.select();let ok=false;try{ok=document.execCommand('copy')}catch(e){}
if(ok){say('Copied.');return}say('Select and copy the text below.');try{await navigator.clipboard.writeText(t);say('Copied.')}catch(e){}};
render();
</script></body></html>"""


if __name__ == "__main__":
    # his named moves (BRILLIANT.md "BRIL-5"): <game id> <ply> pairs on the command line, not in this published file
    main({(k, int(n)) for k, n in zip(sys.argv[1::2], sys.argv[2::2])})

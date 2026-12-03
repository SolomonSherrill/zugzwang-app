"""WHY-0 D1: the owner's read (WHY.md "D: the owner's read and the named cases"). No engine.

    python tools/why0/read.py <kind,kind,...>   # the kinds that passed C

20 items from half B (.work/why0/points_B.jsonl), from the kinds that passed C in proportion to their main-point counts (at least two
each), none of C's items (review/scratch/why0/marks.items.tsv), one per game, in the order of
sha1("why0-read:" + key + ":" + ply + ":" + form). Writes review/reads/WHY-0-reasons.md (an empty verdict column),
.work/design/reads/WHY-0-reasons.html (the board, the move, the sentence, the line; ok / partly / wrong; "Copy results") and
review/scratch/why0/read.set.txt (the keys).
"""
from __future__ import annotations

import csv
import html
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402
import chess.svg  # noqa: E402

from tools.why0 import common as CM  # noqa: E402
from tools.why0 import decide as D  # noqa: E402

COL = {"square light": "#EBECD0", "square dark": "#779556", "square light lastmove": "#F5F682",
       "square dark lastmove": "#B9CA43"}
N = 20


def link(key: str) -> str:
    return f"https://www.chess.com/game/live/{key}" if key.isdigit() else f"https://lichess.org/{key}"


def main() -> int:
    kinds = [k for k in sys.argv[1].split(",") if k]
    pts = [json.loads(line) for line in open(CM.WORK / "points_B.jsonl")]
    pts = [e for e in pts if e.get("main") and e["main"][0] in kinds]
    marked = {(r[3], int(r[4]), r[5]) for r in csv.reader(open(ROOT / "review/scratch/why0/marks.items.tsv"), delimiter="\t")
              if r and r[0].startswith("W")}
    pts = [e for e in pts if (e["key"], e["ply"], e["form"]) not in marked]
    pts.sort(key=lambda e: CM.h(f"why0-read:{e['key']}:{e['ply']}:{e['form']}"))
    counts = Counter(e["main"][0] for e in pts)
    total = sum(counts.values())
    share = {k: max(2, round(N * counts[k] / total)) for k in kinds}
    while sum(share.values()) > N:
        share[max(share, key=lambda k: share[k])] -= 1
    while sum(share.values()) < N:
        share[max(kinds, key=lambda k: counts[k] - share[k])] += 1
    picked, games, got = [], set(), Counter()
    for e in pts:
        k = e["main"][0]
        if got[k] >= share[k] or e["key"] in games:
            continue
        picked.append(e)
        games.add(e["key"])
        got[k] += 1
    md = ["# WHY-0: why a move is played, 20 for the owner to read (2026-12-02)", "",
          "**For the owner; nothing here is in the app.** Each sentence says what a move is for, proved by comparison: the move against "
          "a pass, or against the best move without that effect; the largest gap is the move's point. Drawn from half B of his games "
          f"and the Lichess sample (seed string why0-read:, one per game, none of the markers' items), from the kinds that passed the "
          f"markers' round: {', '.join(kinds)}. **WHY-1 shows them at 18 of 20.**", "",
          "**The question:** is the sentence true, and is it the point of the move? Write \"ok\", \"partly\" or what is off.", "",
          "| # | position | the move | the sentence | its evidence | the engine's line | your read |", "|---|---|---|---|---|---|---|"]
    cards, keys = [], []
    for n, e in enumerate(picked, 1):
        P = chess.Board(e["fen"])
        mv = chess.Move.from_uci(e["uci"])
        label = D.numbered(P, e["uci"])
        line = D.line_san(P, e["line"], 12)
        who = "his game" if e["source"] == "owner" else "a Lichess game"
        lab = e["label"] if e["form"] == "played" else f"the engine's best (played: {e['played_label']})"
        md.append(f"| Y{n} | [{who}, ply {e['ply']}]({link(e['key'])}) | {label} ({lab}) | {e['sentence']} | {e['evidence']} | "
                  f"{line} (depth 14) | |")
        keys.append(f"Y{n}\t{e['source']}\t{e['key']}\t{e['ply']}\t{e['form']}\t{e['uci']}\t{e['main'][0]}:{e['main'][1]}")
        flipped = P.turn == chess.BLACK
        s1 = chess.svg.board(P, arrows=[chess.svg.Arrow(mv.from_square, mv.to_square, color="#5DB85Cdd")], flipped=flipped,
                             size=300, colors=COL, coordinates=True)
        a = P.copy()
        a.push(mv)
        s2 = chess.svg.board(a, flipped=flipped, size=300, colors=COL, coordinates=True, lastmove=mv)
        cards.append((n, e, label, line, s1, s2, who, lab))
    (ROOT / "review/reads").mkdir(parents=True, exist_ok=True)
    (ROOT / "review/reads/WHY-0-reasons.md").write_text("\n".join(md) + "\n")
    (ROOT / "review/scratch/why0/read.set.txt").write_text("# row\tsource\tplatform game id\tply\tform\tuci\tmain point\n"
                                                            + "\n".join(keys) + "\n")
    esc = lambda s: html.escape(s, quote=True)  # noqa: E731
    secs = [f'''<section class="card" data-n="{n}"><header><span class="num">Y{n}</span><span class="mv">{esc(label)}</span>
<span class="meta">{esc(who)} · <a href="{esc(link(e['key']))}" target="_blank" rel="noopener">game</a>, ply {e['ply']} · {esc(lab)}</span></header>
<div class="boards"><figure>{s1}<figcaption>Before the move (green)</figcaption></figure><figure>{s2}<figcaption>After it</figcaption></figure></div>
<dl><dt>The sentence</dt><dd class="quote">{esc(e['sentence'])}</dd><dt>Its evidence</dt><dd>{esc(e['evidence'])}</dd>
<dt>The engine's line</dt><dd>{esc(line)} (depth 14)</dd></dl>
<div class="verdict"><button data-v="ok">OK</button><button data-v="partly">Partly</button><button data-v="wrong">Wrong</button>
<input type="text" placeholder="What is off (optional for OK)" maxlength="240"></div></section>''' for n, e, label, line, s1, s2, who, lab in cards]
    out = Path.home() / "zugzwang" / ".work" / "design" / "reads" / "WHY-0-reasons.html"
    out.write_text(PAGE.replace("{CARDS}", "".join(secs)))
    print(f"wrote review/reads/WHY-0-reasons.md and {out} ({len(picked)} rows; by kind {dict(got)}; available {dict(counts)})")
    return 0


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>WHY-0: why a move is played</title><style>
:root{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3;--part:#E6A23C;--bad:#E5484D}
*{box-sizing:border-box}body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}
main{max-width:760px;margin:0 auto;padding:28px 20px 120px}h1{font-size:20px;margin:0 0 6px}p.lead{color:var(--mut);margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 18px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 12px;margin-bottom:10px}.num{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600}
.mv{font-size:16px;font-weight:600}.meta{color:var(--mut);font-size:12.5px}a{color:var(--acc)}
.boards{display:flex;gap:14px;flex-wrap:wrap}figure{margin:0;max-width:300px}figure svg{display:block;width:300px;height:300px;border-radius:4px}
figcaption{color:var(--mut);font-size:12.5px;margin-top:4px}dl{margin:12px 0}dt{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em;margin-top:8px}dd{margin:2px 0 0}
.quote{background:#18191C;border-left:3px solid var(--acc);padding:6px 10px;border-radius:4px;margin:4px 0}
.verdict{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.verdict button{background:#2A2B30;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 12px;cursor:pointer;font:inherit}
.verdict button[aria-pressed=true][data-v=ok]{background:var(--ok);color:#0b2620;border-color:var(--ok)}
.verdict button[aria-pressed=true][data-v=partly]{background:var(--part);color:#2b1d05;border-color:var(--part)}
.verdict button[aria-pressed=true][data-v=wrong]{background:var(--bad);color:#fff;border-color:var(--bad)}
.verdict input{flex:1;min-width:180px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 10px;font:inherit}
.bar{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}
.bar .in{max-width:760px;margin:0 auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.bar b{font-size:15px}
.bar button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}
textarea{width:100%;margin-top:8px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:12.5px ui-monospace,monospace;display:none}
</style></head><body><main><h1>Why a move is played (WHY-0)</h1>
<p class="lead">Each sentence says what a good move (or the engine's best move) is for, proved by comparison: the move against a pass
(what it stops, what it prepares, what it saves or frees) or against the best move without that effect (what the board gains). The
largest gap is called the move's point. <b>The question: is the sentence true, and is it the point of the move?</b> WHY-1 shows them at
18 of 20. Nothing in the app changes until then.</p>
{CARDS}</main>
<div class="bar"><div class="in"><b id="count">0 of 20 judged</b><span id="tally"></span><button id="copy">Copy verdicts</button><span id="copied" style="color:var(--mut)"></span></div><textarea id="out" rows="6" readonly></textarea></div>
<script>
const K='zz-why0-reasons-v1';let st={};try{st=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){st={}}
const save=()=>{try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}};
function render(){const t={ok:0,partly:0,wrong:0};let n=0;document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n,s=st[k]||{};
c.querySelectorAll('.verdict button').forEach(x=>x.setAttribute('aria-pressed',String(s.v===x.dataset.v)));
const i=c.querySelector('input');if(document.activeElement!==i)i.value=s.note||'';if(s.v){n++;t[s.v]++}});
document.getElementById('count').textContent=n+' of 20 judged';const e=document.getElementById('tally');e.textContent=t.ok+' OK (18 needed) · '+t.partly+' partly · '+t.wrong+' wrong';e.style.color=t.ok>=18?'var(--ok)':'var(--mut)'}
document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n;c.querySelectorAll('.verdict button').forEach(x=>x.onclick=()=>{st[k]={...(st[k]||{}),v:x.dataset.v};save();render()});
c.querySelector('input').oninput=e=>{st[k]={...(st[k]||{}),note:e.target.value};save();render()}});
document.getElementById('copy').onclick=async()=>{const lines=[];document.querySelectorAll('.card').forEach(c=>{const k=c.dataset.n,s=st[k]||{};
lines.push('Y'+k+': '+(s.v||'—')+(s.note?' ('+s.note+')':''))});const t='WHY-0 reasons verdicts\\n'+lines.join('\\n');const o=document.getElementById('out');o.value=t;o.style.display='block';
try{await navigator.clipboard.writeText(t);document.getElementById('copied').textContent='Copied.'}catch(e){o.select();document.getElementById('copied').textContent='Select and copy the text below.'}};
render();
</script></body></html>"""



if __name__ == "__main__":
    raise SystemExit(main())

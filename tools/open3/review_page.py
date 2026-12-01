#!/usr/bin/env python3
"""OPEN-3 C: the owner's review page for the opening descriptions (DESIGN.md "OPEN-3").

    .venv/bin/python tools/open3/review_page.py --out <page.html> [--bundle zugzwang/assets/openings/descriptions.json]

One card per family with a description: its name, the trimmed text, where it came from (the article, a link to the revision,
why that article), and Approve / Edit (a text box: the entry then ships as "Adapted from Wikipedia") / Reject. A running count,
and "Copy results", which gives the JSON tools/open3/apply_review.py applies. The families with none are listed at the foot.
The choices are kept in the browser (localStorage) until copied. Writes one self-contained HTML file; reads no network.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "zugzwang/assets/openings/descriptions.json"
RESULTS_KIND = "open3-review"


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def card(n: int, e: dict) -> str:
    via = e.get("why") or ""
    red = f' (reached from "{esc(e["redirectedFrom"])}")' if e.get("redirectedFrom") else ""
    return f'''
<section class="card" data-family="{esc(e["family"])}" data-revision="{e["revision"]}">
  <header><span class="num">{n}</span><span class="fam">{esc(e["family"])}</span></header>
  <p class="text">{esc(e["original"])}</p>
  <p class="src">From <a href="{esc(e["revisionUrl"])}" target="_blank" rel="noopener">{esc(e["title"])}</a>, revision {e["revision"]}
    of {esc(e["revisionTime"][:10])}{red}: {esc(via)}. Taken {esc(e["taken"])}, {esc(e["licence"])}, trimmed.</p>
  <div class="verdict" role="radiogroup" aria-label="Verdict for {esc(e["family"])}">
    <button type="button" data-v="approve">Approve</button><button type="button" data-v="edit">Edit</button><button type="button" data-v="reject">Reject</button>
  </div>
  <div class="edit"><textarea rows="4" aria-label="Your text for {esc(e["family"])}">{esc(e["original"])}</textarea>
    <p class="hint">Shown as "Adapted from Wikipedia", with the same link.</p></div>
</section>'''


def page(bundle: dict) -> str:
    entries = sorted(bundle["entries"].values(), key=lambda e: e["family"])
    none = sorted(bundle.get("none", {}).items())
    cards = "".join(card(i + 1, e) for i, e in enumerate(entries))
    nones = "".join(f"<li><b>{esc(f)}</b>: {esc(w)}</li>" for f, w in none)
    total = len(entries)
    meta = json.dumps({"kind": RESULTS_KIND, "version": 1, "bundleTaken": bundle.get("taken")})
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Review: opening descriptions from Wikipedia (OPEN-3)</title><style>
:root{{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3;--edit:#E6A23C;--no:#E5484D}}
*{{box-sizing:border-box}}body{{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}}
main{{max-width:760px;margin:0 auto;padding:28px 20px 140px}}h1{{font-size:20px;margin:0 0 6px}}h2{{font-size:16px;margin:28px 0 8px}}p.lead{{color:var(--mut);margin:0 0 18px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 14px}}
header{{display:flex;align-items:baseline;gap:10px;margin-bottom:6px}}.num{{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600;font-size:12px}}
.fam{{font-size:17px;font-weight:600}}.text{{margin:4px 0 6px;font-size:15px}}.src{{color:var(--mut);font-size:12.5px;margin:0 0 10px}}a{{color:var(--acc)}}
.verdict{{display:flex;gap:8px;flex-wrap:wrap}}.verdict button{{background:#2A2B30;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:6px 14px;cursor:pointer;font:inherit}}
.verdict button[aria-pressed=true][data-v=approve]{{background:var(--ok);color:#0b2620;border-color:var(--ok)}}
.verdict button[aria-pressed=true][data-v=edit]{{background:var(--edit);color:#2b1d05;border-color:var(--edit)}}
.verdict button[aria-pressed=true][data-v=reject]{{background:var(--no);color:#fff;border-color:var(--no)}}
.edit{{display:none;margin-top:10px}}.card.editing .edit{{display:block}}
.edit textarea{{width:100%;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px 10px;font:inherit}}
.hint{{color:var(--mut);font-size:12px;margin:4px 0 0}}ul.none{{color:var(--mut);padding-left:18px}}ul.none li{{margin:4px 0}}
.bar{{position:fixed;left:0;right:0;bottom:0;background:#111214ee;border-top:1px solid var(--line);padding:10px 20px}}
.bar .in{{max-width:760px;margin:0 auto;display:flex;gap:14px;align-items:center;flex-wrap:wrap}}.bar b{{font-size:15px}}.mut{{color:var(--mut)}}
.bar button{{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer;font:inherit}}
#out{{width:100%;margin-top:8px;background:#18191C;color:var(--txt);border:1px solid #3F4046;border-radius:7px;padding:8px;font:12px ui-monospace,monospace;display:none}}
</style></head><body><main>
<h1>Opening descriptions from Wikipedia: approve, edit or reject</h1>
<p class="lead">Your rule (22d): each opening family's description is the lead one or two sentences of its Wikipedia article, trimmed,
credited "From Wikipedia" with a link, and <b>nothing shows until you approve it</b>. Here are the {total} families that have one
(taken {esc(bundle.get("taken"))}). <b>Approve</b> ships the text as it is; <b>Edit</b> ships your text, credited "Adapted from
Wikipedia"; <b>Reject</b> shows nothing for that opening (its figures only). Skip any you like: they stay unshown. When you're done,
press "Copy results" and paste them to me.</p>
{cards}
<h2>No description ({len(none)})</h2>
<p class="lead">These show figures only. Why each has none:</p>
<ul class="none">{nones}</ul>
</main>
<div class="bar"><div class="in"><b id="count">0 of {total} reviewed</b><span id="split" class="mut"></span>
<button id="copy" type="button">Copy results</button><span id="copied" class="mut"></span></div><textarea id="out" rows="6" readonly></textarea></div>
<script>
const META={meta};const TOTAL={total};const K='zz-open3-review-v1';let st={{}};try{{st=JSON.parse(localStorage.getItem(K)||'{{}}')}}catch(e){{st={{}}}}
const save=()=>{{try{{localStorage.setItem(K,JSON.stringify(st))}}catch(e){{}}}};
function render(){{let a=0,ed=0,r=0;document.querySelectorAll('.card').forEach(c=>{{const k=c.dataset.family,s=st[k]||{{}};
c.querySelectorAll('.verdict button').forEach(x=>x.setAttribute('aria-pressed',String(s.v===x.dataset.v)));c.classList.toggle('editing',s.v==='edit');
const t=c.querySelector('textarea');if(s.text!==undefined&&document.activeElement!==t)t.value=s.text;
if(s.v==='approve')a++;else if(s.v==='edit')ed++;else if(s.v==='reject')r++}});
document.getElementById('count').textContent=(a+ed+r)+' of '+TOTAL+' reviewed';document.getElementById('split').textContent=a+' approved · '+ed+' edited · '+r+' rejected'}}
document.querySelectorAll('.card').forEach(c=>{{const k=c.dataset.family;c.querySelectorAll('.verdict button').forEach(x=>x.onclick=()=>{{
const cur=(st[k]||{{}}).v;st[k]={{...(st[k]||{{}}),v:cur===x.dataset.v?undefined:x.dataset.v}};if(!st[k].v)delete st[k].v;save();render()}});
c.querySelector('textarea').oninput=e=>{{st[k]={{...(st[k]||{{}}),text:e.target.value}};save();render()}}}});
function results(){{const out={{...META,results:{{}}}};document.querySelectorAll('.card').forEach(c=>{{const k=c.dataset.family,s=st[k]||{{}};if(!s.v)return;
const r={{verdict:s.v,revision:Number(c.dataset.revision)}};if(s.v==='edit')r.text=(s.text!==undefined?s.text:c.querySelector('textarea').value).trim();out.results[k]=r}});return JSON.stringify(out,null,1)}}
document.getElementById('copy').onclick=async()=>{{const t=results();const o=document.getElementById('out');o.value=t;o.style.display='block';
try{{await navigator.clipboard.writeText(t);document.getElementById('copied').textContent='Copied.'}}catch(e){{o.select();document.getElementById('copied').textContent='Select and copy the text below.'}}}};
render();
</script></body></html>'''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--bundle", default=str(BUNDLE))
    a = ap.parse_args()
    bundle = json.loads(Path(a.bundle).read_text(encoding="utf-8"))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(page(bundle), encoding="utf-8")
    print(f"wrote {a.out}: {len(bundle['entries'])} families to review, {len(bundle.get('none', {}))} with none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

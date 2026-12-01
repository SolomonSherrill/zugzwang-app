#!/usr/bin/env python3
"""OPEN-5 E: the owner's review page for OPEN-5's new texts (DESIGN.md "OPEN-5"), in OPEN-3's review_page.py style.

    .venv/bin/python tools/open5/review_page.py --out .work/design/reads/OPEN-5-descriptions.html [--bundle PATH]

Two lists: (1) each of the 79 lead paragraphs beside the short text he approved (what shows now), the words the paragraph adds
marked; a paragraph that is the short text word for word says so (approving it changes nothing shown); (2) each new entry for the
44 without a description of their own: its source (the parent's article, or a section of a broader one, with the revision linked)
and the label it shows ("From Wikipedia's article on the Danish Gambit"). Approve / Edit (a text box: shown as "Adapted from ...")
/ Reject; a running count; "Copy results", the JSON tools/open3/apply_review.py applies (kind "open5-review", a part per family:
"paragraph" or "entry"). The families still without a text are listed at the foot. One self-contained HTML file; no network.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "zugzwang/assets/openings/descriptions.json"
RESULTS_KIND = "open5-review"


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def _controls(fam: str, text: str, hint: str) -> str:
    return f'''
  <div class="verdict" role="radiogroup" aria-label="Verdict for {esc(fam)}">
    <button type="button" data-v="approve">Approve</button><button type="button" data-v="edit">Edit</button><button type="button" data-v="reject">Reject</button>
  </div>
  <div class="edit"><textarea rows="6" aria-label="Your text for {esc(fam)}">{esc(text)}</textarea>
    <p class="hint">{esc(hint)}</p></div>'''


def para_card(n: int, e: dict) -> str:
    p = e["paragraph"]
    short, para = e["original"], p["original"]
    same = para == short
    added = para[len(short):] if para.startswith(short) else ""
    shown = (f'<span class="kept">{esc(short)}</span>' + (f'<mark>{esc(added)}</mark>' if added else "")) if not same else esc(para)
    note = ('<p class="same">The same text as the approved short text: approving it changes nothing shown (it fits or shows '
            'the same two lines and "more").</p>') if same else ""
    return f'''
<section class="card" data-family="{esc(e["family"])}" data-part="paragraph" data-revision="{p["revision"]}">
  <header><span class="num">{n}</span><span class="fam">{esc(e["family"])}</span><span class="tag">lead paragraph</span></header>
  <p class="lbl">Approved short text (shows now):</p><p class="short">{esc(short)}</p>
  <p class="lbl">The lead paragraph{'' if same else ' (the words it adds marked)'}: two lines, then "more" shows it all</p><p class="text">{shown}</p>{note}
  <p class="src">From <a href="{esc(p["revisionUrl"])}" target="_blank" rel="noopener">{esc(e["title"])}</a>, revision {p["revision"]}
    of {esc(p["revisionTime"][:10])}, the same revision as the short text. Taken {esc(p["taken"])}, {esc(e["licence"])}, trimmed.
    {len(short)} characters to {len(para)}.</p>{_controls(e["family"], para, 'Shown as "Adapted from Wikipedia", with the same link.')}
</section>'''


def borrowed_card(n: int, e: dict) -> str:
    if e["kind"] == "parent":
        src = f'its parent opening, {esc(e["parent"])}: the lead paragraph of the article <b>{esc(e["title"])}</b>'
    else:
        src = f'the section <b>"{esc(e["section"])}"</b> of the article <b>{esc(e["title"])}</b> (its first paragraph)'
    url = e["revisionUrl"] + (("#" + e["sectionAnchor"].replace(" ", "_")) if e.get("sectionAnchor") else "")
    adapted = "Adapted from" + e["label"][len("From"):]
    return f'''
<section class="card" data-family="{esc(e["family"])}" data-part="entry" data-revision="{e["revision"]}">
  <header><span class="num">{n}</span><span class="fam">{esc(e["family"])}</span><span class="tag">{'parent' if e["kind"] == "parent" else 'section'}</span></header>
  <p class="lbl">No article of its own. The text from {src}:</p><p class="text">{esc(e["original"])}</p>
  <p class="lbl">Its credit in the app: <b>{esc(e["label"])}</b></p>
  <p class="src"><a href="{esc(url)}" target="_blank" rel="noopener">{esc(e["title"])}, revision {e["revision"]}</a> of
    {esc(e["revisionTime"][:10])}. Taken {esc(e["taken"])}, {esc(e["licence"])}, trimmed.</p>{_controls(e["family"], e["original"], f'Shown as "{adapted}", with the same link.')}
</section>'''


def page(bundle: dict) -> str:
    entries = bundle["entries"]
    paras = sorted((e for e in entries.values() if e.get("paragraph")), key=lambda e: e["family"])
    borrowed = sorted((e for e in entries.values() if e.get("kind") in ("parent", "section")), key=lambda e: e["family"])
    none = sorted(bundle.get("none", {}).items())
    n_same = sum(1 for e in paras if e["paragraph"]["original"] == e["original"])
    cards1 = "".join(para_card(i + 1, e) for i, e in enumerate(paras))
    cards2 = "".join(borrowed_card(len(paras) + i + 1, e) for i, e in enumerate(borrowed))
    nones = "".join(f"<li><b>{esc(f)}</b>: {esc(w)}</li>" for f, w in none)
    total = len(paras) + len(borrowed)
    meta = json.dumps({"kind": RESULTS_KIND, "version": 1, "bundleTaken": bundle.get("taken"),
                       "paragraphsTaken": bundle.get("paragraphsTaken")})
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Review: longer opening descriptions and the 44 (OPEN-5)</title><style>
:root{{--bg:#18191C;--panel:#202126;--line:#2A2B30;--txt:#E4E4E7;--mut:#A1A1AA;--acc:#7B7BF0;--ok:#26C2A3;--edit:#E6A23C;--no:#E5484D}}
*{{box-sizing:border-box}}body{{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,system-ui,sans-serif;margin:0}}
main{{max-width:760px;margin:0 auto;padding:28px 20px 140px}}h1{{font-size:20px;margin:0 0 6px}}h2{{font-size:16px;margin:28px 0 8px}}p.lead{{color:var(--mut);margin:0 0 18px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px;margin:0 0 14px}}
header{{display:flex;align-items:baseline;gap:10px;margin-bottom:6px}}.num{{background:var(--line);border-radius:6px;padding:1px 8px;font-weight:600;font-size:12px}}
.fam{{font-size:17px;font-weight:600}}.tag{{color:var(--mut);font-size:12px;border:1px solid var(--line);border-radius:6px;padding:0 6px}}
.lbl{{color:var(--mut);font-size:12.5px;margin:8px 0 2px}}.short{{margin:0;color:var(--mut)}}.text{{margin:2px 0 6px;font-size:15px}}
mark{{background:#7B7BF033;color:var(--txt);border-radius:3px;padding:0 1px}}.same{{color:var(--edit);font-size:12.5px;margin:0 0 6px}}
.src{{color:var(--mut);font-size:12.5px;margin:0 0 10px}}a{{color:var(--acc)}}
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
<h1>Opening descriptions, longer: approve, edit or reject</h1>
<p class="lead">Your rulings (1 December): each description is the article's lead paragraph, shown as <b>two lines and "more"</b>, and "more"
shows the paragraph with its link; for the 44 without one, option (a). The 79 short texts you approved show now; <b>nothing on this page
shows until you approve it</b>. <b>Approve</b> ships the text as it is; <b>Edit</b> ships your text, credited "Adapted from Wikipedia";
<b>Reject</b> keeps what shows now (the short text, or nothing for the 44). Skip any you like. When you're done, press "Copy results"
and paste them to me.</p>
<h2>1. The lead paragraphs ({len(paras)}; {n_same} are the short text word for word)</h2>
<p class="lead">Where a lead opens with one line giving the moves, the paragraph runs on through the next one, so it always begins with
the short text you approved.</p>
{cards1}
<h2>2. The 44 without an article of their own: {len(borrowed)} now have a text</h2>
<p class="lead">"Accepted" / "Declined" families take their parent opening's paragraph; a family that leads to a broader article takes
that article's section on it, where one exists. Each is credited with the article it came from.</p>
{cards2}
<h2>Still without a text ({len(none)})</h2>
<p class="lead">These show figures only. Why each has none:</p>
<ul class="none">{nones}</ul>
</main>
<div class="bar"><div class="in"><b id="count">0 of {total} reviewed</b><span id="split" class="mut"></span>
<button id="copy" type="button">Copy results</button><span id="copied" class="mut"></span></div><textarea id="out" rows="6" readonly></textarea></div>
<script>
const META={meta};const TOTAL={total};const K='zz-open5-review-v1';let st={{}};try{{st=JSON.parse(localStorage.getItem(K)||'{{}}')}}catch(e){{st={{}}}}
const save=()=>{{try{{localStorage.setItem(K,JSON.stringify(st))}}catch(e){{}}}};
const key=c=>c.dataset.family+'|'+c.dataset.part;
function render(){{let a=0,ed=0,r=0;document.querySelectorAll('.card').forEach(c=>{{const k=key(c),s=st[k]||{{}};
c.querySelectorAll('.verdict button').forEach(x=>x.setAttribute('aria-pressed',String(s.v===x.dataset.v)));c.classList.toggle('editing',s.v==='edit');
const t=c.querySelector('textarea');if(s.text!==undefined&&document.activeElement!==t)t.value=s.text;
if(s.v==='approve')a++;else if(s.v==='edit')ed++;else if(s.v==='reject')r++}});
document.getElementById('count').textContent=(a+ed+r)+' of '+TOTAL+' reviewed';document.getElementById('split').textContent=a+' approved · '+ed+' edited · '+r+' rejected'}}
document.querySelectorAll('.card').forEach(c=>{{const k=key(c);c.querySelectorAll('.verdict button').forEach(x=>x.onclick=()=>{{
const cur=(st[k]||{{}}).v;st[k]={{...(st[k]||{{}}),v:cur===x.dataset.v?undefined:x.dataset.v}};if(!st[k].v)delete st[k].v;save();render()}});
c.querySelector('textarea').oninput=e=>{{st[k]={{...(st[k]||{{}}),text:e.target.value}};save();render()}}}});
function results(){{const out={{...META,results:{{}}}};document.querySelectorAll('.card').forEach(c=>{{const s=st[key(c)]||{{}};if(!s.v)return;
const r={{part:c.dataset.part,verdict:s.v,revision:Number(c.dataset.revision)}};if(s.v==='edit')r.text=(s.text!==undefined?s.text:c.querySelector('textarea').value).trim();out.results[c.dataset.family]=r}});return JSON.stringify(out,null,1)}}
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
    n1 = sum(1 for e in bundle["entries"].values() if e.get("paragraph"))
    n2 = sum(1 for e in bundle["entries"].values() if e.get("kind") in ("parent", "section"))
    print(f"wrote {a.out}: {n1} paragraphs and {n2} new entries to review, {len(bundle.get('none', {}))} still with none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

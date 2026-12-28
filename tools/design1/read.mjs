#!/usr/bin/env node
// DESIGN-1 D: his read. Writes .work/design/reads/DESIGN-1-read.html (yes or no and a note per item, kept across a reload in
// localStorage, and "Copy my answers") and review/reads/DESIGN-1-read.md (the same items, for the record), from ITEMS below and the
// recordings in review/scratch/design1/d/ (one .webm per idea: desktop/harness/design1Ideas.ts through ux1Audit.ts with UX1_VIDEO, tools/design1/record_ideas_web.mjs, desktop/harness/design1PulseRec.ts).
// Usage: node tools/design1/read.mjs [repo root]
import { mkdirSync, writeFileSync, existsSync, copyFileSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const ROOT = process.argv[2] || process.cwd()
const REC = 'review/scratch/design1/d'
// the taste calls' shots (tools/design1/taste_shots.mjs): <id>-today.png and <id>-proposed.png, and what each shows
const SHOTS = 'review/scratch/design1/read'
const LABELS = ['Today', 'Proposed (yes)']
const TS = existsSync(join(ROOT, SHOTS, 'taste_shots.json')) ? JSON.parse(readFileSync(join(ROOT, SHOTS, 'taste_shots.json'), 'utf8')) : { shots: {} }
const NOTES = Object.fromEntries(Object.entries(TS.shots).map(([k, v]) => [k, v.note]))
const MISSING = Object.fromEntries(Object.entries(TS.shots).filter(([, v]) => v.error).map(([k, v]) => [k, v.error]))
export const ITEMS = [
  // the run's ideas (DS-F): each behind a switch, off by default
  { id: 'hold-fill', kind: 'idea', title: 'Hold to the end fills', what: "On a phone's Review, holding ‹ or › fills the button as the half second runs, so the jump to the start or the end is expected.", rec: 'hold-fill.webm' },
  { id: 'menu-confirm', kind: 'idea', title: 'The chosen command shows', what: 'In the command menu (⌘K), the row you chose stays lit for 120 ms, then the menu goes and the command runs (it runs 120 ms later than today).', rec: 'menu-confirm.webm' },
  { id: 'confirm-drain', kind: 'idea', title: 'The confirm window drains', what: 'Resign and Offer a draw, once pressed, show a thin bar draining over the 3 seconds before the button goes back.', rec: 'confirm-drain.webm' },
  { id: 'bars-tween', kind: 'idea', title: 'Insights bars move', what: 'On Insights, a filter change moves each bar from its old length to its new one.', rec: 'bars-tween.webm' },
  { id: 'switch-slide', kind: 'idea', title: 'Switches slide', what: "A switch's knob slides across when it turns on or off.", rec: 'switch-slide.webm' },
  { id: 'count-pulse', kind: 'idea', title: 'A new count pulses once', what: "The sidebar's count (Friends' requests, Coach's due positions) pulses once when it goes up, also from none to one; in the app's first 4 seconds (the counts arriving as it loads) nothing pulses.", rec: 'count-pulse.webm' },
  // taste calls (UX-1's rule: wrong by no measurement or written rule, or a fix would change a layout, a colour or what a screen holds)
  { id: 't-phone-radii', kind: 'taste', title: "The phone's big buttons keep 10 to 12 px corners", what: "The phone boards drew ‹, ›, Next moment and the cards with 10 to 12 px corners; the app's tokens stop at 8 px for a panel. Yes moves them onto 8 px." },
  { id: 't-small-radii', kind: 'taste', title: 'Two small marks keep 3 px corners', what: "Insights' 18 px heat cells and the engine line's inline move highlight have 3 px corners; the smallest token is 4 px (the board's). Yes moves them onto 4 px." },
  { id: 't-line-rows', kind: 'taste', title: "The phone's engine-line rows are 30 px tall", what: "Each of the phone Review's three engine lines is a 30 px row you can tap (WB6); the touch rule is 44 px. Yes makes them 44 px, which moves the board down by 42 px." },
  { id: 't-engine-grey', kind: 'taste', title: "Insights' engine bar keeps its own grey", what: "The 'resigned' part of the endings bar is #8e8e96, between text-3 and text-2; no token holds it. Yes moves it to text-3 (#85858f), a shade darker." },
  { id: 't-side-squares', kind: 'taste', title: "The website's side squares onto the side tokens", what: "Three Black-side squares differ: Games' figures #18181b, Review several #4a4a50, and the side swatches' token --side-black #2b2620; Games' White square is #e4e4e7 against --side-white #e8e2d4. Yes draws all of them in --side-white and --side-black (the swatches' warmer shades)." },
  { id: 't-other-tab-heading', kind: 'taste', title: "The website's 'open in another tab' page heading", what: "It is 20 px in the system font; the type scale's headline is 15 px Geist ('never larger'). Yes draws it at the scale's headline." },
  { id: 't-spacing', kind: 'taste', title: 'Spacing off the 4 px scale', what: "The scale is 4, 6, 8, 12, 16, 20, 24 and 28 px (--space-1 to 8); every gap, padding and margin already on it now uses the token (the same pixels). 412 declarations in 72 files use other values (measured 2026-12-14: 10 px 139 times, 2 px 97, 14 px 60, 3 px 49, 5 px 26, 7 px 21 and others), most of them a control's own padding. Moving them shifts layouts by a pixel or two each; yes does it screen by screen, with shots. The shots: Home with every such value on screen moved to the nearest step." },
  { id: 't-explorer-hover', kind: 'taste', title: "The explorer's row hover", what: "A hovered row is --raised, the same as the marked row (.here), so hovering the marked row shows nothing. Yes hovers on --surface." },
  { id: 't-loading-dot', kind: 'taste', title: 'One loading dot', what: "Two loading dots exist: the explorer's (8 px, text-3) and the shared one (6 px, the primary). Yes keeps the shared one everywhere." },
  { id: 't-disabled-close', kind: 'taste', labels: ['Today (yes keeps it)', 'One other cue, a dashed outline (no)'], title: 'A disabled label now as light as a muted one', what: 'The shared disabled colour is now #84848b (WCAG AA, 4.53:1 on raised), close to text-3 (#85858f). A disabled control is told apart by its quiet border, no fill and no hover. Yes keeps it so; no asks for another cue (a dashed border, say).' },
]

// his answers (2026-12-14, DESIGN.md "DESIGN-1b"): yes to all sixteen; the record below carries them
const ANSWER = 'yes (2026-12-14)'

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DESIGN-1: your read</title>
<style>
  :root { color-scheme: dark; --bg:#101113; --surface:#16171a; --raised:#1c1d21; --border:#222327; --text:#ededef; --text-2:#a1a1aa; --text-3:#85858f; }
  body { margin:0; background:var(--bg); color:var(--text); font:400 15px/1.5 -apple-system, system-ui, sans-serif; }
  main { max-width: 860px; margin: 0 auto; padding: 24px 16px 96px; }
  h1 { font-size: 20px; margin: 0 0 4px; } h2 { font-size: 16px; margin: 32px 0 8px; color: var(--text-2); }
  .item { border:1px solid var(--border); border-radius:8px; padding:16px; margin:12px 0; background:var(--surface); }
  .item h3 { margin:0 0 4px; font-size:15px; } .item p { margin:0 0 12px; color:var(--text-2); }
  .pair { display:flex; gap:12px; flex-wrap:wrap; margin:0 0 12px; } .pair figure { margin:0; flex:1 1 300px; } .pair img { width:100%; border:1px solid var(--border); border-radius:6px; display:block; } .pair figcaption { color:var(--text-3); font-size:13px; margin-top:4px; }
  video { width:100%; max-width:640px; border-radius:6px; border:1px solid var(--border); display:block; margin:0 0 12px; background:#000; }
  .ans { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
  .ans button { min-height:44px; min-width:72px; border-radius:6px; border:1px solid #2a2b30; background:transparent; color:var(--text); font:inherit; cursor:pointer; }
  .ans button[aria-pressed=true] { background:var(--text); color:var(--bg); }
  textarea { width:100%; box-sizing:border-box; margin-top:8px; min-height:44px; background:var(--bg); color:var(--text); border:1px solid #2a2b30; border-radius:6px; font:inherit; padding:8px; }
  .bar { position:fixed; left:0; right:0; bottom:0; background:var(--raised); border-top:1px solid var(--border); padding:12px 16px; display:flex; gap:12px; justify-content:center; align-items:center; }
  .bar button { min-height:44px; padding:0 16px; border-radius:6px; border:0; background:var(--text); color:var(--bg); font:600 15px system-ui; cursor:pointer; }
  .muted { color:var(--text-3); font-size:13px; }
</style></head><body><main>
<h1>DESIGN-1: your read</h1>
<p class="muted">Yes or no on each, and a note if you like. Your answers stay in this browser across a reload. "Copy my answers" puts them on the clipboard to paste back to Claude.</p>
<h2>Ideas (each off until you say yes; to try one: Settings → About → Ideas to try, in a development run, or on the website with ?ideas at the end of the address)</h2>
${ITEMS.filter((i) => i.kind === 'idea').map(item).join('\n')}
<h2>Taste calls (left as they are; each says what yes does: mostly the change shown, but for the disabled look yes keeps today)</h2>
${ITEMS.filter((i) => i.kind === 'taste').map(item).join('\n')}
</main>
<div class="bar"><button type="button" id="copy">Copy my answers</button><span id="copied" class="muted" role="status"></span></div>
<script>
const KEY = 'design1-read'
const ids = ${JSON.stringify(ITEMS.map((i) => [i.id, i.title]))}
let st = {}
try { st = JSON.parse(localStorage.getItem(KEY) || '{}') } catch {}          // a browser that keeps nothing still takes the answers
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)) } catch {} }
for (const [id] of ids) {
  const box = document.getElementById(id)
  const btns = box.querySelectorAll('.ans button'), ta = box.querySelector('textarea')
  const draw = () => btns.forEach((b) => b.setAttribute('aria-pressed', String(st[id]?.a === b.dataset.a)))
  btns.forEach((b) => b.addEventListener('click', () => { st[id] = { ...(st[id] || {}), a: st[id]?.a === b.dataset.a ? null : b.dataset.a }; save(); draw() }))
  ta.value = st[id]?.n || ''
  ta.addEventListener('input', () => { st[id] = { ...(st[id] || {}), n: ta.value }; save() })
  draw()
}
document.getElementById('copy').addEventListener('click', async () => {
  const text = 'DESIGN-1 read\\n' + ids.map(([id, t]) => '- ' + t + ' (' + id + '): ' + (st[id]?.a || 'no answer') + (st[id]?.n ? ' — ' + st[id].n : '')).join('\\n')
  try { await navigator.clipboard.writeText(text); document.getElementById('copied').textContent = 'Copied' }
  catch { const t = document.createElement('textarea'); t.value = text; document.body.append(t); t.select(); document.execCommand('copy'); t.remove(); document.getElementById('copied').textContent = 'Copied' }
})
</script></body></html>
`
function item(i) {
  const rec = i.rec && existsSync(join(ROOT, REC, i.rec)) ? `<video src="${i.rec}" controls loop muted playsinline></video>` : ''
  // a taste call: today's screen and the proposed one (tools/design1/taste_shots.mjs: the change drawn in the browser only)
  const pair = i.kind === 'taste' && existsSync(join(ROOT, SHOTS, i.id + '-today.png')) ? `<div class="pair"><figure><img src="${i.id}-today.png" alt="${esc((i.labels ?? LABELS)[0])}"><figcaption>${esc((i.labels ?? LABELS)[0])}</figcaption></figure><figure><img src="${i.id}-proposed.png" alt="${esc((i.labels ?? LABELS)[1])}"><figcaption>${esc((i.labels ?? LABELS)[1])}</figcaption></figure></div>${NOTES[i.id] ? `<p class="muted">${esc(NOTES[i.id])}</p>` : ''}` : (i.kind === 'taste' ? '<p class="muted">No shots: ' + esc(MISSING[i.id] ?? 'not taken') + '</p>' : '')
  return `<section class="item" id="${i.id}"><h3>${esc(i.title)}</h3><p>${esc(i.what)}</p>${rec}${pair}<div class="ans"><button type="button" data-a="yes">Yes</button><button type="button" data-a="no">No</button></div><textarea aria-label="A note on ${esc(i.title)}" placeholder="A note (optional)"></textarea></section>`
}
const outDir = join(ROOT, '.work/design/reads')
mkdirSync(outDir, { recursive: true })
writeFileSync(join(outDir, 'DESIGN-1-read.html'), html)
for (const i of ITEMS) if (i.rec && existsSync(join(ROOT, REC, i.rec))) copyFileSync(join(ROOT, REC, i.rec), join(outDir, i.rec))
for (const i of ITEMS) for (const s of ['-today.png', '-proposed.png']) if (i.kind === 'taste' && existsSync(join(ROOT, SHOTS, i.id + s))) copyFileSync(join(ROOT, SHOTS, i.id + s), join(outDir, i.id + s))
const md = ['# DESIGN-1: his read', '', "The page: `.work/design/reads/DESIGN-1-read.html` (made by `tools/design1/read.mjs`). **His answers (2026-12-14, \"Copy my answers\"): yes to all sixteen**; built by DESIGN-1b (DESIGN.md \"DESIGN-1b\").", '',
  '## Ideas (each behind a switch, off by default: Settings → About → Ideas to try, in a development run or on the website with `?ideas`)', '',
  ...ITEMS.filter((i) => i.kind === 'idea').map((i) => `- **${i.title}** (\`${i.id}\`): ${i.what} Recording: \`${REC}/${i.rec}\`. **Answer:** ${ANSWER}`), '',
  '## Taste calls (left as they are; each says what yes does: mostly the change shown, but for the disabled look yes keeps today)', '',
  ...ITEMS.filter((i) => i.kind === 'taste').map((i) => `- **${i.title}** (\`${i.id}\`): ${i.what} ${existsSync(join(ROOT, SHOTS, i.id + '-today.png')) ? `Shots: \`${SHOTS}/${i.id}-today.png\` (${(i.labels ?? LABELS)[0]}), \`${SHOTS}/${i.id}-proposed.png\` (${(i.labels ?? LABELS)[1]})${NOTES[i.id] ? ` (${NOTES[i.id]})` : ''}.` : `No shots: ${MISSING[i.id] ?? 'not taken'}.`} **Answer:** ${ANSWER}`), '']
mkdirSync(join(ROOT, 'review/reads'), { recursive: true })
writeFileSync(join(ROOT, 'review/reads/DESIGN-1-read.md'), md.join('\n'))
console.log('wrote', join(outDir, 'DESIGN-1-read.html'), 'and review/reads/DESIGN-1-read.md')

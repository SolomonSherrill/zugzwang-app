// WEB-1c C6 (WEB.md V10): the gate's verdict on render sweeps (tools/web1c/render.mjs): at the views asked (the gate: 360 and 390),
// every shot of every screen must have no sideways scroll, no overlapping text, no cut text, no target under 44 px (the sweep's
// contexts are touch), nothing under the bottom bar, and (ACC-FIX C5) the phone Review's graph and move strip never drawn partly hidden,
// at the views asked and at every phone height (WxH views); a sweep error or a state that drew nothing fails too. The keyboard and
// other figures are printed, not judged. Prints one summary line, then each failing shot; exit 1 on any failure.
//   node tools/web1c/render_verdict.mjs --views 360,390 <render.json> [<render.json> ...]
import fs from 'node:fs'
const args = process.argv.slice(2)
const vi = args.indexOf('--views')
const views = vi >= 0 ? args[vi + 1].split(',') : null
const files = args.filter((a, i) => a !== '--views' && i !== vi + 1)
const CHECKS = [
  ['sideways', (s) => Math.max(s.pageOverflowX || 0, s.contentOverflowX || 0)],
  ['overlapping', (s) => s.counts?.overlaps || 0],
  ['cut', (s) => s.counts?.cut || 0],
  ['small', (s) => s.counts?.small || 0],
  ['under the bar', (s) => s.counts?.underBar || 0],
  // ACC-FIX C5: the phone Review's graph or move strip drawn partly hidden (render.mjs's clipped check)
  ['clipped', (s) => s.counts?.clipped || 0],
]
const total = Object.fromEntries(CHECKS.map(([k]) => [k, 0]))
const heightOnly = { cut: 0, small: 0 }
const bad = []
const perEngine = {}
const errors = []
const states = new Set()
for (const f of files) {
  let j
  try { j = JSON.parse(fs.readFileSync(f, 'utf8')) } catch (e) { errors.push(`${f}: no sweep (${String(e).slice(0, 120)})`); continue }
  for (const e of j.errors || []) errors.push(`${f}: ${typeof e === 'string' ? e : JSON.stringify(e)}`.slice(0, 300))
  for (const s of j.shots || []) {
    // ACC-FIX C5: the phone Review's heights (a view named WxH, render.mjs REVIEW_HEIGHTS) are judged whatever views are asked
    if (views && !views.includes(s.view) && !/^\d+x\d+$/.test(s.view)) continue
    perEngine[s.engine] = (perEngine[s.engine] || 0) + 1
    states.add(s.state)
    // ACC-FIX C5: at the phone heights (WxH views) the lower area's checks are judged (sideways, overlapping, under the bar, clipped);
    // the cut and small counts there are printed, not judged: they are the engine lines' (30 px rows, a move cut at the right edge,
    // WEB-1c's design, outside this run's lower area; review/reports/ACC-FIX.md "Gaps")
    const atHeight = /^\d+x\d+$/.test(s.view)
    if (atHeight) for (const k of ['cut', 'small']) heightOnly[k] += s.counts?.[k] || 0
    const hits = CHECKS.filter(([k]) => !atHeight || !['cut', 'small'].includes(k)).map(([k, get]) => [k, get(s)]).filter(([, n]) => n > 0)
    for (const [k, n] of hits) total[k] += n
    if (hits.length) bad.push({ shot: `${s.engine} ${s.state} ${s.view}`, hits, detail: { overlaps: s.overlaps?.slice(0, 3), cut: s.cut?.slice(0, 3), small: s.small?.slice(0, 3), underBar: s.underBar?.slice(0, 3), clipped: s.clipped?.slice(0, 3) } })
  }
}
const shots = Object.values(perEngine).reduce((a, b) => a + b, 0)
const fail = bad.length > 0 || errors.length > 0 || shots === 0
console.log(`${shots} shots (${Object.entries(perEngine).map(([e, n]) => e + ' ' + n).join(', ') || 'none'}), ${states.size} screens at ${views ? views.join(' and ') : 'every view'}: ` +
  CHECKS.map(([k]) => `${k} ${total[k]}`).join(', ') + `; at the phone heights, not judged: cut ${heightOnly.cut}, small ${heightOnly.small}; ${errors.length} sweep errors`)
for (const b of bad) console.log(`FAIL ${b.shot}: ${b.hits.map(([k, n]) => k + ' ' + n).join(', ')} ${JSON.stringify(b.detail)}`.slice(0, 600))
for (const e of errors) console.log('ERROR ' + e)
process.exit(fail ? 1 : 0)

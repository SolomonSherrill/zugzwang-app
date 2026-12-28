// DESIGN-1 B1 (DESIGN.md "DESIGN-1"): the code sweep's hit list, read only. For every component under desktop/src (.svelte, the
// .css files and the .ts files that write styles; tests and the harness out), every line that matches the page's A-D and UX-1's
// objective rules, by category, as JSON, a per-file summary and one Markdown table per folder. Verdicts are added per folder by
// readers (Explore agents) into review/scratch/design1/b1/verdicts-<folder>.md.
//   node tools/design1/sweep.mjs [outDir]
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const outDir = process.argv[2] ? path.resolve(process.argv[2]) : path.join(repo, 'review', 'scratch', 'design1', 'b1')
fs.mkdirSync(outDir, { recursive: true })
const src = path.join(repo, 'desktop', 'src')
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)])
const all = walk(src).filter((f) => /\.(svelte|css|ts)$/.test(f) && !/\.test\.ts$|\.d\.ts$|rpc\.gen\.ts$/.test(f))
const tokens = fs.readFileSync(path.join(src, 'lib', 'styles', 'tokens.css'), 'utf8')
const tokenHex = new Set([...tokens.matchAll(/#[0-9a-fA-F]{3,8}\b/g)].map((m) => m[0].toLowerCase()))
const SPACE = new Set([0, 1, 2, 4, 6, 8, 12, 16, 20, 24, 28])
const RADII = new Set(['4px', '6px', '8px', '9999px', '50%', '0', '0px'])
// zone: 'script' | 'style' | 'markup' (a .css file is all style; a .ts file all script)
const CHECKS = [
  ['transition', 'a CSS transition', (l, z) => z !== 'script' && /(^|[\s;{"'])transition(-duration|-timing-function)?\s*:/.test(l)],
  ['animation', 'a CSS animation or keyframes', (l, z) => z !== 'script' && (/(^|[\s;{"'])animation(-duration|-name|-timing-function)?\s*:/.test(l) || /@keyframes/.test(l))],
  ['svelteTransition', 'a Svelte transition or animate directive', (l, z) => z === 'markup' && /\s(transition|in|out|animate):[a-z]/.test(l)],
  ['jsMotion', 'motion from script (Web Animations, a timed style change, requestAnimationFrame)', (l, z) => z === 'script' && /\.animate\(|requestAnimationFrame|style\.transition|style\.animation|svelte\/(transition|animate|motion)|\btweened\b|\bTween\b|\bspring\(|\bSpring\b/.test(l)],
  ['duration', 'a duration literal (ms or s) in a style', (l, z) => z !== 'script' && /(transition|animation)/.test(l) && /\b\d+(\.\d+)?m?s\b/.test(l) && !/var\(--(motion|dur|speed)/.test(l)],
  ['durationScript', 'a duration in script near motion', (l, z) => z === 'script' && /(duration|delay)\s*[:=]\s*\d+/.test(l)],
  ['easing', 'an easing literal', (l, z) => z !== 'script' && /(transition|animation)/.test(l) && /\b(ease|ease-in|ease-out|ease-in-out|linear|cubic-bezier\(|steps\()/.test(l)],
  ['reducedMotion', 'prefers-reduced-motion handling', (l) => /prefers-reduced-motion|reducedMotion|reduceMotion/.test(l)],
  ['hex', 'a raw hex colour', (l, z) => /#[0-9a-fA-F]{3}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{8}\b/.test(l.replace(/\/\/.*$|\/\*.*?\*\//g, '').replace(/href="#[^"]*"/g, '')) && !/^\s*(\/\/|\*|\/\*)/.test(l) && !/[&]#\d|&#x/.test(l)],
  ['rgb', 'a raw rgb()/rgba()/hsl() colour', (l) => /\b(rgba?|hsla?)\(\s*\d/.test(l) && !/^\s*(\/\/|\*)/.test(l)],
  ['radius', 'a border-radius off the four tokens', (l, z) => z !== 'script' && /border(-[a-z-]+)?-radius\s*:/.test(l) && !/var\(--radius-/.test(l) && [...l.replace(/.*radius\s*:/, '').matchAll(/(\d+(\.\d+)?(px|%)|\b0\b)/g)].some((m) => !RADII.has(m[1]))],
  ['radiusTs', 'a radius set from script', (l, z) => z === 'script' && /borderRadius|border-radius|roundRect|\bradius\s*[:=]\s*\d/.test(l)],
  ['spacing', 'padding, margin or gap in px off the spacing scale', (l, z) => z !== 'script' && /(^|[\s;{])(padding|margin|gap|row-gap|column-gap)(-[a-z]+)?\s*:/.test(l) && !/var\(--space/.test(l) && [...l.replace(/.*?:/, '').matchAll(/(-?\d+(\.\d+)?)px/g)].some((m) => !SPACE.has(Math.abs(+m[1])))],
  ['hover', ':hover', (l, z) => z !== 'script' && /:hover/.test(l)],
  ['active', ':active (press feedback)', (l, z) => z !== 'script' && /:active\b/.test(l)],
  ['focus', ':focus-visible / :focus / :focus-within', (l, z) => z !== 'script' && /:focus(-visible|-within)?\b/.test(l)],
  ['disabled', 'a disabled style or attribute', (l) => /:disabled|\[disabled\]|aria-disabled|\bdisabled=\{|\bdisabled\b(?=[\s>])/.test(l)],
  ['opacityDisabled', 'opacity on a disabled control', (l, z) => z !== 'script' && /opacity\s*:\s*0?\.\d/.test(l)],
  ['title', 'a native title tooltip', (l, z) => z === 'markup' && /\stitle=/.test(l)],
  ['tooltip', 'a custom tooltip', (l) => /[Tt]ooltip|data-tip|role="tooltip"/.test(l)],
  ['escape', 'an Escape handler', (l) => /'Escape'|"Escape"|Esc\b/.test(l)],
  ['clickOutside', 'a click-outside handler', (l) => /clickOutside|click-outside|contains\(e(v|vent)?\.target|pointerdown.*window|window\.addEventListener\('(mouse|pointer)down'|onclick=\{close|outside/.test(l)],
  ['copy', 'a copy to the clipboard', (l) => /clipboard|writeText|copyText|Copied|Copy\b/.test(l)],
  ['toast', 'a toast or a transient notice', (l) => /[Tt]oast|snackbar|flash\(/.test(l)],
  ['loading', 'a loading state', (l) => /loading|Loading|skeleton|Skeleton|spinner|pending/.test(l)],
  ['tabular', 'tabular figures', (l) => /tabular-nums|font-variant-numeric/.test(l)],
  ['hoverMoves', 'a hover that changes size or position (transform, margin, padding, border width, font-weight)', (l, z, sel) => z !== 'script' && /:hover/.test(sel) && /(^|[\s;{])(transform|margin|padding|border-width|font-weight|width|height|top|left)\s*:/.test(l)],
  ['zIndex', 'a z-index', (l, z) => z !== 'script' && /z-index\s*:/.test(l)],
  ['shadow', 'a box-shadow (not the focus ring)', (l, z) => z !== 'script' && /box-shadow\s*:/.test(l) && !/var\(--shadow-popover|var\(--focus|none/.test(l)],
]
const hits = []
const perFile = []
for (const abs of all) {
  const rel = path.relative(repo, abs)
  const text = fs.readFileSync(abs, 'utf8')
  const lines = text.split('\n')
  let zone = abs.endsWith('.css') ? 'style' : abs.endsWith('.ts') ? 'script' : 'markup', sel = ''
  const counts = {}
  lines.forEach((l, i) => {
    if (abs.endsWith('.svelte')) { if (/^<script/.test(l)) zone = 'script'; else if (/^<style/.test(l)) zone = 'style' }
    if (zone === 'style' && /\{\s*$/.test(l)) sel = l
    for (const [id, , test] of CHECKS) if (test(l, zone, sel)) { hits.push({ file: rel, line: i + 1, check: id, text: l.trim().slice(0, 180) }); counts[id] = (counts[id] || 0) + 1 }
    if (abs.endsWith('.svelte') && (/^<\/script>/.test(l) || /^<\/style>/.test(l))) zone = 'markup'
  })
  const controls = (text.match(/<button\b|<a\s[^>]*href|role="button"|<input\b|<select\b|role="tab"|role="menuitem"|role="option"/g) || []).length
  perFile.push({ file: rel, lines: lines.length, controls, ...counts })
}
// files that only matter when they hold styles or motion: keep every .svelte and .css, and .ts with any hit
const kept = perFile.filter((f) => !f.file.endsWith('.ts') || Object.keys(f).length > 3)
const keptHits = hits.filter((h) => kept.some((f) => f.file === h.file))
fs.writeFileSync(path.join(outDir, 'hits.json'), JSON.stringify(keptHits, null, 1))
fs.writeFileSync(path.join(outDir, 'files.json'), JSON.stringify(kept, null, 1))
const durations = {}
for (const h of keptHits.filter((h) => h.check === 'duration' || h.check === 'durationScript' || h.check === 'animation' || h.check === 'transition' || h.check === 'svelteTransition')) for (const m of h.text.matchAll(/\b(\d+(?:\.\d+)?)(ms|s)\b/g)) { const ms = m[2] === 's' ? Math.round(+m[1] * 1000) : +m[1]; durations[ms] = (durations[ms] || 0) + 1 }
const hexes = {}
for (const h of keptHits.filter((h) => h.check === 'hex')) for (const m of h.text.matchAll(/#[0-9a-fA-F]{3,8}\b/g)) { const k = m[0].toLowerCase(); hexes[k] = (hexes[k] || 0) + 1 }
const radii = {}
for (const h of keptHits.filter((h) => h.check === 'radius')) for (const m of h.text.replace(/.*radius\s*:/, '').matchAll(/(\d+(?:\.\d+)?(?:px|%))/g)) radii[m[1]] = (radii[m[1]] || 0) + 1
const summary = {
  measured: new Date().toISOString(), files: { svelte: kept.filter((f) => f.file.endsWith('.svelte')).length, css: kept.filter((f) => f.file.endsWith('.css')).length, ts: kept.filter((f) => f.file.endsWith('.ts')).length },
  hits: keptHits.length, byCheck: {}, filesByCheck: {}, durationsMs: durations, hexInComponents: hexes, hexOnTokens: Object.fromEntries(Object.entries(hexes).filter(([k]) => tokenHex.has(k))), radiiOffTokens: radii,
  filesWithMotion: kept.filter((f) => f.transition || f.animation || f.svelteTransition || f.jsMotion).map((f) => f.file),
  filesWithMotionNoReducedMotion: kept.filter((f) => (f.transition || f.animation || f.svelteTransition || f.jsMotion) && !f.reducedMotion).map((f) => f.file),
  filesWithControlsNoHover: kept.filter((f) => f.controls && !f.hover).map((f) => f.file),
  filesWithControlsNoActive: kept.filter((f) => f.controls && !f.active).length,
  filesWithControlsNoFocusStyle: kept.filter((f) => f.controls && !f.focus).map((f) => f.file),
}
for (const [id] of CHECKS) { const hs = keptHits.filter((h) => h.check === id); summary.byCheck[id] = hs.length; summary.filesByCheck[id] = new Set(hs.map((h) => h.file)).size }
fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 1))
const byFolder = {}
for (const h of keptHits) { const parts = h.file.split('/'); const f = parts.slice(0, Math.min(4, parts.length - 1)).join('/'); (byFolder[f] ||= []).push(h) }
for (const [f, hs] of Object.entries(byFolder)) {
  const md = ['# ' + f + ' — hits (tools/design1/sweep.mjs)', '', '| file:line | check | text |', '|---|---|---|']
  for (const h of hs) md.push('| ' + h.file + ':' + h.line + ' | ' + h.check + ' | ' + '\x60' + h.text.replace(/\|/g, '\\|').replace(/\x60/g, "'") + '\x60' + ' |')
  fs.writeFileSync(path.join(outDir, 'hits-' + f.replace(/\//g, '_') + '.md'), md.join('\n') + '\n')
}
console.log(JSON.stringify({ files: summary.files, hits: summary.hits, byCheck: summary.byCheck, filesByCheck: summary.filesByCheck, folders: Object.fromEntries(Object.entries(byFolder).map(([k, v]) => [k, v.length])) }))

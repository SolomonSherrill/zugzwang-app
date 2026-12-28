// WEB-1c B1 (WEB.md V1): the code sweep's hit list. For every .svelte file the website ships (review/scratch/web1c/shipped-sources.txt,
// from the web build's source maps), every line that matches the phone checklist, by category, as JSON and one Markdown table per folder.
// The verdicts (fine, with why; or fix) are added per folder by readers (Explore agents) into review/scratch/web1c/sweep/<folder>.md.
//   node tools/web1c/sweep.mjs
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const outDir = path.join(repo, 'review', 'scratch', 'web1c', 'sweep')
fs.mkdirSync(outDir, { recursive: true })
const files = fs.readFileSync(path.join(repo, 'review', 'scratch', 'web1c', 'shipped-sources.txt'), 'utf8').split('\n').filter((s) => s.endsWith('.svelte'))
const CHECKS = [
  ['width100', 'a fixed width, column or basis of 100 px or more', (l, zone) => zone !== 'script' && /(^|[\s;{"'])(width|min-width|flex-basis|flex|grid-template-columns|grid-template|grid-auto-columns|columns|inline-size|min-inline-size)\s*:[^;]*?\b([1-9]\d{2,})px/.test(l)],
  ['vh100', '100vh', (l) => /100d?vh|100svh/.test(l) && !/100svh|100dvh/.test(l) || /\b100vh\b/.test(l)],
  ['hover', ':hover (hover-only behaviour?)', (l, zone) => zone === 'style' && /:hover/.test(l)],
  ['title', 'a title tooltip', (l, zone) => zone === 'markup' && /\stitle=/.test(l)],
  ['small', 'a size under 44 px on a control', (l, zone, sel) => zone === 'style' && /(button|btn|icon|chip|\btab|\.x\b|close|toggle|seg|pill|arrow|nav)/i.test(sel) && /(^|[\s;{])(height|min-height|width|min-width)\s*:\s*([1-3]?\d|4[0-3])px/.test(l)],
  ['keyboard', 'a key handler (keyboard-only action?)', (l, zone) => /onkeydown|onkeyup|onkeypress|on:keydown|on:keyup|'keydown'|"keydown"|'keyup'/.test(l)],
  ['words', 'desktop words in what it shows', (l, zone) => zone === 'markup' && /\b(click|Click|clicks|Quit|quit|hover|Hover|keyboard|Keyboard|shortcut|Shortcut|right-click|double-click|drag|Drag)\b|⌘|Ctrl\b/.test(l)],
  ['table', 'a table', (l, zone) => zone === 'markup' && /<table\b|role="table"|role="grid"/.test(l)],
  ['drag', 'drag handlers (drag-only control?)', (l) => /ondrag|draggable|on:drag|pointermove|onpointermove|mousemove|onmousemove/.test(l)],
  ['cmdmenu', 'the command menu or key hints', (l) => /CommandMenu|commandMenu|ShortcutsSheet|<kbd|\bkbd\b|keyHint|shortcutHint|data-shortcut/.test(l)],
]
const all = []
for (const rel of files) {
  const abs = path.join(repo, 'desktop', rel)
  if (!fs.existsSync(abs)) continue
  const lines = fs.readFileSync(abs, 'utf8').split('\n')
  let zone = 'markup', sel = ''
  lines.forEach((l, i) => {
    if (/^<script/.test(l)) zone = 'script'
    else if (/^<style/.test(l)) zone = 'style'
    if (zone === 'style' && /\{\s*$/.test(l)) sel = l
    for (const [id, , test] of CHECKS) if (test(l, zone, sel)) all.push({ file: 'desktop/' + rel, line: i + 1, check: id, text: l.trim().slice(0, 160) })
    if (/^<\/script>/.test(l) || /^<\/style>/.test(l)) zone = 'markup'
  })
}
fs.writeFileSync(path.join(outDir, 'hits.json'), JSON.stringify(all, null, 1))
const byFolder = {}
for (const h of all) { const f = h.file.split('/').slice(0, 4).join('/'); (byFolder[f] ||= []).push(h) }
const summary = { files: files.length, hits: all.length, byCheck: {}, filesByCheck: {}, folders: {} }
for (const [id] of CHECKS) { const hs = all.filter((h) => h.check === id); summary.byCheck[id] = hs.length; summary.filesByCheck[id] = new Set(hs.map((h) => h.file)).size }
for (const [f, hs] of Object.entries(byFolder)) {
  summary.folders[f] = hs.length
  const md = ['# ' + f + ' — hits (tools/web1c/sweep.mjs)', '', '| file:line | check | text |', '|---|---|---|']
  for (const h of hs) md.push('| ' + h.file + ':' + h.line + ' | ' + h.check + ' | `' + h.text.replace(/\|/g, '\\|').replace(/`/g, "'") + '` |')
  fs.writeFileSync(path.join(outDir, 'hits-' + f.replace(/\//g, '_') + '.md'), md.join('\n') + '\n')
}
fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 1))
console.log(JSON.stringify(summary))

// DESIGN-1b B2 (his yes on t-spacing, 2026-12-14): every gap, padding and margin off the 4 px scale (--space-1..8: 4, 6, 8, 12, 16, 20, 24,
// 28 px) moved to the nearest step, a tie going down (the rule his read's shot drew). Left: 1 px and less (a hairline), over 28 px (the
// scale's end: a column's own width), and a declaration whose line says "token-exempt:" and why.
//   node tools/design1/spacing.mjs [--write]      (lists what is off the scale; --write moves it)
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join, relative, resolve } from 'node:path'

const SRC = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', 'desktop', 'src')
const STEPS = [4, 6, 8, 12, 16, 20, 24, 28]
const WRITE = process.argv.includes('--write')
const DECL = /(?<![\w-])((?:(?:row|column)-)?gap|(?:padding|margin)(?:-(?:top|right|bottom|left))?)(\s*:\s*)([^;}]+)/g
const nearest = (v) => STEPS.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a))
const off = (v) => Math.abs(v) > 1 && Math.abs(v) < 28 && !STEPS.includes(Math.abs(v))
const token = (v) => (Math.abs(v) <= 1 || Math.abs(v) > 28 ? v + 'px' : v < 0 ? 'calc(-1 * var(--space-' + (STEPS.indexOf(nearest(-v)) + 1) + '))' : 'var(--space-' + (STEPS.indexOf(nearest(v)) + 1) + ')')
let moved = 0
const files = new Set()
function walk(d) {
  for (const n of readdirSync(d)) {
    const p = join(d, n)
    if (statSync(p).isDirectory()) walk(p)
    else if (/\.(svelte|css)$/.test(n) && n !== 'tokens.css') one(p)
  }
}
function one(p) {
  let inStyle = p.endsWith('.css')
  const lines = readFileSync(p, 'utf8').split('\n').map((text, i) => {
    if (/^<style/.test(text)) { inStyle = true; return text }
    if (/^<\/style/.test(text)) inStyle = false
    if (!inStyle || /token-exempt:/.test(text)) return text
    const cut = text.indexOf('/*'), code = cut < 0 ? text : text.slice(0, cut), rest = cut < 0 ? '' : text.slice(cut)
    return code.replace(DECL, (all, prop, colon, value) => {
      const px = [...value.matchAll(/(?<![\w.])(-?\d*\.?\d+)px/g)].map((m) => Number(m[1]))
      if (!px.some(off)) return all
      moved++; files.add(p)
      const next = value.replace(/(?<![\w.])(-?\d*\.?\d+)px/g, (_, v) => token(Number(v)))
      if (!WRITE) console.log(relative(SRC, p).split('\\').join('/') + ':' + (i + 1) + ' ' + prop + ': ' + value.trim() + '  ->  ' + next.trim())
      return prop + colon + next
    }) + rest
  })
  if (WRITE) writeFileSync(p, lines.join('\n'))
}
walk(SRC)
console.log(moved + ' declarations in ' + files.size + ' files ' + (WRITE ? 'moved' : 'off the scale'))

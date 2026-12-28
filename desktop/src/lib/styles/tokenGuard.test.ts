/**
 * DESIGN-1 C6 (DS-E): the design tokens' guard. Every duration, colour, radius and spacing in a component's styles comes from tokens.css
 * (design/tokens.json), and every motion has a reduced-motion answer. A line that must keep its own value says why on the line, in a
 * comment starting "token-exempt:"; the board's own colours (its themes, its marks, the move-quality hues the canvas draws) are the
 * allowlist below, by file.
 */
import { describe, expect, test } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const SRC = join(__dirname, '..', '..')
/** files whose own colours are the board's or a palette the tokens mirror (the board themes, the arrow colours, the quality hues) */
export const HEX_ALLOW = ['lib/board/boardThemes.ts', 'lib/board/marks.ts', 'lib/classification.ts', 'lib/styles/tokens.css', 'lib/styles/tokensGen.ts']

/** the spacing scale, --space-1 to --space-8 */
const SPACE = [4, 6, 8, 12, 16, 20, 24, 28]

function walk(dir: string, out: string[] = []): string[] {
  for (const n of readdirSync(dir)) {
    const p = join(dir, n)
    if (statSync(p).isDirectory()) walk(p, out)
    else if (/\.(svelte|css)$/.test(n) && !/\.test\./.test(n)) out.push(p)
  }
  return out
}

export type Breach = { file: string; line: number; rule: string; text: string }

/** the style lines of a file: a .css file whole, a .svelte file's <style> block and its style="" and style: values */
function styleLines(path: string): { line: number; text: string; inStyle: boolean }[] {
  const lines = readFileSync(path, 'utf8').split('\n')
  let inStyle = path.endsWith('.css')
  return lines.map((text, i) => {
    if (/^<style/.test(text)) inStyle = true
    const r = { line: i + 1, text, inStyle }
    if (/^<\/style/.test(text)) inStyle = false
    return r
  })
}

const stripComments = (s: string) => s.replace(/\/\*.*?\*\//g, '').replace(/\/\/.*$/, '')

export function scan(): Breach[] {
  const out: Breach[] = []
  for (const path of walk(SRC)) {
    const file = relative(SRC, path).split('\\').join('/')
    if (file === 'lib/styles/tokens.css') continue
    let comment = false
    // a declaration can run over several lines (transition: a, b, c;): the lines are joined until its ';'
    let open: { line: number; text: string; code: string; exempt: boolean } | null = null
    const check = (d: { line: number; text: string; code: string; exempt: boolean }) => {
      if (d.exempt) return
      const code = d.code
      if (/\b(transition|animation)(-duration|-delay|-timing-function)?\s*:/.test(code)) {
        const bare = code.replace(/var\([^)]*\)/g, '')
        const dur = bare.match(/(?<![\w.-])\d*\.?\d+m?s\b/g)?.filter((x) => !/^0m?s$/.test(x))
        if (dur?.length) out.push({ file, line: d.line, rule: 'duration not a motion token', text: d.text })
        if (/\b(ease-in-out|ease-in|ease-out|ease|linear)\b|cubic-bezier\(|steps\(/.test(bare.replace(/^[^:]*:/, '')))
          out.push({ file, line: d.line, rule: 'easing not the --ease token', text: d.text })
      }
      if (!HEX_ALLOW.includes(file) && /#[0-9a-fA-F]{3,8}\b/.test(code.replace(/var\(--[\w-]+\)/g, '')))
        out.push({ file, line: d.line, rule: 'hex colour not a token', text: d.text })
      // DESIGN-1b (his yes on t-spacing): a gap, padding or margin over 1 px and under 28 px is a step of the scale (tools/design1/spacing.mjs moves one)
      for (const m of code.matchAll(/(?<![\w-])(?:(?:row|column)-)?(?:gap|(?:padding|margin)(?:-(?:top|right|bottom|left))?)\s*:\s*([^;}]+)/g))
        if ([...m[1].matchAll(/(?<![\w.])-?(\d*\.?\d+)px/g)].some((x) => Number(x[1]) > 1 && Number(x[1]) < 28 && !SPACE.includes(Number(x[1]))))
          out.push({ file, line: d.line, rule: 'spacing off the scale', text: d.text })
      const r = code.match(/border(?:-[a-z-]+)?-radius\s*:\s*([^;]+)/)
      if (r && !/^((var\(--radius-[a-z]+\)|0(px)?)\s*)+$|^inherit$/.test(r[1].trim()))
        out.push({ file, line: d.line, rule: 'radius not a token', text: d.text })
    }
    for (const { line, text, inStyle } of styleLines(path)) {
      if (!inStyle) {
        // the markup's own style: directives and style="" attributes
        if (file.endsWith('.svelte')) {
          for (const m of text.matchAll(/style:(border(?:-[a-z-]+)?-radius|transition|animation)[a-z-]*=("[^"]*"|\{[^}]*\})/g))
            if (!/var\(--(radius|motion)-/.test(m[2])) out.push({ file, line, rule: 'inline ' + m[1] + ' not a token', text: text.trim() })
          // a computed value too: style:padding-left="{depth * 14}px"
          for (const m of text.matchAll(/style:((?:row-|column-)?gap|(?:padding|margin)[a-z-]*)="([^"]*)"/g))
            if (!/token-exempt:/.test(text) && [...m[2].matchAll(/(\d*\.?\d+)(?:\})?px/g)].some((x) => Number(x[1]) > 1 && Number(x[1]) < 28 && !SPACE.includes(Number(x[1]))))
              out.push({ file, line, rule: 'spacing off the scale', text: text.trim() })
          for (const m of text.matchAll(/style="([^"]*)"/g)) check({ line, text: text.trim(), code: m[1], exempt: /token-exempt:/.test(text) })
        }
        continue
      }
      // a multi-line comment's lines are not declarations
      let t = text
      if (comment) { const e = t.indexOf('*/'); if (e < 0) continue; t = t.slice(e + 2); comment = false }
      const o = t.lastIndexOf('/*'); if (o >= 0 && t.indexOf('*/', o) < 0) { t = t.slice(0, o); comment = true }
      const code = stripComments(t)
      if (open) {
        open.code += ' ' + code
        open.exempt ||= /token-exempt:/.test(text)
        if (code.includes(';') || code.includes('}')) { check(open); open = null }
        continue
      }
      const d = { line, text: text.trim(), code, exempt: /token-exempt:/.test(text) }
      if (/^\s*[a-z-]+\s*:/.test(code) && !/[;{}]/.test(code) && /\b(transition|animation|border(?:-[a-z-]+)?-radius)/.test(code)) { open = d; continue }
      check(d)
    }
  }
  // the scripts' colours: a hex string in a .ts file is the board's own (HEX_ALLOW) or a token's
  for (const path of walkTs(SRC)) {
    const file = relative(SRC, path).split('\\').join('/')
    if (HEX_ALLOW.includes(file)) continue
    readFileSync(path, 'utf8').split('\n').forEach((text, i) => {
      if (/token-exempt:/.test(text)) return
      if (/['"`]#[0-9a-fA-F]{3,8}['"`]/.test(stripComments(text))) out.push({ file, line: i + 1, rule: 'hex colour not a token (script)', text: text.trim() })
    })
  }
  return out
}

function walkTs(dir: string, out: string[] = []): string[] {
  for (const n of readdirSync(dir)) {
    const p = join(dir, n)
    if (statSync(p).isDirectory()) walkTs(p, out)
    else if (/\.ts$/.test(n) && !/\.(test|d)\.ts$/.test(n) && !/\.browser\.test\./.test(n)) out.push(p)
  }
  return out
}

/** the motion a script starts: element.animate(...) and a chessground animation length; each file that has one reads reducedMotion() */
export function scriptMotion(): Breach[] {
  const out: Breach[] = []
  for (const path of walk(SRC)) {
    const file = relative(SRC, path).split('\\').join('/')
    if (!file.endsWith('.svelte')) continue
    const src = readFileSync(path, 'utf8')
    // a board's animation length that is 0, or comes through phoneMs() (phoneMotion.ts: 0 under reduced motion), needs nothing more
    const boards = [...src.matchAll(/animationMs=\{([^}]*)\}/g)].filter((m) => !/^\s*0\s*$|phoneMs\(/.test(m[1]))
    const uses = boards.length > 0 || /\.animate\(|\b(in|out|transition):[a-z]/.test(src)
    if (uses && !/reducedMotion\(\)/.test(src))
      out.push({ file, line: 0, rule: 'motion started by script without reducedMotion()', text: '' })
  }
  return out
}

describe('DESIGN-1 C6 (DS-E): the tokens guard', () => {
  test('every duration, easing, hex colour, radius and spacing in the styles is a token (or says token-exempt: and why)', () => {
    const b = scan()
    expect(b.map((x) => `${x.file}:${x.line} ${x.rule}: ${x.text}`)).toEqual([])
  })
  test('reduced motion: app.css stills every animation and transition under data-reduce-motion, and App sets it', () => {
    const css = readFileSync(join(SRC, 'app.css'), 'utf8')
    expect(css).toMatch(/:root\[data-reduce-motion\] \*[\s\S]*?animation-duration: 0s !important;[\s\S]*?transition-duration: 0s !important;/)
    expect(readFileSync(join(SRC, 'App.svelte'), 'utf8')).toMatch(/toggleAttribute\('data-reduce-motion', reducedMotion\(\)\)/)
  })
  // DESIGN-1b: his six ideas are on in every build (desktop, packaged, website are built from these sources): nothing reads a switch or ?ideas
  test('no idea is behind a switch, and no page reads ?ideas', () => {
    const left: string[] = []
    for (const p of [...walk(SRC), ...walkTs(SRC)]) if (/data-idea|design1\.ideas|\bideas\.svelte\b|['"`]ideas['"`]|[?&]ideas\b/.test(readFileSync(p, 'utf8'))) left.push(relative(SRC, p))
    expect(left).toEqual([])
  })
  test('motion started by a script reads reducedMotion()', () => {
    expect(scriptMotion().map((x) => x.file)).toEqual([])
  })
})

/**
 * OPEN-6 E1 (DESIGN.md "OPEN-6" E): "a token for it in tokens.css; no screen hard-codes the colour". Every source file under
 * src/ is read for the accent's value (#8B8FF8, or 139, 143, 248 in rgb or rgba); it may appear only in tokens.css (the
 * tokens) and in the board's own colours, approved before the rule (app.css's premove dots and purple mark, BOARD-1; marks.ts's
 * mark palette), each listed here with its line's text.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const src = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const ACCENT = /#8b8ff8|139,\s*143,\s*248/i
const ALLOWED: [string, RegExp][] = [
  ['lib/styles/tokens.css', /^\s*--(focus|yours|yours-mid|yours-soft):/],
  ['app.css', /^cg-board square\.(mk-purple|premove-dest|oc\.premove-dest|current-premove)|^\s*background(-color)?: (radial-gradient\()?.*rgba\(139, 143, 248, 0\.(45|35)\)/],
  ['lib/board/marks.ts', /^\s*purple: '#8B8FF8',/],
]

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n)
    if (statSync(p).isDirectory()) return files(p)
    return /\.(svelte|css|ts)$/.test(n) && !/\.test\.ts$/.test(n) ? [p] : []
  })
}

describe('OPEN-6 E: the accent only through its tokens', () => {
  it('no source file hard-codes #8B8FF8 outside the tokens and the board', () => {
    const hits: string[] = []
    for (const f of files(src)) {
      const rel = relative(src, f).split(sep).join('/') // the listed paths are POSIX; Windows' are not (0.1.0-beta.24's CI)
      readFileSync(f, 'utf8').split('\n').forEach((line, i) => {
        if (!ACCENT.test(line)) return
        const ok = ALLOWED.some(([file, re]) => file === rel && re.test(line))
        if (!ok) hits.push(`${rel}:${i + 1}: ${line.trim()}`)
      })
    }
    expect(hits).toEqual([])
  })
})

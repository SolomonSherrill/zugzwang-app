/// <reference types="node" />
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import type { Key } from 'chessground/types'
import {
  ARROW_OPACITY,
  MARK_HEX,
  SQUARE_OPACITY,
  markVars,
  squareHex,
  swatchFill,
  DASH,
  GAP,
  HEAD_LEN,
  STROKE,
  arrowGeometry,
  center,
  isDrawPress,
  isKnightMove,
  squareAt,
  squareClasses,
  toggleMark,
  userMarkColor,
  type Mark,
  dashedShaft,
  DASH_UNDER_HEAD,
} from './marks'

const none = { ctrlKey: false, metaKey: false, altKey: false, shiftKey: false }

describe('the drawing colours (B1, as on Chess.com)', () => {
  it('an arrow is yellow and a square red by default', () => {
    expect(userMarkColor('arrow', none, false)).toBe('yellow')
    expect(userMarkColor('square', none, false)).toBe('red')
  })
  it('Ctrl swaps them off macOS; Cmd swaps them on macOS, where Ctrl does nothing', () => {
    expect(userMarkColor('arrow', { ...none, ctrlKey: true }, false)).toBe('red')
    expect(userMarkColor('square', { ...none, ctrlKey: true }, false)).toBe('yellow')
    expect(userMarkColor('arrow', { ...none, metaKey: true }, true)).toBe('red')
    expect(userMarkColor('square', { ...none, metaKey: true }, true)).toBe('yellow')
    expect(userMarkColor('arrow', { ...none, ctrlKey: true }, true)).toBe('yellow')
    expect(userMarkColor('arrow', { ...none, metaKey: true }, false)).toBe('yellow')
  })
  it('Alt is blue, Shift green, for both', () => {
    for (const k of ['arrow', 'square'] as const) {
      expect(userMarkColor(k, { ...none, altKey: true }, false)).toBe('blue')
      expect(userMarkColor(k, { ...none, shiftKey: true }, true)).toBe('green')
    }
  })
  it('the right button draws; on macOS Ctrl with the main button is a right-click', () => {
    expect(isDrawPress({ button: 2, ctrlKey: false }, false)).toBe(true)
    expect(isDrawPress({ button: 0, ctrlKey: false }, true)).toBe(false)
    expect(isDrawPress({ button: 0, ctrlKey: true }, true)).toBe(true)
    expect(isDrawPress({ button: 0, ctrlKey: true }, false)).toBe(false)
  })
})

describe('drawing a mark again (B1)', () => {
  const a: Mark = { kind: 'arrow', from: 'e2', to: 'e4', color: 'yellow' }
  it('the same mark in the same colour removes it', () => {
    expect(toggleMark(toggleMark([], a), a)).toEqual([])
  })
  it('in another colour it takes that colour', () => {
    expect(toggleMark([a], { ...a, color: 'blue' })).toEqual([{ ...a, color: 'blue' }])
  })
  it('a square and an arrow on the same square are different marks', () => {
    const s: Mark = { kind: 'square', sq: 'e2', color: 'red' }
    expect(toggleMark([a], s)).toHaveLength(2)
  })
})

describe('one geometry (B2)', () => {
  it('square centres follow the orientation', () => {
    expect(center('a1', 'white')).toEqual({ x: 0.5, y: 7.5 })
    expect(center('a1', 'black')).toEqual({ x: 7.5, y: 0.5 })
    expect(center('h4', 'black')).toEqual({ x: 0.5, y: 3.5 })
  })
  it("the head's tip is the target square's centre; the shaft starts 14/78 from the origin", () => {
    const g = arrowGeometry('e2', 'e4', 'white')
    expect(g.tip).toEqual(center('e4', 'white'))
    expect(g.shaft[0].y).toBeCloseTo(6.5 - 14 / 78, 9)
    expect(g.shaft[1].y).toBeCloseTo(4.5 + HEAD_LEN, 9)
    expect(g.bent).toBe(false)
  })
  it("matches R8MissedTactic's dashed check h4-e1 (Black's view, 78 px squares)", () => {
    const g = arrowGeometry('h4', 'e1', 'black')
    const px = (v: number) => Math.round(v * 78 * 10) / 10
    expect([px(g.shaft[0].x), px(g.shaft[0].y)]).toEqual([48.9, 263.1])
    expect([px(g.tip.x), px(g.tip.y)]).toEqual([273, 39])
    const corners = [g.head[1], g.head[2]].map((p) => [px(p.x), px(p.y)]).sort((a, b) => a[0] - b[0])
    expect(corners).toEqual([
      [239.9, 44.5],
      [267.5, 72.1],
    ])
  })
  it('a knight move is an L, the long leg first (R8IgnoredThreat Nd5-b6)', () => {
    expect(isKnightMove('d5', 'b6')).toBe(true)
    expect(isKnightMove('d5', 'd7')).toBe(false)
    const g = arrowGeometry('d5', 'b6', 'black')
    const px = (v: number) => Math.round(v * 78 * 10) / 10
    expect(g.bent).toBe(true)
    expect(g.shaft.map((p) => [px(p.x), px(p.y)])).toEqual([
      [365, 351],
      [507, 351],
      [507, 401.7],
    ])
    expect([px(g.tip.x), px(g.tip.y)]).toEqual([507, 429])
    // a knight move covering two ranks goes along the ranks first
    const v = arrowGeometry('g1', 'f3', 'white')
    expect(v.shaft[1]).toEqual({ x: center('g1', 'white').x, y: center('f3', 'white').y })
  })
  it('FIX-1 G3: a check\'s dashes are laid from the head back and fitted to the shaft: whole dashes at both ends', () => {
    for (const [from, to, o] of [['h4', 'e1', 'black'], ['e8', 'e1', 'white'], ['a1', 'h8', 'white'], ['b3', 'g8', 'white'], ['c3', 'c4', 'white']] as const) {
      const g = arrowGeometry(from, to, o)
      const s = dashedShaft(g) // in the board's 800-unit viewBox, read back in squares
      const pts = [...s.d.matchAll(/[ML]([\d.-]+) ([\d.-]+)/g)].map((m) => ({ x: Number(m[1]) / 100, y: Number(m[2]) / 100 }))
      // it starts under the head, DASH_UNDER_HEAD past the base, and ends at the shaft's start
      const base = g.shaft[g.shaft.length - 1]
      expect(Math.hypot(pts[0].x - base.x, pts[0].y - base.y)).toBeCloseTo(DASH_UNDER_HEAD, 2)
      expect(Math.hypot(pts[0].x - g.tip.x, pts[0].y - g.tip.y)).toBeLessThan(HEAD_LEN)
      expect(pts[pts.length - 1].x).toBeCloseTo(g.shaft[0].x, 2)
      expect(pts[pts.length - 1].y).toBeCloseTo(g.shaft[0].y, 2)
      expect(pts.length).toBe(g.shaft.length)
      // a whole number of dashes and the gaps between them make the path's length exactly
      let len = 0
      for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y)
      const [dash, gap] = s.dash.split(' ').map((v) => Number(v) / 100)
      const k = (len + gap) / (dash + gap)
      expect(Math.abs(k - Math.round(k))).toBeLessThan(0.02)
      // stretched or shrunk by at most half a period over the shaft, and in the mockup's 2 : 1
      expect(dash / gap).toBeCloseTo(DASH / GAP, 1)
      expect(Math.abs(Math.round(k) * (DASH + GAP) - GAP - len)).toBeLessThanOrEqual((DASH + GAP) / 2 + 0.01)
    }
  })
  it('FIX-1 G3: a knight\'s check is dashed leg by leg, one dash centred on the corner; whole dashes at both ends', () => {
    for (const [from, to, o] of [['d6', 'e8', 'white'], ['g1', 'e2', 'white'], ['f6', 'e8', 'black'], ['d5', 'b6', 'black']] as const) {
      const g = arrowGeometry(from, to, o)
      expect(g.bent).toBe(true)
      const s = dashedShaft(g)
      const pts = [...s.d.matchAll(/[ML]([\d.-]+) ([\d.-]+)/g)].map((m) => ({ x: Number(m[1]) / 100, y: Number(m[2]) / 100 }))
      expect(pts.length).toBe(3)
      const legHead = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y)
      const len = legHead + Math.hypot(pts[2].x - pts[1].x, pts[2].y - pts[1].y)
      const list = s.dash.split(' ').map((v) => Number(v) / 100)
      expect(list[list.length - 1]).toBe(10) // the trailing gap past the end
      const used = list.slice(0, -1)
      expect(used.length % 2).toBe(1) // dash, gap, ..., dash
      expect(used.reduce((x, y) => x + y, 0)).toBeCloseTo(len, 1)
      // every dash at least half the mockup's, every gap at least half its gap
      used.forEach((v, i) => expect(v).toBeGreaterThan((i % 2 ? GAP : DASH) / 2))
      // the corner lies inside a dash, at least half the stroke from either end of it
      let at = 0
      const which = used.findIndex((v) => (at += v) >= legHead)
      expect(which % 2).toBe(0)
      const end = used.slice(0, which + 1).reduce((x, y) => x + y, 0)
      // each arm of the corner's dash reaches past the other leg's edge (half a stroke) by half a dash
      expect(end - legHead).toBeGreaterThanOrEqual(STROKE / 2 + DASH / 2 - 1e-6)
      expect(legHead - (end - used[which])).toBeGreaterThanOrEqual(Math.min(STROKE / 2 + DASH / 2, legHead) - 1e-6)
    }
  })
  it('the stroke and the dash are the mockups\' 13/78 and 24/12 at 78 px', () => {
    expect(STROKE * 78).toBeCloseTo(13)
    expect(DASH * 78).toBeCloseTo(24)
    expect(GAP * 78).toBeCloseTo(12)
  })
  it('a point maps to its square, in both orientations', () => {
    const box = { left: 100, top: 50, width: 800, height: 800 }
    expect(squareAt(150, 840, box, 'white')).toBe('a1')
    expect(squareAt(150, 840, box, 'black')).toBe('h8')
    expect(squareAt(99, 840, box, 'white')).toBeNull()
  })
  it('square marks join the last-move classes chessground draws under the pieces', () => {
    const base = new Map<Key, string>([['e4', 'lm-light']])
    const m = squareClasses(base, [
      { kind: 'square', sq: 'e4', color: 'red' },
      { kind: 'square', sq: 'h1', color: 'yellow' },
      { kind: 'arrow', from: 'a1', to: 'a2', color: 'green' },
    ])
    expect(m.get('e4')).toBe('lm-light mk-red')
    expect(m.get('h1')).toBe('mk-yellow')
    expect(m.size).toBe(2)
  })
})

describe('converging arrows (EXPLAIN-4 D)', () => {
  it('a short arrow stops SHORT_TIP before the target centre, the way it comes in, its head smaller', () => {
    const full = arrowGeometry('b5', 'b2', 'white')
    const short = arrowGeometry('b5', 'b2', 'white', true)
    expect(short.tip.x).toBeCloseTo(full.tip.x)
    expect(full.tip.y - short.tip.y).toBeCloseTo(0.3)
    const w = (g: typeof full) => Math.hypot(g.head[1].x - g.head[2].x, g.head[1].y - g.head[2].y)
    expect(w(short) / w(full)).toBeCloseTo(0.75)
    // a knight's L stops short along its last leg
    const k = arrowGeometry('e3', 'c2', 'white', true)
    const kf = arrowGeometry('e3', 'c2', 'white')
    expect(Math.hypot(k.tip.x - kf.tip.x, k.tip.y - kf.tip.y)).toBeCloseTo(0.3)
  })
})


describe('the mark colours, written once (UX-2 B: UX-1 marks F11, F3; his read of items 4 and 7)', () => {
  // fileURLToPath, not URL.pathname: on Windows .pathname is /D:/… and join() makes D:\D:\… (beta.35's first Windows run, BETA.md)
  const src = fileURLToPath(new URL('../../', import.meta.url))
  const appCss = readFileSync(join(src, 'app.css'), 'utf8')
  const files = (dir: string): string[] =>
    readdirSync(dir).flatMap((f) => {
      const p = join(dir, f)
      return statSync(p).isDirectory() ? files(p) : /\.(svelte|ts|css)$/.test(f) && !/\.test\.ts$/.test(f) ? [p] : []
    })

  it('six colours: grey back for their last move only (WHY-NOW-2 E, #3F3F46); arrows at 0.88, squares at 0.42', () => {
    expect(MARK_HEX).toEqual({ yellow: '#FACC15', red: '#F87171', blue: '#60A5FA', green: '#4ADE80', purple: '#8B8FF8', grey: '#3F3F46' })
    expect(ARROW_OPACITY).toBe(0.88)
    expect(SQUARE_OPACITY).toBe(0.42)
  })

  it('the board wrapper sets each square tint and plain colour from MARK_HEX (the values app.css used to write)', () => {
    const v = markVars('stone')
    expect(v).toContain('--mk-yellow: rgba(250, 204, 21, 0.42);')
    expect(v).toContain('--mk-red: rgba(248, 113, 113, 0.42);')
    expect(v).toContain('--mk-blue: rgba(96, 165, 250, 0.42);')
    expect(v).toContain('--mk-green: rgba(74, 222, 128, 0.42);')
    expect(v).toContain('--mk-purple: rgba(139, 143, 248, 0.42);')
    expect(v).toContain('--mk-purple-rgb: 139, 143, 248;')
    expect(v).toContain('--mk-red-rgb: 248, 113, 113;')
  })

  it('item 4: on the Blue theme the blue square is #1E40AF at 42 %; the other themes and the arrows keep #60A5FA', () => {
    expect(squareHex('blue', 'blue')).toBe('#1E40AF')
    expect(markVars('blue')).toContain('--mk-blue: rgba(30, 64, 175, 0.42);')
    expect(markVars('blue')).toContain('--mk-blue-rgb: 96, 165, 250;')
    for (const t of ['stone', 'slate', 'olive', 'green', 'walnut'] as const) expect(squareHex('blue', t)).toBe('#60A5FA')
    for (const c of ['yellow', 'red', 'green', 'purple'] as const) expect(squareHex(c, 'blue')).toBe(MARK_HEX[c])
  })

  it("the legends' square swatches are the mark colours at 0.72 (as written before)", () => {
    expect(swatchFill('red')).toBe('rgba(248, 113, 113, 0.72)')
    expect(swatchFill('blue')).toBe('rgba(96, 165, 250, 0.72)')
  })

  it('app.css reads every mark square, the premove and the check glow from the variables', () => {
    for (const c of Object.keys(MARK_HEX)) expect(appCss).toContain(`cg-board square.mk-${c} { background-image: linear-gradient(var(--mk-${c}), var(--mk-${c})); }`)
    expect(appCss).toMatch(/square\.current-premove \{\s*background-color: rgba\(var\(--mk-purple-rgb\), 0\.35\);/)
  })

  it('no file under src/ writes a mark colour of its own (they drift otherwise): only marks.ts holds them', () => {
    const triplets = Object.values(MARK_HEX).map((h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)))
    const hits: string[] = []
    for (const f of files(src)) {
      if (/board[\\/]marks\.ts$|styles[\\/]tokens\.css$/.test(f)) continue // marks.ts; tokens.css is generated (--yours-*, not marks); either separator (Windows: \)
      const text = readFileSync(f, 'utf8')
      for (const [r, g, b] of triplets) if (new RegExp(`\\b${r},\\s*${g},\\s*${b}\\b`).test(text)) hits.push(`${f.slice(src.length)}: ${r}, ${g}, ${b}`)
    }
    for (const line of appCss.split('\n').filter((l) => l.startsWith('cg-board')))
      for (const h of Object.values(MARK_HEX)) if (line.toLowerCase().includes(h.toLowerCase())) hits.push('app.css: ' + h)
    expect(hits).toEqual([])
  })
})

import { describe, expect, it } from 'vitest'
import type { Key } from 'chessground/types'
import {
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

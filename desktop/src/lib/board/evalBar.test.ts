/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { evalBarView, holdDeeper } from './evalBar'

describe('the eval bar reads the tokens, not copies of their values (UX-2 B; nothing drawn changes)', () => {
  const tokens = readFileSync(new URL('../styles/tokens.css', import.meta.url), 'utf8')
  const bar = readFileSync(new URL('./EvalBar.svelte', import.meta.url), 'utf8')
  it('the tokens hold the values the bar wrote', () => {
    expect(tokens).toContain('--border-control: #2a2b30;')
    expect(tokens).toContain('--text: #ededef;')
    expect(tokens).toContain('--chart-line: #c9c9cf;')
    expect(tokens).toContain('--track: #3a3b42;')
  })
  it('EvalBar.svelte writes no colour of its own', () => {
    const style = bar.slice(bar.indexOf('<style>'))
    expect(style).not.toMatch(/#[0-9a-f]{3,6}\b/i)
    expect(style).toContain('background: var(--border-control);')
    expect(style).toContain('background: var(--text);')
  })
})

describe('the eval bar (B7, R9EvalBar)', () => {
  it("the number sits at the winning side's end, on that side's colour", () => {
    const b = evalBarView({ cp: -420, depth: 14 }, 'white')
    expect(b.winner).toBe('black')
    expect(b.text).toBe('4.2')
    expect(b.at).toBe('top') // Black's end, with White at the bottom
    expect(b.ink).toBe('var(--chart-line)')
    expect(b.title).toBe('Black +4.2 at depth 14')
    const w = evalBarView({ cp: 130, depth: 14 }, 'white')
    expect(w.at).toBe('bottom')
    expect(w.ink).toBe('var(--track)')
  })
  it('follows Flip', () => {
    expect(evalBarView({ cp: -420 }, 'black').at).toBe('bottom')
    expect(evalBarView({ cp: 420 }, 'black').at).toBe('top')
  })
  it('mate reads M3 and fills the bar', () => {
    const m = evalBarView({ mate: -3, depth: 20 }, 'white')
    expect(m.text).toBe('M3')
    expect(m.white).toBe(0)
    expect(m.title).toBe('Black mates in 3 at depth 20')
    expect(evalBarView({ mate: 2 }, 'white').white).toBe(1)
  })
  it("White's share uses the stored win probability when given", () => {
    expect(evalBarView({ cp: 50, wp: 0.61 }, 'white').white).toBe(0.61)
    expect(evalBarView(null, 'white')).toMatchObject({ white: 0.5, text: null, label: 'No evaluation' })
  })
  it('live analysis never jumps back to a shallower depth', () => {
    let s = holdDeeper(null, { key: 'p', value: { cp: 10, depth: 18 } })
    s = holdDeeper(s, { key: 'p', value: { cp: 90, depth: 12 } })
    expect(s.value.cp).toBe(10)
    s = holdDeeper(s, { key: 'p', value: { cp: 30, depth: 19 } })
    expect(s.value.cp).toBe(30)
    s = holdDeeper(s, { key: 'q', value: { cp: -5, depth: 6 } })
    expect(s.value.cp).toBe(-5)
  })
})

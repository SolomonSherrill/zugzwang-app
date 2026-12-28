/// <reference types="node" />
import { existsSync, readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { renderTokensCss, type TokensJson } from './tokensGen'
import { MS as PHONE_MS } from '../web/phoneMotion'

// design/ is private: the public export carries desktop/ without it, so there the
// staleness check has nothing to compare against and is skipped (the CSS still ships).
const SOURCE = new URL('../../../../design/tokens.json', import.meta.url)
const tokens: TokensJson | null = existsSync(SOURCE) ? JSON.parse(readFileSync(SOURCE, 'utf8')) : null
const css = { file: readFileSync(new URL('./tokens.css', import.meta.url), 'utf8') }

describe('tokens.css', () => {
  it('DESIGN-1 (DS-A): the motion tokens, two speeds and one easing, plus the slow value and the loop; the phone mirror equal', () => {
    const val = (name: string) => css.file.match(new RegExp('--' + name + ': ([^;]+);'))?.[1]
    expect(val('motion-fast')).toBe('120ms')
    expect(val('motion-standard')).toBe('180ms')
    expect(val('motion-slow')).toBe('420ms')
    expect(val('motion-loop')).toBe('1200ms')
    expect(val('ease')).toBe('cubic-bezier(0.2, 0, 0, 1)')
    expect(PHONE_MS.card + 'ms').toBe(val('motion-standard'))
    expect(PHONE_MS.strip + 'ms').toBe(val('motion-standard'))
    expect(PHONE_MS.replay + 'ms').toBe(val('motion-fast'))
  })

  it.skipIf(!tokens)('is generated from design/tokens.json and not stale (npm run tokens)', () => {
    expect(css.file).toBe(renderTokensCss(tokens!))
  })

  it.skipIf(!tokens)('names every colour token exactly', () => {
    const out = css.file
    for (const t of tokens!.color.tokens) expect(out).toContain(`--${t.name}: ${t.value};`)
    expect(out).toContain('--q-blunder: #f87171;')
    expect(out).toContain('--radius-panel: 8px;')
    expect(out).toContain('--text-3: #85858f;')
  })

  it('UX-2 (14, 22): the Review tokens: the track, the yours border, the W/D/B bar (its draw figure white, 4.83:1)', () => {
    for (const line of ['--track: #3a3b42;', '--yours-border: #4a4ea8;', '--wdb-white: #e4e4e7;', '--wdb-white-ink: #18181b;', '--wdb-draw: #71717a;', '--wdb-draw-ink: #ffffff;', '--wdb-black-ink: #d4d4d8;'])
      expect(css.file).toContain(line)
  })

  it('UX-2 (39, 42, 44): the shell tokens: the primary hover (1.41:1 against --primary), the scrim, the skeleton greys', () => {
    for (const line of ['--primary-hover: #c9c9cf;', '--scrim: rgba(0,0,0,0.55);', '--skeleton: #202126;', '--skeleton-shine: #26272c;'])
      expect(css.file).toContain(line)
    const lum = (h: string) => {
      const c = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
      return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    }
    const ratio = (a: string, b: string) => (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05)
    expect(ratio('#c9c9cf', '#ededef')).toBeGreaterThanOrEqual(1.4)
    expect(ratio('#101113', '#c9c9cf')).toBeGreaterThanOrEqual(4.5)
  })

  it('UX-2 (31): type tokens for the avatar and the chart labels, at the sizes drawn before (600 11px; 400 10px)', () => {
    expect(css.file).toContain('--avatar: 600 11px/normal var(--sans);')
    expect(css.file).toContain('--chart-label: 400 10px/normal var(--sans);')
  })

  it('renders a type style as one font shorthand', () => {
    const t: TokensJson = {
      name: 'x', version: 1,
      color: { tokens: [{ name: 'bg', value: '#000' }] },
      type: {
        families: { sans: 'Geist, sans-serif' },
        groups: [{ name: 'Text', family: 'sans', styles: [
          { name: 'metric', fontSize: '24px', lineHeight: '28px', fontWeight: 500, letterSpacing: '-0.01em' },
        ] }],
      },
      spacing: { tokens: [] }, radius: { tokens: [] }, shadow: { tokens: [] }, layout: { tokens: [] },
    }
    const out = renderTokensCss(t)
    expect(out).toContain('--metric: 500 24px/28px var(--sans);')
    expect(out).toContain('--metric-letter-spacing: -0.01em;')
    expect(out).toContain('--bg: #000;')
  })
})

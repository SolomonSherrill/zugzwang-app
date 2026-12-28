import { describe, expect, it, vi, beforeEach } from 'vitest'

const offered: string[] = []
vi.mock('./reports/reports.svelte', () => ({ offerWebview: async (e: Error) => { offered.push(e.message) } }))

const A = await import('./accuracy')
const BAD = 0x33333333

describe('ACC-FIX C2: an accuracy on the screen', () => {
  beforeEach(() => { offered.length = 0; globalThis.localStorage?.clear?.() })

  it('shows a value in 0-100 with one decimal', () => {
    expect(A.accuracyText(67.3, 't1')).toBe('67.3')
    expect(A.accuracyText(84.5, 't1')).toBe('84.5')
    expect(A.accuracyText(0, 't1')).toBe('0.0')
    expect(A.accuracyText(100, 't1')).toBe('100.0')
    expect(A.accuracyText(null, 't1')).toBe('–')
    expect(A.accuracyText(null, 't1', undefined, '—')).toBe('—')
    expect(offered).toEqual([])
  })

  it('shows a dash for the value the iPhone showed and asks for one report, naming the low word', async () => {
    expect(A.lowWord(67.3)).toBe(BAD)
    expect(A.accuracyText(BAD, 'phone review', 67.3)).toBe('–')
    expect(A.accuracyText(BAD, 'phone review', 67.3)).toBe('–')
    await Promise.resolve()
    expect(offered).toHaveLength(1)
    expect(offered[0]).toContain("the computed value's low 32 bits read as an integer")
    expect(offered[0]).not.toMatch(/\d{5,}/)
  })

  it.each([NaN, Infinity, -0.5, 100.5, 1e9])('never shows %s', (x) => {
    expect(A.accuracyText(x, 'each ' + x)).toBe('–')
  })

  it('checks the text toFixed builds, and falls back to its own', () => {
    const real = Number.prototype.toFixed
    Number.prototype.toFixed = function () { return String(BAD) + '.0' }
    try {
      expect(A.accuracyText(67.3, 'fixed')).toBe('67.3')
    } finally {
      Number.prototype.toFixed = real
    }
    expect(offered.length).toBe(1)
    expect(offered[0]).not.toMatch(/\d{5,}/)
  })

  it("reports a run's caught or repaired accuracy once", () => {
    A.reportRunFaults({ runId: 7, accuracyFault: { black: "caught when read back: a whole number, over a million; the computed value's low 32 bits read as an integer" } })
    A.reportRunFaults({ runId: 7, accuracyFault: { black: 'x' } })
    A.reportRunFaults({ runId: 8, summary: { accuracyRepaired: { white: 'a whole number, over a million' } } })
    A.reportRunFaults({ runId: 8, summary: { accuracyRepaired: { white: 'a whole number, over a million' } } })
    A.reportRunFaults({ runId: 9, summary: { white: { accuracy: 50 } } })
    expect(offered).toHaveLength(2)
    expect(offered[1]).toContain('repaired from the stored moves')
  })
})

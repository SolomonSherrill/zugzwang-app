/** REPORTS-1 C (STATS.md "REPORTS-1", R4-R7): which reports are offered or sent, and the words. */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { DEFAULT_PREFS, readPrefs } from '../prefsModel'
import {
  AUTO_MAX,
  DEV_NEVER,
  DIALOG_LEAD,
  LINE_OFFER,
  LINE_SENT,
  LINK_LABEL,
  LINK_SUB,
  ReportSession,
  SWITCH_LABEL,
  SWITCH_SUB,
  errorParts,
  ignoredWindowError,
  notSent,
} from './reportsModel'

const here = dirname(fileURLToPath(import.meta.url))

describe('R4: an identical report once a session; R6: at most 10 sent automatically', () => {
  it('offers a report once, then skips the identical one', () => {
    const s = new ReportSession()
    expect(s.decide('a', false)).toBe('offer')
    expect(s.decide('a', false)).toBe('skip')
    expect(s.decide('b', false)).toBe('offer')
    expect(s.decide('', false)).toBe('skip')
  })
  it('sends automatically only when asked, and only AUTO_MAX times; the rest are offered', () => {
    const s = new ReportSession()
    const got = Array.from({ length: AUTO_MAX + 2 }, (_, i) => s.decide(`r${i}`, true))
    expect(AUTO_MAX).toBe(10)
    expect(got.filter((d) => d === 'auto')).toHaveLength(10)
    expect(got.slice(10)).toEqual(['offer', 'offer'])
    expect(s.decide('r0', true)).toBe('skip')
  })
})

describe('the words (R5, R6, R7)', () => {
  it('as the ruling has them', () => {
    expect(LINE_OFFER).toBe('Something went wrong.')
    expect(LINE_SENT).toBe('Something went wrong. A report was sent.')
    expect(DIALOG_LEAD).toBe("This is exactly what will be sent to Zugzwang's developer. Nothing else is sent, and nothing identifies you or this computer.")
    expect(DEV_NEVER).toBe('A development build never sends reports.')
    expect(SWITCH_LABEL).toBe('Send error reports automatically')
    expect(SWITCH_SUB).toBe('When something goes wrong, send the report without asking. A report holds only what Send a report shows.')
    expect(LINK_LABEL).toBe("Include the game's link")
    expect(LINK_SUB).toBe("The link opens the game's page, which shows the players' names.")
  })
  it('"Not sent: <why>", once', () => {
    expect(notSent("Not sent: Zugzwang's server answered 503.")).toBe("Not sent: Zugzwang's server answered 503.")
    expect(notSent('A development build never sends reports.')).toBe('Not sent: A development build never sends reports.')
    expect(notSent('')).toBe('Not sent: the report could not be sent.')
  })
})

describe('the window\'s errors (R4)', () => {
  it('skips the sidecar\'s own, the ResizeObserver notice and an empty cross-origin error', () => {
    const side = Object.assign(new Error('x'), { fromSidecar: true as const })
    expect(ignoredWindowError(side)).toBe(true)
    expect(ignoredWindowError(null, 'ResizeObserver loop completed with undelivered notifications.')).toBe(true)
    expect(ignoredWindowError(null, 'Script error.')).toBe(true)
    expect(ignoredWindowError(new TypeError("Cannot read properties of undefined (reading 'ply')"))).toBe(false)
    expect(ignoredWindowError('a string reason')).toBe(false)
  })
  it('reads the kind, message and stack', () => {
    const e = new TypeError('bad')
    expect(errorParts(e)).toMatchObject({ kind: 'TypeError', message: 'bad' })
    expect(errorParts('why')).toEqual({ kind: 'Error', message: 'why', stack: '' })
    expect(errorParts(undefined, 'from the event')).toEqual({ kind: 'Error', message: 'from the event', stack: '' })
  })
})

describe('the switch (R6): off by default', () => {
  it('prefs.sendReports', () => {
    expect(DEFAULT_PREFS.sendReports).toBe(false)
    expect(readPrefs(null).sendReports).toBe(false)
    expect(readPrefs(JSON.stringify({ sendReports: true })).sendReports).toBe(true)
    expect(readPrefs(JSON.stringify({ sendReports: 'yes' })).sendReports).toBe(false)
  })
  it('About draws it in beta builds only, beside the count', () => {
    const src = readFileSync(resolve(here, '..', 'settings', 'AboutSection.svelte'), 'utf8')
    const markup = src.slice(src.indexOf('</script>'))
    const beta = markup.indexOf('{#if BETA}')
    // the {#if BETA} block's own {/if}: count the blocks opened and closed after it
    let depth = 0
    let end = -1
    for (const m of markup.slice(beta).matchAll(/\{#if\b|\{\/if\}/g)) {
      depth += m[0] === '{#if' ? 1 : -1
      if (depth === 0) {
        end = beta + m.index
        break
      }
    }
    const sw = markup.indexOf("setPref('sendReports', v)")
    const count = markup.indexOf("setPref('countInstall', v)")
    expect(beta).toBeGreaterThan(0)
    expect(end).toBeGreaterThan(beta)
    expect(sw).toBeGreaterThan(count)
    expect(count).toBeGreaterThan(beta)
    expect(sw).toBeLessThan(end)
  })
})

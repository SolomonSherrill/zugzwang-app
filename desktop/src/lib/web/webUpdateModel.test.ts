import { describe, expect, it } from 'vitest'
import { CHECK_EVERY_MS, decide, newer, parseDeployed, readBuild } from './webUpdateModel'
import { busyKinds, handOverLines, needsAnotherPress, NO_ANSWER, typedText, type BusyInput } from './webBusyModel'

/** WEB-1b C5: a tab on an old version reloads itself when nothing is running, else the bar (owner's go, 2026-12-13). */
const idle: BusyInput = { analysis: false, sync: false, coach: false, puzzles: false, importing: false, engineDownload: false, practice: false, typing: false }

describe('the update rule', () => {
  it('reloads onto a newer build when nothing runs', () => {
    expect(decide('aaaaaaaaaaaaaaaa', 'bbbbbbbbbbbbbbbb', [])).toBe('reload')
  })
  it('shows the bar when something runs: a review, a sync, an import, a download, a Practice item, typed text', () => {
    for (const k of ['analysis', 'sync', 'importing', 'engineDownload', 'puzzles', 'coach', 'practice', 'typing'] as const) {
      const busy = busyKinds({ ...idle, [k]: true })
      expect(busy.length, k).toBe(1)
      expect(decide('aaaaaaaaaaaaaaaa', 'bbbbbbbbbbbbbbbb', busy), k).toBe('bar')
    }
  })
  it('does nothing on the same build, without a deployed build (offline, a page answered instead), or on a page with no build (dev)', () => {
    expect(decide('aaaaaaaaaaaaaaaa', 'aaaaaaaaaaaaaaaa', [])).toBe('none')
    expect(decide('aaaaaaaaaaaaaaaa', null, [])).toBe('none')
    expect(decide(null, 'bbbbbbbbbbbbbbbb', [])).toBe('none')
    expect(newer('aaaaaaaaaaaaaaaa', 'bbbbbbbbbbbbbbbb')).toBe(true)
  })
  it('reads version.json only when it is JSON (Pages answers a missing file with index.html)', () => {
    expect(parseDeployed('application/json', '{"build": "0123456789abcdef"}')).toBe('0123456789abcdef')
    expect(parseDeployed('text/html; charset=utf-8', '<!doctype html>')).toBe(null)
    expect(parseDeployed('application/json', '{"build": "<script>"}')).toBe(null)
    expect(parseDeployed('application/json', 'not json')).toBe(null)
  })
  it("reads the page's build from its meta", () => {
    const doc = (v: string | null) => ({ querySelector: () => (v === null ? null : { getAttribute: () => v }) }) as unknown as Document
    expect(readBuild(doc('0123456789abcdef'))).toBe('0123456789abcdef')
    expect(readBuild(doc(null))).toBe(null)
    expect(readBuild(doc('dev'))).toBe(null)
  })
  it('checks every ten minutes', () => {
    expect(CHECK_EVERY_MS).toBe(600_000)
  })
})

describe('what is running', () => {
  it('names each kind once, in order, and the hand-over has a sentence for each', () => {
    const all = busyKinds({ analysis: true, sync: true, coach: true, puzzles: true, importing: true, engineDownload: true, practice: true, typing: true })
    expect(all).toEqual(['review', 'sync', 'import', 'download', 'puzzles', 'scan', 'practice', 'typing'])
    expect(handOverLines(all)).toHaveLength(8)
    expect(new Set(handOverLines(all)).size).toBe(8)
    expect(handOverLines(null)).toEqual([])
    expect(handOverLines(null, true)).toEqual([NO_ANSWER])          // asked, no answer: said, not shown as idle
    expect(handOverLines([], true)).toEqual([])
    expect(handOverLines(['review'])[0]).toMatch(/^The other tab is reviewing a game: using Zugzwang here stops that review/)
  })
  it('"Use it here" needs another press only for work not shown when it was pressed', () => {
    expect(needsAnotherPress([], ['review'])).toBe(true)
    expect(needsAnotherPress(null, ['sync'])).toBe(true)
    expect(needsAnotherPress(['review'], ['review'])).toBe(false)
    expect(needsAnotherPress(['review', 'sync'], ['sync'])).toBe(false)
    expect(needsAnotherPress(['review'], null)).toBe(true)          // it stopped answering: "did not answer" is shown first
    expect(needsAnotherPress([], null)).toBe(true)
    expect(needsAnotherPress(null, null)).toBe(false)               // "did not answer" was already shown (OtherTab's button waits for the first answer)
    expect(needsAnotherPress([], [])).toBe(false)
  })
  it('typed text: a text field changed and not empty; not a checkbox, a disabled field or an untouched one', () => {
    const field = (o: Partial<{ tagName: string; type: string; value: string; defaultValue: string; disabled: boolean; readOnly: boolean }>) => ({
      tagName: 'INPUT', value: '', defaultValue: '', disabled: false, readOnly: false, ...o, getAttribute: () => o.type ?? null })
    const doc = (fields: unknown[], editable: unknown[] = []) =>
      ({ querySelectorAll: (s: string) => (s.startsWith('input') ? fields : editable) }) as unknown as Document
    expect(typedText(doc([field({ value: 'hello' })]))).toBe(true)
    expect(typedText(doc([field({ tagName: 'TEXTAREA', value: '1. e4 e5' })]))).toBe(true)
    expect(typedText(doc([field({ value: 'x', defaultValue: 'x' })]))).toBe(false)
    expect(typedText(doc([field({ value: '   ' })]))).toBe(false)
    expect(typedText(doc([field({ type: 'checkbox', value: 'on' })]))).toBe(false)
    expect(typedText(doc([field({ value: 'x', disabled: true })]))).toBe(false)
    expect(typedText(doc([], [{ textContent: 'note' }]))).toBe(true)
  })
})

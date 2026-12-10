/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { Z_MODAL, Z_NOTICE, nextOrder, stacked } from './noticeStack'

// UX-2 (43): the bottom notices' column (NoticeStack.svelte); the DOM figures are ux2Shell.browser.test.ts's
describe('the notices column', () => {
  it('gives each notice that appears a higher order than every one before it (newest last)', () => {
    const a = nextOrder()
    const b = nextOrder()
    expect(b).toBeGreaterThan(a)
    const el = { style: { order: '' } } as unknown as HTMLElement
    stacked(el)
    expect(Number(el.style.order)).toBeGreaterThan(b)
  })
  it('draws every notice under the modals', () => {
    expect(Z_NOTICE).toBeLessThan(Z_MODAL)
    const src = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8')
    const z = (s: string, sel: string) => Number(s.slice(s.indexOf(sel)).match(/z-index:\s*(\d+)/)![1])
    expect(z(src('./NoticeStack.svelte'), '.notice-stack {')).toBe(Z_NOTICE)
    expect(z(src('../../App.svelte'), '.backend-banner {')).toBe(Z_NOTICE)
    for (const [file, sel] of [['./CommandMenu.svelte', '.scrim {'], ['./ShortcutsSheet.svelte', '.scrim {'], ['../../App.svelte', '.dialog-veil {'], ['../games/GamesView.svelte', '.anchor {'], ['../friends/LegalDialog.svelte', '.veil {'], ['../analysis/AnalysisScreen.svelte', '.scrim.dim {']] as const)
      expect(z(src(file), sel), file).toBeGreaterThanOrEqual(Z_MODAL)
    // the three bottom notices live in the column (App), none fixed on its own
    const app = src('../../App.svelte')
    const stack = app.slice(app.indexOf('<NoticeStack>'), app.indexOf('</NoticeStack>'))
    expect(stack).toContain('<HintLine')
    expect(stack).toContain('<UpdateCheck')
    expect(stack).toContain('class="banner relabel"')
    for (const f of ['../welcome/HintLine.svelte', '../UpdateNotice.svelte']) expect(src(f)).not.toMatch(/position:\s*fixed/)
  })
})

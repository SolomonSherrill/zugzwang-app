import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { TOUCH_QUERY, touch } from './touch.svelte'

// WEB-1c C4 (WEB.md V8): on a touch screen the website has no command menu, no button for it, no key hints, no shortcuts sheet,
// and no key opens either. tools/web1c/touch_check.mjs proves it in the browsers; these pin the code that does it.
const src = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8')

describe('no keys on a touch screen (WEB-1c C4)', () => {
  it('reads a touch screen as one that neither hovers nor points finely, and only on the website', () => {
    expect(TOUCH_QUERY).toBe('(hover: none) and (pointer: coarse)')
    expect(touch.on).toBe(false) // the tests run as the app: the app keeps its keys
    expect(src('./touch.svelte.ts')).toMatch(/if \(PLATFORM === 'web' && typeof window/)
  })
  it('no key reaches the command menu, the shortcuts sheet or the meter on a touch screen', () => {
    const app = src('../../App.svelte')
    const body = app.slice(app.indexOf('function onGlobalKey('))
    const first = body.split('\n').slice(1).find((l) => l.trim() && !l.trim().startsWith('//'))
    expect(first?.trim()).toBe('if (touch.on) return')
    expect(app).toContain('{#if !touch.on}<CommandMenu />{/if}')
    expect(app).toContain('{#if sheetOpen && !touch.on}<ShortcutsSheet')
    expect(app).toContain('onsearch={touch.on ? null : () => (commandMenu.open = true)}')
  })
  it('the sidebar has no search button when there is no menu, and the rail names Practice as it shows', () => {
    const sb = src('../shell/Sidebar.svelte')
    expect(sb).toMatch(/\{#if onsearch\}\s*<button type="button" class="search"/)
    expect(sb).toContain('`${it.label}, ${coachCount} to practise`')
  })
  it('a key hint draws nothing on a touch screen, and the Review offers no "Command menu"', () => {
    expect(src('../ui/Kbd.svelte')).toContain('{#if !touch.on}<kbd class:plain>{keys}</kbd>{/if}')
    expect(src('../review/GameReview.svelte')).toMatch(/\{#if !touch\.on\}<button[^\n]*Command menu <Kbd keys="⌘K" \/><\/button>\{\/if\}/)
  })
  it('no key-hint row on Games, no "(A turns it on and off)" on the best-move arrow', () => {
    expect(src('../games/GamesView.svelte')).toMatch(/\{#if !touch\.on\}\s*<div class="hints">/)
    expect(src('../settings/ReviewPrefsSection.svelte')).toContain(`sub={touch.on ? "A green arrow of the engine's best move for the side to move." :`)
  })
  it('the words name the touch way: the puzzle\'s ‹ and ›, a mouse for drawing', () => {
    expect(src('../puzzles/PuzzleSessionView.svelte')).toContain("touch.on ? 'Step through it with ‹ and › above the moves.'")
    expect(src('../settings/BoardPlaySection.svelte')).toContain("'Needs a mouse: right-drag for an arrow, right-click for a square. A move clears them.'")
  })
})

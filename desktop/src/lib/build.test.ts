import { describe, expect, it } from 'vitest'
import { BETA, SHOW_LINE_CHECK, SHOW_TRAINER, UPDATE_AUTOCONFIRM } from './build'

// BETA item 4: the beta switch is a build setting (`vite build --mode beta`). Every other
// mode — the owner's `tauri dev`, `npm run build`, and these tests — must see it off.
describe('build flags', () => {
  it('beta and update auto-confirm are off outside the beta build', () => {
    expect(BETA).toBe(false)
    expect(UPDATE_AUTOCONFIRM).toBe(false)
  })
  // BETA-4-TRAINER (DESIGN.md ruling 13): beta.4 shows the opening trainer in every build.
  it('the opening trainer is shown, beta or not', () => {
    expect(SHOW_TRAINER).toBe(true)
  })
  // FIX-2 C (owner, 2026-12-06: "its wording is fine for release"): Check my line is on in every build, the packaged one too
  // (checkLineRelease.browser.test.ts builds the harness as the packaged build and finds it there)
  it('Check my line is on, beta or not', () => {
    expect(SHOW_LINE_CHECK).toBe(true)
  })
})

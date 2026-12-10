/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// UX-2 (39, 42, 44): the shell's colours, scrims and fonts on the tokens (review/scratch/ux2/fixes-shell.md lists each value)
const src = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8')
const style = (p: string) => {
  const s = src(p)
  return s.slice(s.indexOf('<style'))
}

describe('the shell on the tokens', () => {
  it('42: one scrim tint, --scrim, in every modal', () => {
    for (const f of ['../../App.svelte', './CommandMenu.svelte', './ShortcutsSheet.svelte', '../Board.svelte', '../friends/LegalDialog.svelte', '../analysis/AnalysisScreen.svelte']) {
      expect(style(f), f).not.toMatch(/rgba\(\s*\d+,\s*\d+,\s*\d+,\s*0\.(55|6)\s*\)/)
      expect(style(f), f).toContain('var(--scrim)')
    }
  })
  it('42: every progress track on --raised', () => {
    for (const f of ['./ActivityLine.svelte', '../welcome/WelcomeView.svelte', '../ui/EmptyState.svelte']) {
      const s = style(f)
      const bar = s.slice(s.indexOf('.bar {'), s.indexOf('}', s.indexOf('.bar {')))
      expect(bar, f).toContain('background: var(--raised)')
    }
  })
  it('44: the two skeleton greys are tokens', () => {
    for (const f of ['../ui/Placeholder.svelte', '../ui/Skeleton.svelte', '../home/HomeView.svelte', '../review/GameReview.svelte'])
      expect(src(f), f).not.toMatch(/#26272c|#202126/i)
    expect(style('../ui/Skeleton.svelte')).toContain('var(--skeleton)')
    expect(style('../ui/Placeholder.svelte')).toContain('var(--skeleton-shine)')
  })
  it("39: the primary button's hover is --primary-hover, not a raw #ffffff", () => {
    for (const f of ['../ui/Button.svelte', '../games/PositionPopover.svelte']) {
      expect(style(f), f).not.toMatch(/#ffffff/i)
      expect(style(f), f).toContain('var(--primary-hover)')
    }
  })
  it('44: the frame meter in the app font, the sheet with the shared shadow', () => {
    expect(style('./FrameMeter.svelte')).not.toMatch(/monospace/)
    expect(style('./FrameMeter.svelte')).toContain('font: var(--kbd)')
    expect(style('./ShortcutsSheet.svelte')).toContain('box-shadow: var(--shadow-popover)')
  })
  it('42: the 18 / 14 / 11 / 10 px type on the scale', () => {
    // Home's two accuracy figures keep their drawn 18 px (checker round 1: no type token fits; --heading is the screen's one headline)
    expect(style('../home/HomeView.svelte').match(/font-size:\s*18px/g) ?? []).toHaveLength(1)
    expect(style('./Sidebar.svelte')).not.toMatch(/font-size:\s*1[01]px/)
    expect(style('../ui/PlayerStrip.svelte')).not.toMatch(/font-size:\s*1[14]px/)
  })
})

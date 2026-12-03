/**
 * FIX-1 F7 (owner, 2026-12-02; DESIGN.md's accent rule: "work in progress"): every bar and ring that shows a running job
 * fills in the accent token, read from each component's own style rule. ELEMENTS is every such element in src/ (FIX-1
 * F7's commit lists them); shell/workAccent.browser.test.ts reads the computed colour of each in the harness.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const lib = resolve(dirname(fileURLToPath(import.meta.url)), '..')

/** [component, the rule's selector, the property, what it is] */
const ELEMENTS: [string, string, string, string][] = [
  ['shell/ActivityLine.svelte', '.ring', 'border', "the activity line's ring (sync, analysis, the coach reading games, downloads)"],
  ['shell/ActivityLine.svelte', '.bar span', 'background', "the activity line's bar"],
  ['ui/EmptyState.svelte', '.bar span', 'background', 'the shared progress bar: books, puzzles, the humanlike model, the sync, the trainer, a review run'],
  ['puzzles/PuzzleLobbyView.svelte', '.bar span', 'background', "the puzzle lobby's download and update bar"],
  ['play/PlayView.svelte', '.bar span', 'background', "Play's first-game download of the humanlike model"],
  ['analysis/ExplorerPanel.svelte', '.prog span', 'background', "the explorer's download bar"],
  ['review/GameReview.svelte', '.bgbar span', 'background', "Review's header progress"],
]

function rule(file: string, selector: string): string {
  const css = readFileSync(resolve(lib, file), 'utf8').split('<style')[1] ?? ''
  const at = css.split('\n').findIndex((l) => l.trim() === selector + ' {')
  if (at < 0) return ''
  const rest = css.split('\n').slice(at + 1)
  return rest.slice(0, rest.findIndex((l) => l.trim() === '}')).join('\n')
}

describe('FIX-1 F7: work in progress in the accent token', () => {
  for (const [file, sel, prop, what] of ELEMENTS) {
    it(`${what} (${file} ${sel})`, () => {
      const body = rule(file, sel)
      expect(body, `${file}: no rule "${sel}"`).not.toBe('')
      const line = body.split('\n').find((l) => l.trim().startsWith(prop + ':'))
      expect(line, `${file} ${sel}: no ${prop}`).toBeDefined()
      expect(line!).toContain('var(--yours)')
    })
  }
  it("the icon rail's arc strokes in the token", () => {
    const src = readFileSync(resolve(lib, 'shell/ActivityLine.svelte'), 'utf8')
    expect(src).toMatch(/stroke="var\(--yours\)"\s+stroke-width="3"\s+stroke-linecap="round"/)
  })
})

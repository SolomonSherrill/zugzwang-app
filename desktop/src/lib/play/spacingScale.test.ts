/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

/**
 * UX-2 (52): Play's, Games' and Puzzles' spacing on the scale (tokens.css --space-1 to --space-8: 4, 6, 8, 12, 16, 20, 24, 28). Every
 * gap, margin and padding in px of 4 or more in these files is a step of the scale, but for the paddings inside controls and list
 * rows below, which set a control's or a row's height to its type (kept on purpose; review/scratch/ux2/fixes-playgames.md, item 52).
 * Values under 4 px (hairline nudges) are left alone.
 */
const FILES = [
  'PlayView.svelte', 'FriendSetup.svelte', 'FriendGame.svelte', 'PlayFromHere.svelte', 'PlayMoveList.svelte',
  '../games/GamesView.svelte', '../games/ImportPopover.svelte', '../games/PositionPopover.svelte',
  '../puzzles/PuzzleLobbyView.svelte', '../puzzles/PuzzleSessionView.svelte', '../puzzles/PuzzleMoveList.svelte',
]
const SCALE = new Set([4, 6, 8, 12, 16, 20, 24, 28])
/** file | selector | declaration: inside a control or a list row */
const KEPT = new Set([
  'PlayView.svelte | .seg button | padding: 6px 10px;',
  'PlayView.svelte | .startbtn | padding: 9px 12px;',
  'PlayView.svelte | .two :global(.btn) | padding: 7px 12px;',
  'FriendSetup.svelte | .fr | padding: 8px 10px;',
  'FriendSetup.svelte | .startbtn | padding: 9px 12px;',
  'FriendGame.svelte | .chat input | padding: 6px 10px;',
  'FriendGame.svelte | .two :global(.btn) | padding: 7px 12px;',
  'PlayFromHere.svelte | .row button | padding: 3px 10px;',
  // WEB-1 E: the website's Review now in a games row, a row's button as Play from here's
  '../games/GamesView.svelte | .row > .revnow | padding: 3px 10px;',
  '../games/GamesView.svelte | .zq | padding: 5px 8px;',
  '../games/GamesView.svelte | .sync | padding: 5px 10px;',
  '../games/GamesView.svelte | .search | padding: 5px 10px;',
  '../games/GamesView.svelte | .zseg button | padding: 2px 9px;',
  // the month's heading row in the list: its height is the list skeleton's (POLISH-1 D)
  '../games/GamesView.svelte | .month | padding: 14px 16px 6px;',
  '../games/ImportPopover.svelte | textarea | padding: 8px 10px;',
  '../games/ImportPopover.svelte | button | padding: 5px 10px;',
  '../games/PositionPopover.svelte | textarea | padding: 6px 10px;',
  '../games/PositionPopover.svelte | button | padding: 5px 10px;',
  '../puzzles/PuzzleLobbyView.svelte | .more | padding: 3px 10px;',
  '../puzzles/PuzzleLobbyView.svelte | .row | padding: 9px 16px;',
  '../puzzles/PuzzleSessionView.svelte | li | padding: 7px 0;',
])

function offScale(f: string): string[] {
  const src = readFileSync(new URL(f, import.meta.url), 'utf8')
  const css = src.slice(src.indexOf('<style'))
  const out: string[] = []
  let sel = ''
  for (const line of css.split('\n')) {
    const t = line.trim()
    if (t.endsWith('{')) sel = t.slice(0, -1).trim()
    const m = /^(gap|row-gap|column-gap|margin(?:-[a-z]+)?|padding(?:-[a-z]+)?)\s*:\s*([^;]+);/.exec(t)
    if (!m) continue
    const px = [...m[2].matchAll(/(-?\d+(?:\.\d+)?)px/g)].map((x) => Math.abs(Number(x[1])))
    if (px.some((v) => v >= 4 && !SCALE.has(v))) out.push(`${f} | ${sel} | ${t}`)
  }
  return out
}

describe("Play's, Games' and Puzzles' spacing (UX-2 52)", () => {
  it('every gap, margin and padding is a step of the scale, but for the controls\' and rows\' own paddings', () => {
    const found = FILES.flatMap(offScale)
    expect(found.filter((d) => !KEPT.has(d))).toEqual([])
  })
  it('the mockups\' in-between values are gone: the forms\' 22 px, the panels\' 14 / 18 px, the popovers\' 14 and 10 px', () => {
    const style = (f: string) => {
      const s = readFileSync(new URL(f, import.meta.url), 'utf8')
      return s.slice(s.indexOf('<style'))
    }
    expect(style('PlayView.svelte')).not.toMatch(/gap: 22px|padding: 14px var\(--space-6\)/)
    expect(style('FriendSetup.svelte')).not.toMatch(/gap: 22px/)
    expect(style('../puzzles/PuzzleLobbyView.svelte')).not.toMatch(/padding: 14px 18px/)
    for (const f of ['../games/ImportPopover.svelte', '../games/PositionPopover.svelte']) expect(style(f), f).not.toMatch(/padding: 14px;|gap: 10px;/)
  })
})

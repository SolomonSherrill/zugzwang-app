/**
 * The one keyboard registry (BOARD-1 C8): every screen's key handler asks it which shortcut a key press is, and the
 * shortcuts sheet ("?") is generated from it. Pure: tested in Node (shortcuts.test.ts).
 */

import { SHOW_LINE_CHECK } from '../build'
import { PLATFORM } from '../platform'

export type ShortcutScreen = 'Everywhere' | 'Board' | 'Review' | 'Analysis' | 'Play' | 'Openings' | 'Practice'

export interface Shortcut {
  id: string
  screen: ShortcutScreen
  /** KeyboardEvent.key values; a letter matches either case */
  keys: string[]
  /** what the sheet shows for the keys, when not the keys themselves */
  label?: string
  does: string
  /** CHECK-2 B: one of Check my line's keys, left out of the sheet where Check my line is off (SHOW_LINE_CHECK false: no build
   *  since FIX-2 C) */
  lineCheck?: true
  /** what the sheet says where Check my line is off, when it differs */
  doesWithoutLineCheck?: string
}

export const SHORTCUTS: Shortcut[] = [
  { id: 'help', screen: 'Everywhere', keys: ['?'], does: 'Show these shortcuts' },
  { id: 'command', screen: 'Everywhere', keys: [], label: '⌘K', does: 'Search or jump to' },
  { id: 'meter', screen: 'Everywhere', keys: ['`'], label: '`', does: 'Frame meter: frames per second and the worst frame' },
  { id: 'board.arrow', screen: 'Board', keys: [], label: 'Right-drag, or A + drag', does: 'Draw an arrow (yellow; Ctrl/⌘ red, Alt blue, Shift green)' },
  { id: 'board.square', screen: 'Board', keys: [], label: 'Right-click, or A + click', does: 'Highlight a square (red; Ctrl/⌘ yellow, Alt blue, Shift green)' },
  { id: 'review.back', screen: 'Review', keys: ['ArrowLeft'], label: '←', does: 'Previous move (in a line: its previous move)' },
  { id: 'review.forward', screen: 'Review', keys: ['ArrowRight'], label: '→', does: 'Next move' },
  { id: 'review.start', screen: 'Review', keys: ['Home'], does: 'Start' },
  { id: 'review.end', screen: 'Review', keys: ['End'], does: 'End' },
  { id: 'review.flip', screen: 'Review', keys: ['f'], label: 'F', does: 'Flip the board' },
  { id: 'review.threat', screen: 'Review', keys: ['x'], label: 'X', does: 'Show threat' },
  { id: 'review.arrow', screen: 'Review', keys: ['a'], label: 'A', does: 'Best-move arrow on or off (off by default; a tap: A held while you press the board draws)' },
  { id: 'review.try', screen: 'Review', keys: ['t'], label: 'T', does: 'Try a key moment yourself' },
  { id: 'review.blunder', screen: 'Review', keys: ['b'], label: 'B', does: 'Next blunder' },
  { id: 'review.escape', screen: 'Review', keys: ['Escape'], label: 'Esc', does: 'Close Check my line; leave the line, the try or the variation', doesWithoutLineCheck: 'Leave the line, the try or the variation' },
  { id: 'review.check', screen: 'Review', keys: ['l'], label: 'L', does: 'Check my line (from the board, or the line you are playing)', lineCheck: true },
  { id: 'review.answer', screen: 'Review', keys: ['r'], label: 'R', does: 'Check my line: let them answer (their best defence)', lineCheck: true },
  { id: 'analyse.back', screen: 'Analysis', keys: ['ArrowLeft'], label: '←', does: 'Previous move' },
  { id: 'analyse.forward', screen: 'Analysis', keys: ['ArrowRight'], label: '→', does: 'Next move' },
  { id: 'analyse.start', screen: 'Analysis', keys: ['Home'], does: 'Start' },
  { id: 'analyse.end', screen: 'Analysis', keys: ['End'], does: 'End' },
  { id: 'analyse.flip', screen: 'Analysis', keys: ['f'], label: 'F', does: 'Flip the board' },
  { id: 'analyse.threat', screen: 'Analysis', keys: ['x'], label: 'X', does: 'Show threat' },
  { id: 'analyse.arrow', screen: 'Analysis', keys: ['a'], label: 'A', does: 'Best-move arrow on or off (on by default; a tap: A held while you press the board draws)' },
  // UX-2 (18): handled by the move list itself (review/MoveGrid.svelte), so no keys here: the sheet only
  { id: 'analyse.annotate', screen: 'Analysis', keys: [], label: '⇧F10 or ⇧↵', does: 'Annotate the focused move (or right-click it)' },
  { id: 'analyse.escape', screen: 'Analysis', keys: ['Escape'], label: 'Esc', does: 'Close Check my line; back to the main line', doesWithoutLineCheck: 'Back to the main line' },
  { id: 'analyse.check', screen: 'Analysis', keys: ['l'], label: 'L', does: 'Check my line (from the board, or the line you are playing)', lineCheck: true },
  { id: 'analyse.answer', screen: 'Analysis', keys: ['r'], label: 'R', does: 'Check my line: let them answer (their best defence)', lineCheck: true },
  { id: 'play.back', screen: 'Play', keys: ['ArrowLeft'], label: '←', does: 'Previous move (the board is view-only off the live position)' },
  { id: 'play.forward', screen: 'Play', keys: ['ArrowRight'], label: '→', does: 'Next move' },
  { id: 'play.start', screen: 'Play', keys: ['Home'], does: 'First position' },
  { id: 'play.end', screen: 'Play', keys: ['End'], does: 'Back to the live position' },
  { id: 'play.flip', screen: 'Play', keys: ['f'], label: 'F', does: 'Flip the board' },
  { id: 'play.focus', screen: 'Play', keys: ['z'], label: 'Z', does: 'Focus mode (Esc leaves)' },
  { id: 'play.threat', screen: 'Play', keys: ['x'], label: 'X', does: 'Show threat (against Stockfish)' },
  { id: 'play.start-game', screen: 'Play', keys: ['Enter'], label: '↵', does: 'Start the game, or open its review' },
  // UX-2 (25; UX-1 P17): the keys an opening's page (trainer/TrainerLine.svelte) and Practice (coach/PracticeSession.svelte) handle
  // in their own window handlers; listed here for the sheet
  { id: 'openings.train', screen: 'Openings', keys: ['Enter'], label: '↵', does: 'Train this opening' },
  { id: 'openings.hint', screen: 'Openings', keys: ['h'], label: 'H', does: 'Hint' },
  { id: 'openings.flip', screen: 'Openings', keys: ['f'], label: 'F', does: 'Flip the board' },
  { id: 'openings.moves', screen: 'Openings', keys: ['ArrowLeft', 'ArrowRight'], label: '← / →', does: 'Back and forward through the move list' },
  { id: 'practice.next', screen: 'Practice', keys: ['Enter'], label: '↵', does: 'Next position' },
  { id: 'practice.hint', screen: 'Practice', keys: ['h'], label: 'H', does: 'Hint' },
  { id: 'practice.flip', screen: 'Practice', keys: ['f'], label: 'F', does: 'Flip the board' },
]

const BY_ID = new Map(SHORTCUTS.map((s) => [s.id, s]))

/** Is this key press the shortcut `id`? Modifier presses never are (⌘K and the board's own are not keys here). */
export function isShortcut(id: string, e: Pick<KeyboardEvent, 'key' | 'metaKey' | 'ctrlKey' | 'altKey'>): boolean {
  const s = BY_ID.get(id)
  if (!s || e.metaKey || e.ctrlKey || e.altKey) return false
  return s.keys.some((k) => (k.length === 1 ? e.key.toLowerCase() === k.toLowerCase() || e.key === k : e.key === k))
}

/** The first shortcut of `ids` this key press is, or null. */
export function whichShortcut<T extends string>(ids: readonly T[], e: Pick<KeyboardEvent, 'key' | 'metaKey' | 'ctrlKey' | 'altKey'>): T | null {
  return ids.find((id) => isShortcut(id, e)) ?? null
}

/** The sheet: shortcuts by screen, in the registry's order; Check my line's keys only where it is on (`SHOW_LINE_CHECK`: every
 *  build since FIX-2 C; CHECK-2 B had it off in a packaged build). */
export function sheet(lineCheck: boolean = SHOW_LINE_CHECK && PLATFORM !== 'web', web: boolean = PLATFORM === 'web'): { screen: ShortcutScreen; items: { keys: string; does: string }[] }[] {
  // WEB-1 E (the checker's round 5): the website's sheet lists only its screens (no Analysis, Play or Openings) and no Show
  // threat (its Review has no live engine: Gap 8); by default no Check my line there either (round 6)
  const order: ShortcutScreen[] = web ? ['Everywhere', 'Board', 'Review', 'Practice'] : ['Everywhere', 'Board', 'Review', 'Analysis', 'Play', 'Openings', 'Practice']
  return order.map((screen) => ({
    screen,
    items: SHORTCUTS.filter((s) => s.screen === screen && (lineCheck || !s.lineCheck) && !(web && s.id === 'review.threat')).map((s) => ({
      keys: s.label ?? s.keys.join(' / '),
      does: !lineCheck && s.doesWithoutLineCheck ? s.doesWithoutLineCheck : s.does,
    })),
  }))
}

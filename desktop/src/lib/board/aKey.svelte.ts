/**
 * FIX-1 G1 (owner's reports 2026-12-01; FIXPLAN FIX1-ARROWS): arrows without a right-click, as on Chess.com. Hold A and
 * drag with the main button for an arrow, A + click for a square; Shift, Alt/Option and Ctrl/Cmd pick the colours as with
 * the right button (Board.svelte reads `aKey.held` on a press). On every platform: a Windows laptop's touchpad has no
 * easy right-drag.
 *
 * A on its own still turns the best-move arrow on and off, on a tap: a screen arms its toggle on A's keydown (onATap) and it
 * runs when A comes up, unless the board was pressed while A was held (aPress), which made it a drawing key instead.
 */
import { aKeyMatches, isTypingTarget } from './aKeyModel'

export const aKey = $state({ held: false })
let used = false
let armed: (() => void) | null = null

function reset() {
  aKey.held = false
  used = false
  armed = null
}
function down(e: KeyboardEvent) {
  if (!aKeyMatches(e) || isTypingTarget(e.target)) return
  if (aKey.held) return // the key's auto-repeat: the same hold
  aKey.held = true
  used = false
  armed = null
}
function up(e: KeyboardEvent) {
  // macOS sends no keyup for a key released while ⌘ is down: ⌘'s own keyup ends the hold too
  if (e.key === 'Meta' && aKey.held) return reset()
  if (!aKeyMatches(e) || !aKey.held) return
  const fn = used ? null : armed
  reset()
  fn?.()
}
if (typeof window !== 'undefined') {
  window.addEventListener('keydown', down, true)
  window.addEventListener('keyup', up, true)
  window.addEventListener('blur', reset)
}

/** A screen's A shortcut: runs `fn` when A comes up, unless the board was pressed while A was held. Outside a hold (a
 *  key event this module did not see as one, a synthetic press) it runs at once, as before. */
export function onATap(fn: () => void): void {
  if (aKey.held) armed = fn
  else fn()
}

/** The board, on any press: true when A is held. The press then cancels A's tap (A was a drawing key), and a main-button
 *  press draws as the right button does. */
export function aPress(): boolean {
  if (!aKey.held) return false
  used = true
  return true
}

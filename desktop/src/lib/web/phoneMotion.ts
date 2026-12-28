/** WEB-1c C1 (WEB.md V5): every duration the phone screens add, in one place (the prompt: "put every new duration in one place and
 *  respect reduced motion"). Each is 0 under prefers-reduced-motion. DESIGN-1 (DS-A): the script's mirror of the motion tokens
 *  (card and strip = --motion-standard, replay = --motion-fast); tokens.test.ts holds them equal to design/tokens.json. */
import { reducedMotion } from '../prefs.svelte'

export const MS = {
  /** the phone Review's card between its heights (WB9: "the height eases between sizes") */
  card: 180,
  /** the move strip scrolling the current move into view */
  strip: 180,
  /** a step of the reviewing animation (the board playing the game as the review goes): chessground's own move animation */
  replay: 120,
} as const

export type PhoneMotion = keyof typeof MS

/** The duration of *k*, in ms: 0 when the user asks for reduced motion. */
export function phoneMs(k: PhoneMotion): number {
  return reducedMotion() ? 0 : MS[k]
}

/** The same, for a CSS custom property ("180ms") */
export function phoneCss(k: PhoneMotion): string {
  return phoneMs(k) + 'ms'
}

/** Not durations: how long a press on ‹ or › is held before it goes to the start or the end (WB6: "hold for the start or the
 *  end"), and the drag on the card's head that opens or closes it */
export const HOLD_MS = 500
export const DRAG_PX = 28

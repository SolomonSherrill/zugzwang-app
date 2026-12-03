/**
 * FIX-1 E: the first impression's state: whether the welcome was answered, the walkthrough on view, the one-time hints.
 * Kept in localStorage (welcomeModel.ts's keys); the hints are on only for a new install and after "Show me around again".
 */
import { HINTS_KEY, WELCOME_KEY, dismiss, readHints, type HintRoute, type HintsState } from './welcomeModel'

const store = (): Storage | null => {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

export const hints = $state<{ now: HintsState }>({ now: readHints(store()?.getItem(HINTS_KEY) ?? null) })

function saveHints(s: HintsState): void {
  hints.now = s
  store()?.setItem(HINTS_KEY, JSON.stringify(s))
}

export function welcomed(): boolean {
  return store()?.getItem(WELCOME_KEY) != null
}
/** The welcome answered (Continue or Skip): it never shows again, and this new install gets the hints. */
export function markWelcomed(how: 'continued' | 'skipped'): void {
  store()?.setItem(WELCOME_KEY, how)
  saveHints({ on: true, seen: [] })
}
export function dismissHint(r: HintRoute): void {
  saveHints(dismiss(hints.now, r))
}
/** "Show me around again": every hint shows once more */
export function resetHints(): void {
  saveHints({ on: true, seen: [] })
}

/** What asks App to open the walkthrough ("Show me around again" in Settings and ⌘K); App sets it. */
export const tour = { show: (): void => {} }

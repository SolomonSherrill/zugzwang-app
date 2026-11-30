/**
 * Board, play, review and sound preferences (BOARD-1; DESIGN.md "Owner rulings, 2026-11-29 (BOARD-1)", B and D),
 * persisted to localStorage like the other UI settings. Every board and screen reads them; Settings writes them.
 * Defaults are the options R9SettingsPlay draws selected (D1). The pure parts (defaults, reading a stored value)
 * are in prefsModel.ts so they are tested in Node.
 */
import { DEFAULT_PREFS, readPrefs, type Prefs } from './prefsModel'

export const PREFS_KEY = 'zugzwang.prefs'

function load(): Prefs {
  try {
    return readPrefs(globalThis.localStorage?.getItem(PREFS_KEY) ?? null)
  } catch {
    return { ...DEFAULT_PREFS }
  }
}

export const prefs = $state<Prefs>(load())

export function setPref<K extends keyof Prefs>(key: K, value: Prefs[K]): void {
  prefs[key] = value
  try {
    globalThis.localStorage?.setItem(PREFS_KEY, JSON.stringify({ ...prefs }))
  } catch {
    /* private mode: the choice lasts the session */
  }
}

/** Re-read the stored preferences (a test, or another window wrote them). */
export function reloadPrefs(): void {
  Object.assign(prefs, load())
}

// ── reduced motion: the setting "Follow the system's reduced motion" (on by default) and the system's own ──
const mq = (() => {
  try {
    return globalThis.matchMedia?.('(prefers-reduced-motion: reduce)') ?? null
  } catch {
    return null
  }
})()
const sys = $state({ reduce: mq?.matches ?? false })
mq?.addEventListener?.('change', (e) => (sys.reduce = e.matches))

/** True when motion is to be reduced: the system asks for it and the app follows the system. */
export function reducedMotion(): boolean {
  return prefs.followReducedMotion && sys.reduce
}
/** For tests: what the system reports. */
export function setSystemReducedMotion(on: boolean): void {
  sys.reduce = on
}

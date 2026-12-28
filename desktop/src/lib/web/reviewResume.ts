/** WEB-1c C1: a phone review stopped by a reload (a phone that dropped the tab while it was in the background) starts again.
 *  The phone Review marks the game while its review runs and clears it when the review ends; at start the website (on a phone)
 *  opens the marked game's Review, which starts the review again. This tab's session only. The stored plies are not reused yet:
 *  the review starts again from the first move. */
const KEY = 'zugzwang.phoneReviewRun'
const store = (): Storage | null => {
  try {
    return globalThis.sessionStorage ?? null
  } catch {
    return null
  }
}
/** the engine the run used ('full' | 'lite'), so it starts again without asking */
export function markRun(gameId: number, engine: 'full' | 'lite' | null): void {
  store()?.setItem(KEY, String(gameId) + (engine ? ':' + engine : ''))
}
/** the stopped run's engine, when it was kept */
export function stoppedEngine(): 'full' | 'lite' | null {
  const e = store()?.getItem(KEY)?.split(':')[1]
  return e === 'full' || e === 'lite' ? e : null
}
export function clearRun(gameId: number): void {
  const s = store()
  if (s?.getItem(KEY)?.split(':')[0] === String(gameId)) s.removeItem(KEY)
}
/** the game whose review a reload stopped, or null */
export function stoppedRun(): number | null {
  const v = store()?.getItem(KEY)?.split(':')[0]
  const n = v ? Number(v) : NaN
  return Number.isInteger(n) && n > 0 ? n : null
}

/* WEB-1b C1 (WEB.md "WEB-1b", Z2): the library's storage (SQLite's opfs-sahpool) has one holder at a time: a page that starts while
 * another page of the site still holds it (another tab; the page just left by a link, whose worker is still closing) finds every file
 * held (NoModificationAllowedError). Opening is retried with backoff until the files are free or the bound passes.
 *
 * The bound: B1 measured a page left by a link (or closed) letting go 3-99 ms after it is left (Chromium 159 with the back-forward
 * cache on and off, Firefox 159, before and after the fix; review/scratch/web1b/*.json, "release"), so 3x the slowest is under a
 * second: the bound is the plan's floor, 10 s. A real failure (anything but "held") is thrown at once.
 * An ES module: the core worker imports it, and so do the tests (src/lib/web/libraryWait.test.ts). */

export const WAIT = { firstMs: 50, maxStepMs: 1000, boundMs: 10000 }

/** The pool's files are held by another page (not a real failure) */
export function isHeld(e) {
  const name = e && e.name
  const msg = String((e && e.message) || '')
  return name === 'NoModificationAllowedError' || /Access Handles cannot be created|another open Access Handle/i.test(msg)
}

/** open() until it does not throw "held": {value, tries, waitedMs}. Past the bound: an Error named LibraryHeld. */
export async function waitForPool(open, opts) {
  const o = opts || {}
  const now = o.now || (() => Date.now())
  const sleep = o.sleep || ((ms) => new Promise((r) => setTimeout(r, ms)))
  const bound = o.boundMs != null ? o.boundMs : WAIT.boundMs
  const maxStep = o.maxStepMs != null ? o.maxStepMs : WAIT.maxStepMs
  let step = o.firstMs != null ? o.firstMs : WAIT.firstMs
  const t0 = now()
  for (let tries = 1; ; tries++) {
    try {
      const value = await open(tries)
      return { value, tries, waitedMs: now() - t0 }
    } catch (e) {
      if (!isHeld(e)) throw e
      const waited = now() - t0
      if (waited >= bound) {
        const err = new Error('The library is open in another tab or window of Zugzwang.')
        err.name = 'LibraryHeld'
        err.tries = tries
        err.waitedMs = waited
        err.cause = e
        throw err
      }
      if (o.onWait) o.onWait({ tries, waitedMs: Math.round(waited), error: (e && e.name) + ': ' + ((e && e.message) || '') })
      await sleep(Math.min(step, bound - waited))
      step = Math.min(step * 2, maxStep)
    }
  }
}

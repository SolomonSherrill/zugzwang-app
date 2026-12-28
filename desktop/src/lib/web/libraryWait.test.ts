import { describe, expect, it } from 'vitest'
// the core worker's own module (desktop/web/libraryWait.mjs; its types in libraryWait.d.mts)
import { WAIT, isHeld, waitForPool } from '../../../web/libraryWait.mjs'

/** WEB-1b C1: the library held by another page is waited for, with backoff, up to the bound; a real failure is not. */
const held = () => Object.assign(new Error("Failed to execute 'createSyncAccessHandle' on 'FileSystemFileHandle': Access Handles cannot be created if there is another open Access Handle or Writable stream associated with the same file."), { name: 'NoModificationAllowedError' })

function clock() {
  let t = 0
  const slept: number[] = []
  return { now: () => t, sleep: async (ms: number) => { slept.push(ms); t += ms }, slept, advance: (ms: number) => (t += ms) }
}

describe('waitForPool', () => {
  it('opens at once when the library is free', async () => {
    const c = clock()
    const r = await waitForPool(async () => 'pool', c)
    expect(r).toEqual({ value: 'pool', tries: 1, waitedMs: 0 })
    expect(c.slept).toEqual([])
  })

  it('waits while another page holds the library, backing off 50 ms doubling to 1 s, and says so', async () => {
    const c = clock()
    const waits: number[] = []
    let n = 0
    const r = await waitForPool(async () => {
      if (++n < 8) throw held()
      return 'pool'
    }, { ...c, onWait: (w: { tries: number }) => waits.push(w.tries) })
    expect(r.value).toBe('pool')
    expect(r.tries).toBe(8)
    expect(c.slept).toEqual([50, 100, 200, 400, 800, 1000, 1000])
    expect(waits).toEqual([1, 2, 3, 4, 5, 6, 7])
  })

  it('gives up after the bound (10 s) with LibraryHeld, never sooner', async () => {
    const c = clock()
    let n = 0
    const err = await waitForPool(async () => {
      n++
      throw held()
    }, c).then(() => new Error('opened'), (e: Error) => e)
    expect(err.name).toBe('LibraryHeld')
    expect(c.now()).toBe(WAIT.boundMs)
    expect(c.slept.reduce((a, b) => a + b, 0)).toBe(10_000)
    expect(n).toBe(c.slept.length + 1)
  })

  it('reports a real failure at once, without waiting', async () => {
    const c = clock()
    const err = await waitForPool(async () => {
      throw Object.assign(new Error('quota'), { name: 'QuotaExceededError' })
    }, c).then(() => new Error('opened'), (e: Error) => e)
    expect(err.name).toBe('QuotaExceededError')
    expect(c.slept).toEqual([])
  })

  it('reads "held" from the error the browsers give', () => {
    expect(isHeld(held())).toBe(true)
    expect(isHeld(Object.assign(new Error('x'), { name: 'NoModificationAllowedError' }))).toBe(true)
    expect(isHeld(new Error('disk I/O error'))).toBe(false)
    expect(isHeld(null)).toBe(false)
  })
})

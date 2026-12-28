import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ReviewWakeLock } from './wakeLock'

// WEB-1c C1: the screen kept on while a review runs, and only then; taken again when the page comes back into view
function fakeLock() {
  const calls = { requests: 0, releases: 0 }
  const request = vi.fn(async () => {
    calls.requests++
    const s = { released: false, release: async () => { s.released = true; calls.releases++ } }
    return s
  })
  Object.defineProperty(globalThis.navigator, 'wakeLock', { value: { request }, configurable: true })
  return calls
}
const tick = () => new Promise((r) => setTimeout(r, 0))
// the tests run under Node: a page's document reduced to what the lock uses (its events and visibilityState)
const g = globalThis as unknown as { document?: unknown }
beforeEach(() => {
  g.document = Object.assign(new EventTarget(), { visibilityState: 'visible' })
})

describe('ReviewWakeLock', () => {
  afterEach(() => {
    Reflect.deleteProperty(globalThis.navigator, 'wakeLock')
    delete g.document
  })
  it('takes the lock when a review starts and lets it go when it ends', async () => {
    const calls = fakeLock()
    const w = new ReviewWakeLock()
    w.set(true)
    await tick()
    expect(calls.requests).toBe(1)
    expect(w.held).toBe(true)
    w.set(true)
    await tick()
    expect(calls.requests).toBe(1)
    w.set(false)
    await tick()
    expect(calls.releases).toBe(1)
    expect(w.held).toBe(false)
  })
  it('takes it again when the page comes back into view, only while a review runs', async () => {
    const calls = fakeLock()
    const w = new ReviewWakeLock()
    w.set(true)
    await tick()
    // the browser lets the lock go when the page is hidden
    ;(w as unknown as { lock: { released: boolean } }).lock.released = true
    ;(g.document as EventTarget).dispatchEvent(new Event('visibilitychange'))
    await tick()
    expect(calls.requests).toBe(2)
    w.set(false)
    ;(g.document as EventTarget).dispatchEvent(new Event('visibilitychange'))
    await tick()
    expect(calls.requests).toBe(2)
  })
  it('does nothing where the API is missing', async () => {
    const w = new ReviewWakeLock()
    w.set(true)
    await tick()
    expect(w.held).toBe(false)
    w.set(false)
  })
})

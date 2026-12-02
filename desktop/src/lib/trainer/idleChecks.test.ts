import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { startIdleChecks } from './idleChecks'

describe('OPEN-6 D4: the background check while idle', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  function rig(answer: unknown = { started: true }) {
    const sent: boolean[] = []
    let done: ((d: { yielded?: string | null }) => void) | null = null
    const target = new EventTarget()
    const stop = startIdleChecks({
      send: (idle) => (sent.push(idle), Promise.resolve(idle ? answer : { yielded: true })),
      onDone: (fn) => ((done = fn), () => (done = null)),
      target,
      idleMs: 1000,
    })
    return { sent, target, stop, done: (d: { yielded?: string | null }) => done?.(d) }
  }

  it('starts after a quiet while, not before', async () => {
    const r = rig()
    await vi.advanceTimersByTimeAsync(999)
    expect(r.sent).toEqual([])
    await vi.advanceTimersByTimeAsync(1)
    expect(r.sent).toEqual([true])
    r.stop()
  })

  it('input before the while keeps it waiting; input after stops it at once', async () => {
    const r = rig()
    await vi.advanceTimersByTimeAsync(800)
    r.target.dispatchEvent(new Event('pointermove'))
    await vi.advanceTimersByTimeAsync(800)
    expect(r.sent).toEqual([])
    await vi.advanceTimersByTimeAsync(200)
    expect(r.sent).toEqual([true])
    r.target.dispatchEvent(new Event('keydown'))
    expect(r.sent).toEqual([true, false])                           // at once, no timer
    r.target.dispatchEvent(new Event('keydown'))
    expect(r.sent).toEqual([true, false])                           // once
    await vi.advanceTimersByTimeAsync(1000)
    expect(r.sent).toEqual([true, false, true])                      // resumes on the next idle
    r.stop()
    expect(r.sent).toEqual([true, false, true, false])               // leaving stops it
  })

  it('asks again later when something it yields to was running', async () => {
    const r = rig({ started: false, busy: 'analysis' })
    await vi.advanceTimersByTimeAsync(1000)
    expect(r.sent).toEqual([true])
    await vi.advanceTimersByTimeAsync(1000)
    expect(r.sent).toEqual([true, true])
    r.stop()
  })

  it('after it stopped for the trainer\'s own check it asks again; after input it waits for the next idle', async () => {
    const r = rig()
    await vi.advanceTimersByTimeAsync(1000)
    r.done({ yielded: 'trainer' })
    await vi.advanceTimersByTimeAsync(1000)
    expect(r.sent).toEqual([true, true])
    r.done({ yielded: null })                                       // finished: nothing more until the next idle
    await vi.advanceTimersByTimeAsync(5000)
    expect(r.sent).toEqual([true, true])
    r.stop()
  })
})

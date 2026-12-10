import { describe, expect, it, vi } from 'vitest'
import { sidecar, type MoveCost } from '../api'
import { MoveCosts } from './moveCost.svelte'

// COST-3 C: the store of the moves' costs. A packaged build (show false) asks nothing; a dev build asks a key once, keeps the answer,
// and takes a pending move's texts from the `move_cost` event (which may come before the reply)
const flush = () => new Promise((r) => setTimeout(r, 0))

describe('MoveCosts', () => {
  it('a packaged build asks nothing', async () => {
    const s = new MoveCosts(false)
    const call = vi.fn(async () => ({ key: 'k', sentence: 'x' }) as MoveCost)
    s.ask('k', call)
    await flush()
    expect(call).not.toHaveBeenCalled()
    expect(s.get('k')).toBeNull()
  })
  it('a dev build asks once and keeps the answer', async () => {
    const s = new MoveCosts(true)
    const call = vi.fn(async () => ({ key: 'k1', sentence: 'x', line: null }) as MoveCost)
    s.ask('k1', call)
    s.ask('k1', call)
    await flush()
    expect(call).toHaveBeenCalledTimes(1)
    expect(s.get('k1')?.sentence).toBe('x')
  })
  it('pending, then the event', async () => {
    const handlers: Record<string, (d: Record<string, unknown>) => void> = {}
    const on = vi.spyOn(sidecar, 'on').mockImplementation(((name: string, h: (d: Record<string, unknown>) => void) => {
      handlers[name] = h
    }) as never)
    const s = new MoveCosts(true)
    s.ask('k2', async () => ({ key: 'k2', pending: true }))
    await flush()
    expect(s.get('k2')?.pending).toBe(true)
    handlers['move_cost']({ key: 'other', sentence: 'not mine' })
    expect(s.get('other')).toBeNull()
    handlers['move_cost']({ key: 'k2', sentence: 'y', line: 'z' })
    expect(s.get('k2')).toEqual({ key: 'k2', sentence: 'y', line: 'z' })
    on.mockRestore()
  })
  it('the event before the reply: the pending reply does not hide it', async () => {
    const handlers: Record<string, (d: Record<string, unknown>) => void> = {}
    const on = vi.spyOn(sidecar, 'on').mockImplementation(((name: string, h: (d: Record<string, unknown>) => void) => {
      handlers[name] = h
    }) as never)
    const s = new MoveCosts(true)
    let answer: (v: MoveCost) => void = () => {}
    s.ask('k3', () => new Promise<MoveCost>((r) => (answer = r)))
    handlers['move_cost']({ key: 'k3', sentence: 'early' })
    answer({ key: 'k3', pending: true })
    await flush()
    expect(s.get('k3')?.sentence).toBe('early')
    on.mockRestore()
  })
})

describe('MoveCosts.forget (UX-2 C)', () => {
  it("a game turned on or off: its keys are asked again (in its voice now), the others' kept", async () => {
    const s = new MoveCosts(true)
    const call = vi.fn(async () => ({ key: 'x', sentence: 'you' }) as MoveCost)
    s.ask('r:7:1:3', call)
    s.ask('r:70:1:3', call)
    await flush()
    s.forget('r:7:')
    expect(s.get('r:7:1:3')).toBeNull()
    expect(s.get('r:70:1:3')?.sentence).toBe('you')
    s.ask('r:7:1:3', call)
    await flush()
    expect(call).toHaveBeenCalledTimes(3)
  })
})

import { describe, expect, it } from 'vitest'
import { FrameWindow } from './frameMeter'

describe('the frame meter (BOARD-2 D2)', () => {
  it('reads 120 fps and the worst frame of the last second', () => {
    const w = new FrameWindow()
    expect(w.reading()).toBeNull()
    let t = 0
    for (let i = 0; i < 200; i++) {
      t += i === 150 ? 25 : 1000 / 120
      w.push(t)
    }
    const r = w.reading()!
    expect(r.fps).toBeGreaterThanOrEqual(110)
    expect(r.fps).toBeLessThanOrEqual(121)
    expect(r.worst).toBe(25)
  })
  it('forgets frames older than a second', () => {
    const w = new FrameWindow()
    w.push(0)
    w.push(40)
    for (let t = 1100; t <= 2100; t += 1000 / 60) w.push(t)
    expect(w.reading()!.worst).toBeLessThan(17)
    expect(w.reading()!.fps).toBe(60)
  })
})

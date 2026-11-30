/**
 * BOARD-2 D2 (owner, 2026-11-29): the frame meter's arithmetic. Pure: tested in Node (frameMeter.test.ts). Each frame's
 * time stamp (requestAnimationFrame's) goes in; out comes the last second's frames per second and its worst frame.
 */
export class FrameWindow {
  private stamps: number[] = []
  constructor(private span = 1000) {}

  push(t: number): void {
    this.stamps.push(t)
    const from = t - this.span
    let i = 0
    while (i < this.stamps.length - 1 && this.stamps[i] < from) i++
    if (i) this.stamps.splice(0, i)
  }

  /** frames shown in the last second and the longest gap between two of them (ms); null before two frames */
  reading(): { fps: number; worst: number } | null {
    const s = this.stamps
    if (s.length < 2) return null
    let worst = 0
    for (let i = 1; i < s.length; i++) worst = Math.max(worst, s[i] - s[i - 1])
    const elapsed = s[s.length - 1] - s[0]
    return { fps: elapsed > 0 ? Math.round(((s.length - 1) * 1000) / elapsed) : 0, worst: Math.round(worst * 10) / 10 }
  }
}

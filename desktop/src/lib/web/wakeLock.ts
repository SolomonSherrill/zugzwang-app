/** WEB-1c C1 (WEB.md V5): the screen kept on while a review runs on a phone, and only then (WB6 (1): "the screen stays on
 *  until it finishes"). The Screen Wake Lock API: taken when a review starts, taken again when the page comes back into view
 *  (the browser lets it go when the page is hidden), let go when the review ends. Where the API is missing, nothing happens. */
type Sentinel = { release: () => Promise<void>; released?: boolean }
type WakeNav = { wakeLock?: { request: (t: 'screen') => Promise<Sentinel> } }

export class ReviewWakeLock {
  private want = false
  private lock: Sentinel | null = null
  private onVis = () => {
    if (this.want && document.visibilityState === 'visible') void this.take()
  }

  get held(): boolean {
    return !!this.lock && !this.lock.released
  }

  /** a review is running (true) or not (false) */
  set(running: boolean): void {
    if (running === this.want) return
    this.want = running
    const doc = typeof document === 'undefined' ? null : document
    if (running) {
      doc?.addEventListener('visibilitychange', this.onVis)
      void this.take()
    } else {
      doc?.removeEventListener('visibilitychange', this.onVis)
      const l = this.lock
      this.lock = null
      void l?.release().catch(() => {})
    }
  }

  private async take(): Promise<void> {
    const wl = (globalThis.navigator as WakeNav | undefined)?.wakeLock
    if (!wl || this.held) return
    try {
      // the wake lock's kind kept apart from the call (tools/rpc_map.py reads .request('<name>') as a sidecar call)
      const kind = 'screen' as const
      const l = await wl.request(kind)
      if (!this.want) void l.release().catch(() => {})
      else this.lock = l
    } catch {
      /* refused (battery saver, a hidden page): nothing to do */
    }
  }
}

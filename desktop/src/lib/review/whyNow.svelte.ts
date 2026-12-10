/**
 * WHY-NOW-2 E (build.SHOW_WHY_NOW, on in every build since SHIP-1 Z4): "why it works now" asked of the sidecar (`move_why_now`) and kept by key, as
 * COST-3's move costs are (moveCost.svelte.ts): an answer is at once (the sentence, or "none") or "pending", and then it arrives as a
 * `move_why_now` event; the card shows what it shows today until it comes. A key is asked once.
 */
import { sidecar, type MoveWhyNow } from '../api'
import { SHOW_WHY_NOW } from '../build'

export class WhyNows {
  byKey = $state<Record<string, MoveWhyNow>>({})
  private asked = new Set<string>()
  private attached = false
  private show: boolean

  constructor(show: boolean = SHOW_WHY_NOW) {
    this.show = show
  }

  private onEvent = (d: Record<string, unknown>) => {
    const w = d as unknown as MoveWhyNow
    if (!w || typeof w.key !== 'string' || !this.asked.has(w.key)) return
    this.byKey = { ...this.byKey, [w.key]: w }
  }

  /** Ask for `key` once (nothing where the build does not show it). */
  ask(key: string, call: () => Promise<MoveWhyNow>): void {
    if (!this.show || this.asked.has(key)) return
    if (!this.attached) {
      this.attached = true
      sidecar.on('move_why_now', this.onEvent)
    }
    this.asked.add(key)
    call()
      .then((r) => {
        // the event can come before the reply: a pending reply never hides an answer already here
        if (!(r.pending && this.byKey[key])) this.byKey = { ...this.byKey, [key]: r }
      })
      .catch(() => this.asked.delete(key))
  }

  get(key: string | null): MoveWhyNow | null {
    return key ? (this.byKey[key] ?? null) : null
  }
}

/** the app's one store (Review's card asks; Review's board reads the same answer for its marks) */
export const whyNows = new WhyNows()

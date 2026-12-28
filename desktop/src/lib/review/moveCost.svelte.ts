/**
 * COST-3 C, COST-6 E (build.SHOW_COST; which sets answer: the sidecar's config.COST_SETS): the moves' costs asked of the sidecar (`move_cost`, `move_cost_line`) and kept by key.
 * An answer is at once (the texts, or "none") or "pending", and then the texts arrive as a `move_cost` event, as move labels do: the
 * card shows what it shows today until they come. A key is asked once.
 */
import { sidecar, type MoveCost } from '../api'
import { SHOW_COST } from '../build'

export class MoveCosts {
  byKey = $state<Record<string, MoveCost>>({})
  private asked = new Set<string>()
  private attached = false
  private show: boolean

  constructor(show: boolean = SHOW_COST) {
    this.show = show
  }

  private onCost = (d: Record<string, unknown>) => {
    const c = d as unknown as MoveCost
    if (!c || typeof c.key !== 'string' || !this.asked.has(c.key)) return
    this.byKey = { ...this.byKey, [c.key]: c }
  }

  /** Ask for `key`'s cost once (nothing where the build does not show it). */
  ask(key: string, call: () => Promise<MoveCost>): void {
    if (!this.show || this.asked.has(key)) return
    if (!this.attached) {
      this.attached = true
      sidecar.on('move_cost', this.onCost)
    }
    this.asked.add(key)
    call()
      .then((r) => {
        // the event can come before the reply: a pending reply never hides an answer already here
        if (!(r.pending && this.byKey[key])) this.byKey = { ...this.byKey, [key]: r }
      })
      .catch(() => this.asked.delete(key))
  }

  get(key: string | null): MoveCost | null {
    return key ? (this.byKey[key] ?? null) : null
  }

  /** UX-2 C: forget every key starting with *prefix* (a game turned on or off: its costs are asked again, in its voice) */
  forget(prefix: string): void {
    for (const k of [...this.asked]) if (k.startsWith(prefix)) this.asked.delete(k)
    this.byKey = Object.fromEntries(Object.entries(this.byKey).filter(([k]) => !k.startsWith(prefix)))
  }
}

/** the app's one store (Review's card and Analysis's move line) */
export const moveCosts = new MoveCosts()

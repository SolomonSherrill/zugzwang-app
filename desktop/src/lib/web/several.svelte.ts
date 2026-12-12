/** WEB-1 E: Review several…'s run on the website: what was asked (to resume it after a stop), and this browser's own measured
 *  time per game (the picker's estimate; DEFAULT_SECONDS_PER_GAME until one is measured). */
import { api, sidecar } from '../api'
import { DEFAULT_SECONDS_PER_GAME } from './severalModel'

const KEY = 'zugzwang.web.secondsPerGame'

export const several = $state<{ asked: number[] | 'all' | null; stopped: boolean; running: boolean }>({ asked: null, stopped: false, running: false })

export function secondsPerGame(): number {
  const v = Number(globalThis.localStorage?.getItem(KEY))
  return Number.isFinite(v) && v > 0 ? v : DEFAULT_SECONDS_PER_GAME
}

let listening = false
let lastAt: number | null = null
let lastDone = 0
function listen() {
  if (listening) return
  listening = true
  sidecar.on('sync_progress', (d: Record<string, unknown>) => {
    if (d.phase !== 'analyzing' || !several.running) return
    const done = Number(d.done) || 0
    const now = Date.now()
    if (lastAt !== null && done === lastDone + 1) {
      const s = (now - lastAt) / 1000
      const avg = (secondsPerGame() * 3 + s) / 4                 // a running mean, the latest weighed a quarter
      globalThis.localStorage?.setItem(KEY, String(Math.round(avg * 10) / 10))
    }
    lastAt = now
    lastDone = done
  })
  sidecar.on('sync_cancelled', () => {
    if (several.running) several.stopped = true
    several.running = false
  })
  sidecar.on('sync_finished', () => {
    if (several.running) {
      several.running = false
      several.stopped = false
      several.asked = null
    }
  })
}

/** Starts the run: *ids* newest first, or 'all' (every game not reviewed). Games reviewed meanwhile are skipped. */
export async function startSeveral(asked: number[] | 'all'): Promise<void> {
  listen()
  several.asked = asked
  several.stopped = false
  several.running = true
  lastAt = Date.now()
  lastDone = 0
  try {
    if (asked === 'all') await api.analyzePending()
    else await api.analyzeGames(asked)
  } catch (e) {
    several.running = false
    throw e
  }
}

export async function resumeSeveral(): Promise<void> {
  if (several.asked) await startSeveral(several.asked)
}

export async function stopSeveral(): Promise<void> {
  await api.cancelSync()
}

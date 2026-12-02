/**
 * COACH-3 C: the humanlike model (Maia-3) for every screen: its status, a download with its progress, and
 * `ensureModel()`, which the first Spar or Humanlike game calls: it downloads the standard model when none is installed
 * ("The first game downloads the humanlike model (91 MB, once)") and resolves once it is in, or with the reason the game
 * falls back to Stockfish (a refused or failed download, or a Mac where Maia cannot run).
 */
import { api, sidecar, type MaiaStatus } from '../api'
import { downloadFailed } from './maiaModel'
export { downloadFailed, firstGameLine, jobLine } from './maiaModel'

export interface MaiaJob {
  id: string
  done: number
  total: number
}

export const maia = $state<{
  status: MaiaStatus | null
  job: MaiaJob | null
  error: { id: string; message: string } | null
}>({ status: null, job: null, error: null })

let waiting: { id: string; resolve: (r: EnsureResult) => void }[] = []
let wired = false

export type EnsureResult = { ok: true; model: string } | { ok: false; reason: string }

export async function refreshMaia(): Promise<MaiaStatus | null> {
  try {
    maia.status = await api.maiaStatus()
    if (maia.status.enabled && maia.status.job) maia.job = maia.status.job
  } catch {
    /* the screens say what they can without it */
  }
  wire()
  return maia.status
}

function settle(id: string, r: EnsureResult) {
  const now = waiting.filter((w) => w.id === id)
  waiting = waiting.filter((w) => w.id !== id)
  for (const w of now) w.resolve(r)
}

function wire() {
  if (wired) return
  wired = true
  sidecar.on('maia_progress', (d) => {
    maia.job = d as unknown as MaiaJob
  })
  sidecar.on('maia_done', (d) => {
    const id = String(d.id)
    maia.job = null
    maia.error = null
    void refreshMaia().then(() => settle(id, { ok: true, model: id }))
  })
  sidecar.on('maia_error', (d) => {
    const id = String(d.id)
    const message = String(d.message ?? 'unknown error')
    maia.job = null
    maia.error = { id, message }
    void refreshMaia()
    settle(id, { ok: false, reason: downloadFailed(message) })
  })
}

/** Start downloading model `id` (the standard one by default); progress lands in `maia.job`. */
export async function downloadModel(id?: string): Promise<void> {
  wire()
  maia.error = null
  const r = await api.maiaDownload(id)
  if (r.started) maia.job = { id: r.id, done: 0, total: 0 }
  else await refreshMaia()
}

export async function cancelDownload(): Promise<void> {
  await api.maiaCancel()
}

export async function removeModel(id: string): Promise<void> {
  await api.maiaRemove(id)
  await refreshMaia()
}

/** The model that plays, or why the game is against Stockfish. With no model installed, downloads the standard one
 *  first (the first game's download) and waits for it. */
export async function ensureModel(): Promise<EnsureResult> {
  const st = await refreshMaia()
  if (!st) return { ok: false, reason: 'The humanlike model could not be read.' }
  if (!st.enabled) return { ok: false, reason: 'The humanlike model is off in this build.' }
  if (!st.available) return { ok: false, reason: st.reason ?? 'The humanlike model cannot run on this computer.' }
  if (st.plays) return { ok: true, model: st.plays }
  // a download already running (one started in Settings): the game waits for it rather than asking for another, which the
  // sidecar refuses; when it was the larger model, that one plays
  const running = st.job ?? maia.job
  if (running) {
    const p = new Promise<EnsureResult>((resolve) => waiting.push({ id: running.id, resolve }))
    const now = await refreshMaia()
    if (now && now.enabled && !now.job && now.plays) settle(running.id, { ok: true, model: now.plays })
    return p
  }
  const id = st.defaultId
  const p = new Promise<EnsureResult>((resolve) => waiting.push({ id, resolve }))
  try {
    await downloadModel(id)
  } catch (e) {
    settle(id, { ok: false, reason: downloadFailed(e instanceof Error ? e.message : String(e)) })
  }
  const now = maia.status
  if (now && now.enabled && now.plays) settle(id, { ok: true, model: now.plays })
  return p
}

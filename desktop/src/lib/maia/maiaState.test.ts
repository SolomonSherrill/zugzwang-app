/**
 * COACH-3 C: ensureModel, the first Spar or Humanlike game's model: it plays the installed one, downloads the standard one
 * and waits for it, says why when it cannot (off, unavailable, a failed or cancelled download), and waits for a download
 * already running (one started in Settings) instead of asking for another, which the sidecar refuses.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

type Listener = (d: Record<string, unknown>) => void
const listeners = new Map<string, Listener[]>()
type Download = (id?: string) => Promise<{ started: boolean; id: string }>
const state: { status: Record<string, unknown>; startDownload: Download & { mock?: unknown } } = {
  status: {},
  startDownload: async (id?: string) => ({ started: true, id: id ?? '23m' }),
}

vi.mock('../api', () => ({
  api: {
    maiaStatus: vi.fn(async () => state.status),
    maiaDownload: (id?: string) => state.startDownload(id),
    maiaCancel: vi.fn(async () => ({ cancelled: true })),
    maiaRemove: vi.fn(async () => ({ removed: '' })),
  },
  sidecar: {
    on: (ev: string, fn: Listener) => listeners.set(ev, [...(listeners.get(ev) ?? []), fn]),
  },
}))

const emit = (ev: string, d: Record<string, unknown>) => (listeners.get(ev) ?? []).forEach((f) => f(d))
const MODELS = [
  { id: '23m', label: 'Maia-3 23M', bytes: 90_756_674, default: true, installed: false },
  { id: '79m', label: 'Maia-3 79M', bytes: 311_459_394, default: false, installed: false },
]
const status = (o: Record<string, unknown> = {}) => ({
  enabled: true, available: true, reason: null, plays: null, models: MODELS, defaultId: '23m', runtime: null, job: null, last: null, ...o,
})
const tick = () => new Promise((r) => setTimeout(r, 0))

describe('ensureModel (the first game)', () => {
  beforeEach(() => {
    vi.resetModules()
    listeners.clear()
    state.startDownload = vi.fn<Download>(async (id?: string) => ({ started: true, id: id ?? '23m' }))
  })

  it('plays the installed model at once', async () => {
    state.status = status({ plays: '23m' })
    const { ensureModel } = await import('./maiaState.svelte')
    expect(await ensureModel()).toEqual({ ok: true, model: '23m' })
    expect(state.startDownload).not.toHaveBeenCalled()
  })

  it('downloads the standard model and waits for it', async () => {
    state.status = status()
    const { ensureModel } = await import('./maiaState.svelte')
    const p = ensureModel()
    await tick()
    expect(state.startDownload).toHaveBeenCalledWith('23m')
    state.status = status({ plays: '23m' })
    emit('maia_done', { id: '23m' })
    expect(await p).toEqual({ ok: true, model: '23m' })
  })

  it('says why when the download fails or is cancelled', async () => {
    state.status = status()
    const { ensureModel } = await import('./maiaState.svelte')
    const p = ensureModel()
    await tick()
    emit('maia_error', { id: '23m', message: 'HTTP 503' })
    expect(await p).toEqual({ ok: false, reason: 'The humanlike model could not be downloaded: HTTP 503' })
    const q = ensureModel()
    await tick()
    emit('maia_error', { id: '23m', message: 'download cancelled' })
    expect(await q).toEqual({ ok: false, reason: 'The humanlike model was not downloaded (the download was cancelled).' })
  })

  it('says why on a Mac that cannot run it, and when it is off', async () => {
    state.status = status({ available: false, reason: 'The humanlike model needs macOS 14 or later on a Mac with Apple silicon.' })
    const { ensureModel } = await import('./maiaState.svelte')
    expect(await ensureModel()).toEqual({ ok: false, reason: 'The humanlike model needs macOS 14 or later on a Mac with Apple silicon.' })
    state.status = { enabled: false }
    expect(await ensureModel()).toEqual({ ok: false, reason: 'The humanlike model is off in this build.' })
  })

  it('waits for a download already running (started in Settings), the larger model included, without asking for another', async () => {
    state.status = status({ job: { id: '79m', done: 1, total: 311_459_394 } })
    const { ensureModel } = await import('./maiaState.svelte')
    const p = ensureModel()
    await tick()
    expect(state.startDownload).not.toHaveBeenCalled()
    state.status = status({ plays: '79m' })
    emit('maia_done', { id: '79m' })
    expect(await p).toEqual({ ok: true, model: '79m' })
  })
})

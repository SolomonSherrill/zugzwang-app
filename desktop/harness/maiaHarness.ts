/**
 * COACH-3 C: the humanlike model (Maia-3) in the browser harness, in memory: its status, a download that emits
 * maia_progress and then maia_done (or maia_error), cancel and remove. The URL's ?maia= picks the start:
 *   none (default: nothing installed), installed (the standard model), both (the larger model plays),
 *   unavailable (Apple silicon before macOS 14), fail (a download fails at 30 %), off (the switch off).
 * Never the network; nothing is written anywhere.
 */
type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

const MODELS = [
  { id: '23m', label: 'Maia-3 23M', bytes: 90_756_674, default: true },
  { id: '79m', label: 'Maia-3 79M', bytes: 311_459_394, default: false },
]
export const UNAVAILABLE = 'The humanlike model needs macOS 14 or later on a Mac with Apple silicon.'

export function maiaHandlers(mode: string | null, opts: { stepMs?: number } = {}): Record<string, Handler> {
  const m = mode ?? 'none'
  const installed = new Set<string>(m === 'installed' ? ['23m'] : m === 'both' ? ['23m', '79m'] : [])
  let job: { id: string; done: number; total: number; timer: ReturnType<typeof setInterval> | null } | null = null
  const stepMs = opts.stepMs ?? 120
  const plays = () => (installed.has('79m') ? '79m' : installed.has('23m') ? '23m' : null)
  const status = () =>
    m === 'off'
      ? { enabled: false }
      : {
          enabled: true,
          available: m !== 'unavailable',
          reason: m === 'unavailable' ? UNAVAILABLE : null,
          plays: m === 'unavailable' ? null : plays(),
          models: MODELS.map((x) => ({ ...x, sha256: '', url: '', licence: 'CC BY-NC-SA 4.0', installed: installed.has(x.id) })),
          defaultId: '23m',
          runtime: null,
          job: job ? { id: job.id, done: job.done, total: job.total } : null,
          last: null,
        }
  const stop = () => {
    if (job?.timer) clearInterval(job.timer)
    job = null
  }
  return {
    maia_status: () => status(),
    maia_download: (p, emit) => {
      if (m === 'off') throw new Error('The humanlike model is off in this build.')
      if (m === 'unavailable') throw new Error(UNAVAILABLE)
      const id = String(p.id ?? '23m')
      if (installed.has(id)) return { started: false, id, installed: true }
      if (job) return { started: false, id: job.id }
      const total = MODELS.find((x) => x.id === id)!.bytes
      job = { id, done: 0, total, timer: null }
      job.timer = setInterval(() => {
        if (!job) return
        job.done = Math.min(total, job.done + Math.ceil(total / 10))
        if (m === 'fail' && job.done >= total * 0.3) {
          stop()
          emit('maia_error', { id, message: 'HTTP 503' })
          return
        }
        emit('maia_progress', { id, done: job.done, total })
        if (job.done >= total) {
          stop()
          installed.add(id)
          emit('maia_done', { id })
        }
      }, stepMs)
      return { started: true, id }
    },
    maia_cancel: (_p, emit) => {
      if (!job) return { cancelled: false }
      const id = job.id
      stop()
      emit('maia_error', { id, message: 'download cancelled' })
      return { cancelled: true }
    },
    maia_remove: (p) => {
      installed.delete(String(p.id))
      return { removed: String(p.id) }
    },
    maia_unload: () => ({ unloaded: true }),
  }
}

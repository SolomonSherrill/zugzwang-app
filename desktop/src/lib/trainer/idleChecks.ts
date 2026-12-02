/**
 * OPEN-6 D4 (DESIGN.md "OPEN-6" D4): the app is idle when no input (a key, a click, a scroll, the pointer moving) has come for
 * IDLE_MS; then the sidecar's background check runs (`trainer_background` idle=true), judging the repertoire's openings' lines
 * so a picked line seldom waits. The first input after stops it at once (idle=false: it ends after the position in hand). When
 * it stopped for something else (analysis, a sync, the trainer's own check) or could not start for it, it is asked again after
 * IDLE_MS while the app stays idle. Decided for the owner (OPEN-6 report): IDLE_MS = 30 s.
 */
export const IDLE_MS = 30_000
const INPUT = ['keydown', 'pointerdown', 'pointermove', 'wheel', 'touchstart'] as const

export interface IdleDeps {
  /** asks the sidecar (api.trainerBackground) */
  send: (idle: boolean) => Promise<{ started?: boolean; busy?: string; checked?: boolean; reason?: string } | unknown>
  /** listens for trainer_background_done (sidecar.on); returns the unsubscribe */
  onDone: (fn: (d: { yielded?: string | null }) => void) => () => void
  target?: Pick<EventTarget, 'addEventListener' | 'removeEventListener'>
  idleMs?: number
}

/** Starts watching; returns the stop (which also stops a check in progress). */
export function startIdleChecks(deps: IdleDeps): () => void {
  const target = deps.target ?? window
  const ms = deps.idleMs ?? IDLE_MS
  let idle = false
  let timer: ReturnType<typeof setTimeout> | null = null
  let stopped = false
  const arm = () => {
    if (timer) clearTimeout(timer)
    timer = setTimeout(goIdle, ms)
  }
  const ask = async () => {
    if (stopped || !idle) return
    try {
      const r = (await deps.send(true)) as { busy?: string } | null
      // something it yields to was running: ask again later, still idle
      if (r && r.busy && idle && !stopped) arm()
    } catch {
      /* the sidecar is restarting: the next idle asks again */
    }
  }
  function goIdle() {
    timer = null
    idle = true
    void ask()
  }
  const onInput = () => {
    if (stopped) return
    if (idle) {
      idle = false
      void Promise.resolve(deps.send(false)).catch(() => {})
    }
    arm()
  }
  const off = deps.onDone((d) => {
    // it stopped for analysis, a sync or the trainer's own check (not for input): try again after a while
    if (idle && !stopped && d.yielded && d.yielded !== 'input') arm()
  })
  for (const e of INPUT) target.addEventListener(e, onInput, { passive: true, capture: true } as AddEventListenerOptions)
  arm()
  return () => {
    stopped = true
    if (timer) clearTimeout(timer)
    for (const e of INPUT) target.removeEventListener(e, onInput, { capture: true } as EventListenerOptions)
    off()
    if (idle) void Promise.resolve(deps.send(false)).catch(() => {})
  }
}

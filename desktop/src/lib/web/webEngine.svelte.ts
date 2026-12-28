/** WEB-1 B2, B5 (WEB.md Y3, Y6): the website's engine as the page sees it. The rules are webEngineModel.ts's; this holds the
 *  state (the download's progress, the engine loaded, the phone's sheet), asks the core worker to load an engine
 *  ({webEngineLoad}) and hears back through the protocol's `web_engine` events. Desktop: never used (`PLATFORM` is 'desktop'). */
import { sidecar } from '../api'
import { PLATFORM } from '../platform'
import { postToWorker } from '../sidecar.web'
import { KEYS, beforeReview, isPhone, lostOnOpen, readKept, startOnGames, type Kept } from './webEngineModel'

export type Phase = 'idle' | 'download' | 'loading' | 'ready' | 'failed'

export const webEngine = $state({
  phase: 'idle' as Phase,
  kind: null as 'full' | 'lite' | null,
  loaded: 0,
  total: 0,
  cached: false,
  message: null as string | null,
  /** the phone's sheet, open while a Review waits for its answer */
  sheet: false,
  /** the review in this page runs on the lite engine: Review shows the fallback's line */
  fallback: null as Kept['fallback'],
})

let sheetAnswer: ((a: 'full' | 'lite' | 'cancel') => void) | null = null
const store = (): Storage | null => {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}
const get = (k: string) => store()?.getItem(k) ?? null
const set = (k: string, v: string | null) => {
  const s = store()
  if (!s) return
  if (v === null) s.removeItem(k)
  else s.setItem(k, v)
}
const kept = (): Kept => readKept(get)

export function phone(): boolean {
  if (typeof window === 'undefined') return false
  const coarse = typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches
  return isPhone({ coarse, screenW: window.screen?.width ?? 0, screenH: window.screen?.height ?? 0 })
}

function load(kind: 'full' | 'lite') {
  if (webEngine.kind === kind && webEngine.phase !== 'failed' && webEngine.phase !== 'idle') return
  webEngine.kind = kind
  webEngine.phase = kind === 'full' ? 'download' : 'loading'
  webEngine.message = null
  postToWorker({ webEngineLoad: { kind } })
}

/** The full engine, when this device uses it (computers: when games come in) */
export function startFullIfComputer(): void {
  if (PLATFORM !== 'web') return
  if (startOnGames({ phone: phone(), kept: kept() })) load('full')
}

/** WEB-1c C1: a review a reload stopped starts again with the answer the sheet already had (the next Review only) */
let resumeAnswer: 'full' | 'lite' | null = null
export function answerNextReview(a: 'full' | 'lite'): void {
  resumeAnswer = a
}

/** Before every Review on the website: the engine it runs on (a phone's first Review asks first). False: not now. */
export async function readyForReview(): Promise<boolean> {
  if (PLATFORM !== 'web') return true
  const k = kept()
  const fullLoaded = webEngine.kind === 'full' && (webEngine.phase === 'ready' || webEngine.phase === 'download' || webEngine.phase === 'loading')
  let choice = beforeReview({ phone: phone(), fullLoaded, kept: k })
  const answered = resumeAnswer
  resumeAnswer = null
  if (choice === 'sheet' && answered) choice = answered
  if (choice === 'sheet') {
    webEngine.sheet = true
    const a = await new Promise<'full' | 'lite' | 'cancel'>((resolve) => (sheetAnswer = resolve))
    webEngine.sheet = false
    if (a === 'cancel') return false
    if (a === 'lite') set(KEYS.fallback, 'refused')
    choice = a
  }
  if (choice === 'lite') {
    webEngine.fallback = kept().fallback ?? 'refused'
    load('lite')
  } else load('full')
  return true
}

/** The sheet's answer ("Download and review", "Review without it", "Not now") and its "Don't show this again" */
export function answerSheet(a: 'full' | 'lite' | 'cancel', dontShowAgain: boolean): void {
  if (dontShowAgain && a !== 'cancel') set(KEYS.sheetOff, '1')
  const r = sheetAnswer
  sheetAnswer = null
  r?.(a)
}

/** "Try the full review again": the fallback forgotten on this device */
export function tryFullAgain(): void {
  set(KEYS.fallback, null)
  webEngine.fallback = null
  load('full')
}

let started = false
/** WEB-1b C2, C4: the page let go of its core on purpose (a hand-over to another tab, a reload onto a new build), so the next
 *  page's lost-tab check does not read a review cut short as the engine having crashed the tab */
export function markLeftNormally(): void {
  set(KEYS.left, '1')
}

/** Once, at the page's start (App): the events, the lost-tab check, and a computer's download if games are already here */
export function initWebEngine(): void {
  if (PLATFORM !== 'web' || started) return
  started = true
  const k = kept()
  if (lostOnOpen(k)) set(KEYS.fallback, 'lost')
  set(KEYS.reviewing, null)
  set(KEYS.left, null)
  webEngine.fallback = kept().fallback
  window.addEventListener('pagehide', () => set(KEYS.left, '1'))
  window.addEventListener('pageshow', () => set(KEYS.left, null))
  sidecar.on<{ state: string; engine?: 'full' | 'lite'; loaded?: number; total?: number; cached?: boolean; message?: string }>('web_engine', (d) => {
    if (d.state === 'download') {
      webEngine.phase = 'download'
      webEngine.loaded = d.loaded ?? 0
      webEngine.total = d.total ?? 0
      webEngine.cached = !!d.cached
    } else if (d.state === 'loading') webEngine.phase = 'loading'
    else if (d.state === 'ready') {
      webEngine.phase = 'ready'
      webEngine.kind = d.engine ?? webEngine.kind
    } else if (d.state === 'failed') {
      webEngine.phase = 'failed'
      webEngine.message = d.message ?? null
      if (d.engine === 'full') set(KEYS.fallback, 'failed')
      webEngine.fallback = kept().fallback
    }
  })
  // a full review marked as running until it ends (the lost-tab check reads the mark on the next opening)
  sidecar.on<{ runId?: number }>('analysis_ply', (d) => {
    if (webEngine.kind === 'full' && d.runId != null && get(KEYS.reviewing) !== String(d.runId)) set(KEYS.reviewing, String(d.runId))
  })
  for (const ev of ['analysis_done', 'analysis_error', 'analysis_cancelled']) sidecar.on(ev, () => set(KEYS.reviewing, null))
  for (const ev of ['sync_done', 'sync_finished']) sidecar.on(ev, () => startFullIfComputer())
  sidecar
    .request<{ games: number }>('web_has_games')
    .then((r) => {
      if (r.games > 0) startFullIfComputer()
    })
    .catch(() => {})
}

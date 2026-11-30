/**
 * The analysis board's live lines (ANALYSIS-1 ruling 3): `analysis_live` asks the sidecar's analysis-board engine
 * (core/live_stream.py) for the position on the board, and every completed depth arrives as an `analysis_live` event,
 * until the maximum depth set in Settings or a pause. The deepest answer per position is kept while the screen is open,
 * so stepping back shows it at once and the light labels (lightLabels.ts) read it.
 */
import { api, sidecar, type AnalysisLiveEvent } from '../api'

export type StreamState =
  | { kind: 'idle' }
  | { kind: 'pending' }
  | { kind: 'lines'; ev: AnalysisLiveEvent; searching: boolean }
  | { kind: 'error'; message: string }
  | { kind: 'illegal'; message: string }

export class LiveStream {
  results = $state<Record<string, AnalysisLiveEvent>>({})
  private errors = $state<Record<string, { message: string; illegal: boolean }>>({})
  /** the position being searched now, or null (paused, or done) */
  searching = $state<string | null>(null)
  paused = $state(false)
  private maxDepth = 24

  state(fen: string): StreamState {
    const e = this.errors[fen]
    if (e) return e.illegal ? { kind: 'illegal', message: e.message } : { kind: 'error', message: e.message }
    const r = this.results[fen]
    if (r) return { kind: 'lines', ev: r, searching: this.searching === fen }
    return this.searching === fen ? { kind: 'pending' } : { kind: 'idle' }
  }

  /** Search `fen` up to `maxDepth` unless paused or already searched that deep. */
  request(fen: string, maxDepth: number): void {
    this.maxDepth = maxDepth
    if (this.paused || this.errors[fen]) return
    const have = this.results[fen]
    if (have && have.depth >= maxDepth) {
      if (this.searching) void api.analysisLiveStop().catch(() => {})
      this.searching = null
      return
    }
    if (this.searching === fen) return
    this.searching = fen
    api.analysisLive(fen, maxDepth).catch((e: unknown) => {
      this.errors = { ...this.errors, [fen]: { message: e instanceof Error ? e.message : String(e), illegal: true } }
      if (this.searching === fen) this.searching = null
    })
  }

  pause(): void {
    this.paused = true
    this.searching = null
    void api.analysisLiveStop().catch(() => {})
  }

  resume(fen: string): void {
    this.paused = false
    this.request(fen, this.maxDepth)
  }

  retry(fen: string): void {
    const { [fen]: _drop, ...rest } = this.errors
    this.errors = rest
    this.request(fen, this.maxDepth)
  }

  private onLive = (d: Record<string, unknown>) => {
    const ev = d as unknown as AnalysisLiveEvent
    if (ev.error) {
      this.errors = { ...this.errors, [ev.fen]: { message: ev.error, illegal: false } }
      if (this.searching === ev.fen) this.searching = null
      return
    }
    const have = this.results[ev.fen]
    if (!have || ev.depth >= have.depth) this.results = { ...this.results, [ev.fen]: ev }
    if (ev.final && this.searching === ev.fen) this.searching = null
  }

  attach(): () => void {
    sidecar.on('analysis_live', this.onLive)
    return () => {
      sidecar.off('analysis_live', this.onLive)
      void api.analysisLiveStop().catch(() => {})
    }
  }
}

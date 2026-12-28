/** WEB-0 B1 (WEB.md W4): the web twin of the sidecar's process. The website's core runs in a worker (`web/core.worker.js`:
 *  Pyodide, the core, the sidecar's dispatch and Stockfish 18 lite), which speaks the same JSON protocol by messages: one request
 *  object per message in, every reply and event out as the sidecar would write it on stdout. This transport hands those to the
 *  ordinary client (`Sidecar.useTransport`), so nothing above it knows which platform it is on. */
import type { SidecarProcess, SidecarTransport } from './sidecar'

/** Events the worker sends about itself (loading, storage), not the sidecar's protocol: passed to *onStatus*, not to the client. */
const OWN = new Set(['web_progress', 'web_ready', 'web_fatal', 'web_storage_error', 'web_timing', 'web_synced'])

let current: Worker | null = null

/** WEB-1 D (WEB.md Y8): the worker's own calls (the library's files), answered by {event: 'web_call', data: {id, ok, result}} */
let callN = 0
const calls = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>()
// the worker's core is up (its web_ready): a call made before waits for it
let markReady: () => void = () => {}
let ready: Promise<void> = new Promise((r) => (markReady = r))
export async function callWorker<T>(kind: string, payload: Record<string, unknown> = {}, transfer: Transferable[] = []): Promise<T> {
  if (!current) throw new Error('The app is still starting.')
  await ready
  const w = current
  if (!w) throw new Error('The app is still starting.')
  const id = ++callN
  const p = new Promise<T>((resolve, reject) => calls.set(id, { resolve: resolve as (v: unknown) => void, reject }))
  w.postMessage({ webCall: { id, kind, ...payload } }, transfer)
  return p
}

/** WEB-1 B2 (WEB.md Y3): a message to the core worker that is not the protocol (the engine's load: {webEngineLoad}, {webEngineState}).
 *  False when no worker runs yet. */
export function postToWorker(msg: Record<string, unknown>): boolean {
  if (!current) return false
  current.postMessage(msg)
  return true
}

export class WorkerTransport implements SidecarTransport {
  constructor(
    private url: string,
    private onStatus: (event: string, data: Record<string, unknown>) => void = () => {},
    /** WEB-1b C4: asked before the one restart; false: no restart (the page reloads itself onto a newer build instead) */
    private beforeRespawn: (() => Promise<boolean>) | null = null,
  ) {}

  /** Sidecar's restart asks this first (SidecarTransport.respawn) */
  respawn(): Promise<boolean> {
    return this.beforeRespawn ? this.beforeRespawn() : Promise.resolve(true)
  }

  async spawn(onLine: (chunk: string) => void, onClose: () => void): Promise<SidecarProcess> {
    const worker = new Worker(this.url, { type: 'module' })
    current = worker
    ready = new Promise((r) => (markReady = r))
    let closed = false
    const close = () => {
      if (!closed) {
        closed = true
        onClose()
      }
    }
    worker.onmessage = (e: MessageEvent) => {
      const m = e.data as { event?: string; data?: Record<string, unknown> }
      if (m && m.event === 'web_call') {
        const d = m.data as { id: number; ok: boolean; result: unknown }
        const c = calls.get(d.id)
        calls.delete(d.id)
        if (c) (d.ok ? c.resolve(d.result) : c.reject(new Error(String(d.result))))
        return
      }
      if (m && m.event === 'web_ready') markReady()
      if (m && m.event && OWN.has(m.event)) {
        this.onStatus(m.event, m.data ?? {})
        if (m.event === 'web_fatal') {
          // WEB-1b C4: a worker that failed is ended before the restart, so nothing it opened is still held when the next one starts
          worker.terminate()
          close()
        }
        return
      }
      onLine(JSON.stringify(m) + '\n')
    }
    worker.onerror = (e: ErrorEvent) => {
      this.onStatus('web_fatal', { message: e.message })
      worker.terminate()
      close()
    }
    return {
      write: async (line: string) => {
        for (const part of line.split('\n')) if (part.trim()) worker.postMessage(JSON.parse(part))
      },
      kill: async () => {
        worker.terminate()
        close()
      },
    }
  }
}

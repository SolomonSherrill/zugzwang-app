/**
 * POLISH-1 D: the real App over the REAL sidecar, for timing screens' opens (harness/openProfile.ts). The page has no
 * process of its own: the Playwright script exposes __realSpawn / __realWrite / __realKill, spawns sidecar/main.py with
 * ZUGZWANG_DB set to a backup COPY, and pushes each stdout chunk back through window.__realOnLine. Mounted first and the
 * sidecar started after, as App does in the real app (FIX-STARTUP).
 *
 *   ?screen=home|games|...   the screen the app opens on
 */
import { mount } from 'svelte'
import 'chessground/assets/chessground.base.css'
import 'chessground/assets/chessground.cburnett.css'
import '../src/lib/styles/fonts.css'
import '../src/lib/styles/tokens.css'
import '../src/app.css'
import App from '../src/App.svelte'
import { sidecar } from '../src/lib/api'
import type { SidecarTransport } from '../src/lib/sidecar'
import { lineSplitter } from './lineSplit'

interface RealBridge {
  __realSpawn(): Promise<void>
  __realWrite(line: string): Promise<void>
  __realKill(): Promise<void>
  __realOnLine?: (chunk: string) => void
  __realOnClose?: () => void
}
const w = window as unknown as RealBridge
/** every request: its method, when it was sent and answered (performance.now(), the page's clock); the spawn's times */
export interface RealLog { reqs: { id: number; method: string; sent: number; answered: number | null }[]; spawn: number | null; ready: number | null }
const log: RealLog = { reqs: [], spawn: null, ready: null }
;(window as unknown as { __realLog: RealLog }).__realLog = log
const byId = new Map<number, RealLog['reqs'][number]>()
const transport: SidecarTransport = {
  async spawn(onLine, onClose) {
    // LEVEL-1 D1: the client gets whole lines only (lineSplit.ts); before, each chunk went to it as it came
    w.__realOnLine = lineSplitter((l: string) => {
      const now = performance.now()
      try {
        const m = JSON.parse(l) as { id?: number; event?: string }
        if (m.event === 'ready' && log.ready === null) log.ready = now
        const r = m.id != null ? byId.get(m.id) : undefined
        if (r && r.answered === null) r.answered = now
      } catch { /* not JSON */ }
      onLine(l)
    })
    w.__realOnClose = onClose
    log.spawn = performance.now()
    await w.__realSpawn()
    return {
      write: (line: string) => {
        try {
          const m = JSON.parse(line) as { id: number; method: string }
          const r = { id: m.id, method: m.method, sent: performance.now(), answered: null }
          log.reqs.push(r)
          byId.set(m.id, r)
        } catch { /* not JSON */ }
        return w.__realWrite(line)
      },
      kill: () => w.__realKill(),
    }
  },
}
sidecar.useTransport(transport)
const q = new URLSearchParams(location.search)
type Route = 'home' | 'play' | 'games' | 'review' | 'analysis' | 'puzzles' | 'trainer' | 'coach' | 'insights' | 'friends' | 'friend' | 'settings'
// LEVEL-1 C: ?game=<id>&ply=<n> opens Review on a game (the screenshots of harness/lv1Shots.ts)
const game = q.get('game')
const ply = q.get('ply')
mount(App, {
  target: document.getElementById('app')!,
  props: { initial: { route: (q.get('screen') ?? 'home') as Route, gameId: game ? Number(game) : undefined, ply: ply ? Number(ply) : undefined } },
})

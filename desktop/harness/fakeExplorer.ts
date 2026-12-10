/**
 * The explorer in the browser harness (ANALYSIS-1): explorer_status, explorer_lookup, explorer_download and
 * explorer_cancel over constructed figures. At the position after 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 it answers the
 * figures the mockups draw (A1Explore: the elite file built by ANALYSIS-1 B; A1ReviewExplorer: 58 games of a user's,
 * either colour); elsewhere, deterministic made-up counts over the legal moves. Scenarios: `explorer-missing` (no file
 * downloaded: the download offer, then a download that completes), `explorer-download-held` (the same, its download held at
 * half way, for FIX-1 F7's colour check), `explorer-games-pending` (Your games being indexed).
 */
import { Chess } from 'chess.js'

type Emit = (event: string, data: Record<string, unknown>) => void
type Row = { uci: string; san: string; games: number; white: number; draws: number; black: number }

const A1 = 'r1bqkb1r/1ppp1ppp/p1n2n2/4p3/B3P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 2 5'
const r = (uci: string, san: string, games: number, white: number, draws: number): Row => ({ uci, san, games, white, draws, black: games - white - draws })
const A1_ELITE = [r('e1g1', 'O-O', 278280, 122663, 49009), r('d2d3', 'd3', 57260, 26457, 5459), r('d2d4', 'd4', 11385, 6236, 1000),
  r('d1e2', 'Qe2', 10313, 4759, 843), r('a4c6', 'Bxc6', 6036, 2881, 661), r('b1c3', 'Nc3', 5850, 2941, 617), r('e1f1', 'Kf1', 199, 79, 27),
  r('c2c3', 'c3', 192, 81, 25), r('a4b3', 'Bb3', 109, 44, 17), r('e1e2', 'Ke2', 11, 3, 2), r('h1g1', 'Rg1', 4, 1, 1), r('h2h3', 'h3', 3, 1, 1),
  r('a4b5', 'Bb5', 3, 1, 0)]
const A1_GAMES = [r('e1g1', 'O-O', 44, 26, 1), r('b1c3', 'Nc3', 8, 5, 1), r('d2d3', 'd3', 4, 1, 1), r('e1f1', 'Kf1', 1, 0, 0), r('a4b3', 'Bb3', 1, 0, 1)]
const A1_LEVEL = [r('e1g1', 'O-O', 18412, 9020, 610), r('b1c3', 'Nc3', 9877, 4930, 402), r('d2d3', 'd3', 6104, 3010, 236), r('a4c6', 'Bxc6', 3120, 1550, 120),
  r('d2d4', 'd4', 2410, 1240, 80), r('d1e2', 'Qe2', 1032, 506, 40), r('c2c3', 'c3', 610, 300, 22)]

/** deterministic counts over the legal moves: a stand-in, not data */
function madeUp(fen: string, scale: number): Row[] {
  let c: Chess
  try {
    c = new Chess(fen)
  } catch {
    return []
  }
  const moves = c.moves({ verbose: true })
  let h = 0
  for (const ch of fen) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  // every legal move, so a game's next move is always among them (Review's "this game")
  const order = moves.map((m, i) => ({ m, k: ((h ^ (i * 0x9e3779b1)) >>> 0) % 1000 })).sort((a, b) => a.k - b.k)
  return order.map(({ m }, i) => {
    const games = Math.max(1, Math.round(scale / 2 ** i))
    const white = Math.round(games * (0.38 + ((h >> i) & 7) / 50))
    const draws = Math.round(games * 0.1)
    return r(m.from + m.to + (m.promotion ?? ''), m.san, games, white, draws)
  })
}

function totals(rows: Row[]) {
  return {
    rows, total: rows.reduce((a, x) => a + x.games, 0), white: rows.reduce((a, x) => a + x.white, 0),
    draws: rows.reduce((a, x) => a + x.draws, 0), black: rows.reduce((a, x) => a + x.black, 0),
  }
}

const SPEEDS = ['bullet', 'blitz', 'rapid', 'classical']

function placement(speed: string | null, band: number | null) {
  const sp = speed && SPEEDS.includes(speed) ? speed : 'blitz'
  const b = band ?? 5
  const bands = [b - 1, b, b + 1].filter((x) => x >= 0 && x <= 11)
  const lo = (x: number) => (x === 0 ? null : 400 + 200 * x)
  const hi = (x: number) => (x === 11 ? null : 599 + 200 * x)
  const l = lo(bands[0])
  const h = hi(bands[bands.length - 1])
  const label = l === null ? `Lichess ${sp} games under ${h! + 1}` : h === null ? `Lichess ${sp} games ${l}+` : `Lichess ${sp} games ${l}–${h}`
  return {
    speed: sp, mostPlayed: 'blitz', speeds: SPEEDS, band: b, bands, lichessRating: band == null ? 1447 : null, belowFloor: false,
    origin: band == null ? 'chesscom' : 'chosen',
    source: band == null ? `From your Chess.com ${sp[0].toUpperCase() + sp.slice(1)} rating, 1034 (≈ Lichess 1447, ChessGoals)` : 'Chosen by you',
    label, files: bands.map((x) => `level-${sp}-${x}`),
  }
}

export function explorerHandlers(scenario: string | undefined) {
  const installed = new Set<string>()
  const files = [{ id: 'elite', kind: 'elite', band: null, speed: null, bytes: 22875339 }]
  for (const sp of SPEEDS) for (let b = 0; b <= 11; b++) files.push({ id: `level-${sp}-${b}`, kind: 'level', band: b as never, speed: sp as never, bytes: 30_000_000 })
  if (scenario !== 'explorer-missing' && scenario !== 'explorer-download-held') for (const f of files) installed.add(f.id)
  let gamesReady = scenario !== 'explorer-games-pending'
  // UX-2 D: Your games stay "being indexed" until the page calls window.__explorerGamesReady() (the test's step), not on a
  // 400 ms timer: under load the note came and went before the test began to wait for it, and the wait ran out the test's
  // 30 s. The gate logs of 30 Nov-9 Dec name only the test (ruling 5's), not the step; this is the one wait in it for something
  // that can appear and go again (the board and the band picker stay), and a 1.5 s pause before it reproduces the 30 s timeout
  let pendingEmit: Emit | null = null
  ;(globalThis as unknown as { __explorerGamesReady?: () => void }).__explorerGamesReady = () => {
    if (gamesReady) return
    gamesReady = true
    pendingEmit?.('explorer_games_ready', { seconds: 0.4 })
  }
  // CHECK-1 E: the download in flight, reported by explorer_status as the sidecar does (rpc_explorer_status's "job"); a status
  // read after the progress event (the panel reads it when explorer_download answers) no longer clears the bar
  let job: { ids: string[]; done: number; total: number } | null = null
  const status = (p: Record<string, unknown>) => ({
    files: files.map((f) => ({ ...f, installed: installed.has(f.id) })),
    release: 'explorer-v1', sources: {}, placement: placement((p.speed as string) ?? null, (p.band as number) ?? null),
    job: job ? { ...job } : null, last: null, gamesReady,
  })
  return {
    explorer_status: (p: Record<string, unknown>) => status(p),
    explorer_lookup: (p: Record<string, unknown>, emit: Emit) => {
      const fen = String(p.fen)
      const source = String(p.source)
      if (source === 'games') {
        if (!gamesReady) {
          pendingEmit = emit
          return { source, rows: [], total: 0, white: 0, draws: 0, black: 0, pending: true }
        }
        const rows = fen === A1 ? A1_GAMES : madeUp(fen, 24)
        return { source, ...totals(rows), asWhite: fen === A1 ? 34 : Math.ceil(totals(rows).total / 2) }
      }
      const pl = source === 'level' ? placement((p.speed as string) ?? null, (p.band as number) ?? null) : null
      const want = source === 'elite' ? ['elite'] : pl!.files
      const missing = want.filter((id) => !installed.has(id))
      if (missing.length) return { source, rows: [], total: 0, white: 0, draws: 0, black: 0, missing, ...(pl ? { placement: pl } : {}) }
      const rows = source === 'elite' ? (fen === A1 ? A1_ELITE : madeUp(fen, 300000)) : fen === A1 ? A1_LEVEL : madeUp(fen, 40000)
      return { source, ...totals(rows), ...(pl ? { placement: pl } : {}) }
    },
    explorer_download: (p: Record<string, unknown>, emit: Emit) => {
      const ids = (p.ids as string[]).filter((id) => !installed.has(id))
      const total = ids.length * 1_000_000
      if (ids.length) job = { ids, done: 0, total }
      setTimeout(() => {
        if (job) job = { ids, done: total / 2, total }
        emit('explorer_progress', { ids, done: total / 2, total })
      }, 50)
      if (scenario !== 'explorer-download-held')
        setTimeout(() => {
          for (const id of ids) installed.add(id)
          job = null
          emit('explorer_done', { ids })
        }, 150)
      return { started: ids.length > 0, total }
    },
    explorer_cancel: () => ({ ok: true }),
  }
}

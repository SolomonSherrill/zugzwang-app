/**
 * COACH-3 D/E: Spar's coach and Play's Humanlike opponent in the browser harness, in memory: spar_setup (the user's
 * Chess.com blitz 1034, the coach starting at ≈1200), spar_games, spar_new_game over the harness's scripted engine
 * (fakePlay.ts), and each game's end with its Spar part (C3Over's sample: three moments, two caught). The URL's ?spar=
 * picks the start:
 *   none (default: no Spar games yet), games (four games played), report (the main game's report marks what the coach
 *   set up), lost (the coach's end without moments: none set up)
 * Who plays follows the humanlike model's harness state (maiaHarness.ts): Maia when a model plays, else Stockfish with
 * the reason (a refused or failed first download's own). Sample data for screenshots only; nothing here is measured.
 */
import { playHandlers } from './fakePlay'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

const LEVEL = {
  lichess: 1447, shown: 1034, approx: false, source: 'chesscom', speed: 'blitz', platformSpeed: 'blitz',
  sentence: 'your Chess.com blitz is 1034',
}
const plan = (shown: number, label: number, games: number) => ({ target: label - 400, label, shown, delta: 0, since: games, games, lastMove: 0 })
const FOCUS = [
  { key: 'threat:hangingPiece', title: 'Hanging pieces against you', name: 'Hanging piece', kind: 'threat' },
  { key: 'threat:fork', title: 'Knight forks against you', name: 'Fork', kind: 'threat' },
  { key: 'chance:hangingPiece', title: 'Loose pieces you could have won', name: 'Hanging piece', kind: 'chance' },
]
const GAMES = [
  { gameId: 9101, playedAt: '2026-11-30 19:12:00', result: '1-0', playerColor: 'white', score: 1, shown: 1200, label: 1900, option: 'stronger', engine: 'maia', aim: 'all', speed: 'blitz', moments: 3, caught: 2 },
  { gameId: 9102, playedAt: '2026-11-29 21:40:00', result: '1-0', playerColor: 'black', score: 0, shown: 1200, label: 1900, option: 'stronger', engine: 'maia', aim: 'threat:fork', speed: 'blitz', moments: 2, caught: 0 },
  { gameId: 9103, playedAt: '2026-11-28 18:05:00', result: '1/2-1/2', playerColor: 'white', score: 0.5, shown: 1200, label: 1900, option: 'stronger', engine: 'maia', aim: 'all', speed: 'blitz', moments: 4, caught: 3 },
  { gameId: 9104, playedAt: '2026-11-26 20:30:00', result: '0-1', playerColor: 'white', score: 0, shown: 1100, label: 1800, option: 'equal', engine: 'stockfish', aim: 'all', speed: 'rapid', moments: 1, caught: 1 },
]
const moment = (ply: number, n: number, what: string, outcome: 'caught' | 'missed', practice: boolean) => ({
  ply, move: 'g8f6', san: 'Nf6', item: 'threat:hangingPiece', theme: 'hangingPiece', name: 'Hanging piece',
  label: `${n}... Nf6`, moveNumber: n, what, outcome, practice,
})
export const SPAR_MOMENTS = [
  moment(31, 16, 'a loose knight on g5', 'caught', false),
  moment(45, 23, 'a mate-in-one threat', 'missed', true),
  moment(57, 29, 'a loose rook on e1', 'caught', false),
]

export function sparHandlers(mode: string | null, gameId: number, base: Record<string, Handler>): Record<string, Handler> {
  const m = mode ?? 'none'
  // UX-2 B playgames: a Play scenario's own handlers (?state=engine-mates, engine-stops, old-sidecar) win over the plain scripted game,
  // which had silently replaced them since COACH-3
  const PLAY = ['new_game', 'user_move', 'resign', 'draw', 'flag', 'abandon', 'get_state']
  const play = { ...playHandlers({ gameId }), ...Object.fromEntries(Object.entries(base).filter(([k]) => PLAY.includes(k))) }
  let active: { opponent: 'coach' | 'humanlike'; option: string; label: number; shown: number | null } | null = null
  const sparEnd = () => {
    if (!active) return undefined
    const who = active.opponent === 'coach' ? 'The coach' : 'Humanlike'
    const out: Record<string, unknown> = {
      opponent: active.opponent,
      strengthLine: active.option === 'rating' ? `${who} plays at Maia's ${active.label} setting.` : `${who} stays ≈${active.shown}: it moves after a few games.`,
      next: { shown: active.shown, label: active.label },
    }
    if (active.opponent === 'coach') {
      const ms = m === 'lost' ? [] : SPAR_MOMENTS
      out.summary = `The coach set up ${ms.length} ${ms.length === 1 ? 'moment' : 'moments'}. You caught ${ms.filter((x) => x.outcome === 'caught').length}.`
      out.moments = ms
      // FIX-1 C1: its own blunders, apart (sample)
      out.blunders = m === 'lost' ? null : 'The coach blundered 2 times. You took 1.'
      out.blunderMoves = m === 'lost' ? [] : [{ ply: 21, san: 'Bxf2+', label: '11... Bxf2+', took: true }, { ply: 33, san: 'Qe5', label: '17... Qe5', took: false }]
    }
    return out
  }
  // every end the scripted game reports carries the Spar part while a Spar or Humanlike game runs
  const withEnd = <T,>(r: T): T => {
    const e = (r as { end?: Record<string, unknown> | null })?.end
    if (e && active) e.spar = sparEnd()
    return r
  }
  const wrapEmit = (emit: Emit): Emit => (event, data) => emit(event, event === 'engine_move' ? withEnd(data) : data)
  const who = async (fallback: unknown) => {
    const st = (await base.maia_status?.({}, () => {})) as { enabled: boolean; available?: boolean; plays?: string | null; reason?: string | null } | undefined
    if (st?.enabled && st.available && st.plays) return { engine: 'maia', model: st.plays, reason: null }
    const reason = !st?.enabled
      ? 'The humanlike model is off in this build.'
      : !st.available
        ? (st.reason ?? 'The humanlike model cannot run on this computer.')
        : typeof fallback === 'string' && fallback
          ? fallback
          : 'The humanlike model is not downloaded.'
    return { engine: 'stockfish', model: null, reason }
  }
  return {
    ...play,
    new_game: (p, emit) => {
      active = null
      return play.new_game(p, wrapEmit(emit))
    },
    user_move: (p, emit) => withEnd(play.user_move(p, wrapEmit(emit))),
    resign: (p, emit) => withEnd(play.resign(p, emit)),
    flag: (p, emit) => withEnd(play.flag(p, emit)),
    abandon: (p, emit) => withEnd(play.abandon(p, emit)),
    draw: (p, emit) =>
      active ? { end: null, declined: active.opponent === 'coach' ? 'The coach declined the draw.' : 'Humanlike declined the draw.' } : play.draw(p, emit),
    spar_setup: async (p) => ({
      level: LEVEL,
      plans: p.opponent === 'humanlike'
        ? { stronger: plan(1200, 1900, 0), equal: plan(1100, 1800, 0) }
        : { stronger: plan(1200, 1900, m === 'games' ? 4 : 0), equal: plan(1100, 1800, m === 'games' ? 4 : 0) },
      engine: await who(null),   // as the sidecar's maia_choice.choose(): Stockfish and why when the model cannot play
      focus: p.opponent === 'coach' ? FOCUS : [],
      games: m === 'games' && p.opponent === 'coach' ? GAMES : [],
    }),
    spar_games: (p) => ({ games: m === 'games' && p.opponent === 'coach' ? GAMES : [] }),
    spar_new_game: async (p, emit) => {
      const color = p.color === 'random' ? 'black' : String(p.color)
      const opponent = p.opponent === 'humanlike' ? 'humanlike' : 'coach'
      const option = String(p.option ?? 'stronger')
      const label = option === 'rating' ? Math.round(Number(p.rating) / 100) * 100 : option === 'equal' ? 1800 : 1900
      const shown = option === 'rating' ? null : option === 'equal' ? 1100 : 1200
      const engine = await who(p.fallback_reason)
      const res = play.new_game({ color, time_control: p.time_control }, wrapEmit(emit)) as { fen: string; engineToMove: boolean }
      active = { opponent, option, label, shown }
      const name = opponent === 'coach' ? 'Coach' : 'Humanlike'
      return {
        ...res,
        color,
        opponent: { strip: option === 'rating' ? `${name} · Maia ${label}` : `${name} ≈${shown}`, shown, label, target: label - 400, ...engine },
        you: LEVEL,
        aims: opponent === 'coach' ? (p.aim && p.aim !== 'all' ? [p.aim] : FOCUS.map((f) => f.key)) : [],
      }
    },
    ...(m === 'report' && base.game_report
      ? {
          game_report: async (p: Record<string, unknown>, emit: Emit) => {
            const r = (await base.game_report(p, emit)) as Record<string, unknown> & { patterns?: { items: { ply: number }[] } | null }
            if (p.game_id !== gameId || !r) return r
            const plies = (r.patterns?.items ?? []).map((x) => x.ply)
            const ms = SPAR_MOMENTS.slice(0, 2).map((x, i) => ({ ...x, replyPly: plies[i] ?? x.ply + 1 }))
            return { ...r, spar: { summary: 'The coach set up 2 moments. You caught 1.', moments: ms } }
          },
        }
      : {}),
  }
}

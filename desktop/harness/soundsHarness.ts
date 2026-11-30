/**
 * FIX-B11 D (owner, 2026-11-30: "right" only on the last correct move): a puzzle with three moves of the user's and a
 * trainer line, for the sound log (sound/rightSound.browser.test.ts). Sample data built here, nothing measured.
 *
 *   ?state=sounds   Puzzles: 1. e4 (set-up) d5 2. exd5 Qxd5 3. Nc3 Qa5, the user Black (d5 a move, Qxd5 a capture,
 *                   Qa5 solves it); the trainer's "Sound drill" family, one line 1. e4 e5 2. Nf3 Nc6 3. Bc4 (as White,
 *                   "This line only": Bc4 finishes it), whose book has e4 at the start and no reply after it.
 */
import { fixtureKey, type Fixtures } from './fakeSidecar'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
export const SOUND_PUZZLE = {
  id: 'sound3', fen: START, movesUci: ['e2e4', 'd7d5', 'e4d5', 'd8d5', 'b1c3', 'd5a5'], rating: 1500, ratingDeviation: 80,
  themes: 'opening short', finalMates: [],
}
export const SOUND_FAMILY = 'Sound drill'
export const SOUND_LINE = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4']

export function soundsHandlers(fx: Fixtures, scenario: string | undefined): Record<string, Handler> {
  if (scenario !== 'sounds') return {}
  const fixture = (method: string, p: Record<string, unknown>) => {
    const key = fixtureKey(method, p)
    if (!(key in fx.responses)) throw new Error(`harness: no fixture for ${key}`)
    return fx.responses[key]
  }
  const lobby = fixture('trainer_lobby', {}) as { families: Record<string, unknown>[] }
  const base = (lobby.families[0] ?? {}) as Record<string, unknown>
  const summary = {
    ...base, name: SOUND_FAMILY, ecoLo: 'C50', ecoHi: 'C50', firstMove: 'e4', popularity: 1, lineCount: 1, available: true,
    sampleMoves: '1. e4 e5 2. Nf3 Nc6 3. Bc4', sharedMoves: '1. e4 e5 2. Nf3 Nc6 3. Bc4', drilled: 0, mastered: 0,
  }
  const record = { attempts: 0, completions: 0, distinctLines: 0, bestAccuracy: null, mastered: false }
  const progress = { distinctLines: 0, bestAccuracy: null, mastered: false, byColor: { white: record, black: record } }
  const family = {
    label: SOUND_FAMILY, mastered: 0, drilled: 0,
    lines: [{ eco: 'C50', name: `${SOUND_FAMILY}: the Italian`, fen: START, pgn: summary.sampleMoves, uci: SOUND_LINE,
      coverage: { white: true, black: true }, progress }],
  }
  let served = 0
  return {
    trainer_lobby: () => ({ ...lobby, families: [summary, ...lobby.families] }),
    trainer_family: (p) => (p.name === SOUND_FAMILY ? family : fixture('trainer_family', p)),
    // the book: e4 from the start, nothing after it (a book run then ends on the user's move)
    book_moves: (p) => ({ accepted: String(p.fen).split(' ')[0] === START.split(' ')[0] ? ['e2e4'] : [] }),
    book_reply: () => ({ uci: null }),
    trainer_complete: () => ({ progress }),
    trainer_attempt: () => ({}),
    next_puzzles: () => {
      const pz = served ? [] : [SOUND_PUZZLE]
      served = 1
      return { puzzles: pz }
    },
    rate_puzzle: (p) => ({ before: 1500, rating: p.outcome ? 1508 : 1492, rd: 80 }),
  }
}

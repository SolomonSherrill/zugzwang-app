import { describe, expect, it } from 'vitest'
import {
  runFromPly,
  clocksAt, formatEval, lineTokens, materialBalance, moveLabel, moveRows, notableDots, numberedLine,
  phaseBands, players, swingWords, toWhite, evalAfter, patternKey, patternsByPly,
} from './reviewModel'
import type { GameDetail, MoveAnalysisInfo, ReportPattern } from '../api'

const ma = (ply: number, cls: string, after: number | null, mate: number | null = null): MoveAnalysisInfo => ({
  ply, playedUci: '', bestUci: null, pvUci: '', scoreBeforeCp: null, scoreBeforeMate: null,
  scoreAfterCp: after, scoreAfterMate: mate, classification: cls, isBook: false, lines: [],
})

function game(over: Partial<GameDetail> = {}): GameDetail {
  const plies = ['e4', 'e5', 'Qh5', 'Nc6', 'Bc4'].map((san) => ({ san, uci: '', fen: '8/8/8/8/8/8/8/8 w - - 0 1', check: false, opening: null }))
  return {
    id: 1, playedAt: '2026-11-19T23:07:57+00:00', playerColor: 'black', skillLevel: 0, ladderVersion: null,
    result: '1-0', termination: 'checkmate', moveCount: 3, openingEco: null, openingName: null,
    source: 'chesscom', externalId: null, speed: 'blitz', rated: false, whiteElo: 999, blackElo: 1034,
    startFen: 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', plies, white: 'Opp', black: 'Me',
    runs: [{ id: 1, depth: 14, engine: 'Stockfish', completedAt: '2026-11-19T23:10:00+00:00', standard: true }],
    analysis: { runId: 1, depth: 14, whiteAccuracy: 80, blackAccuracy: 90, summary: {},
      moves: [ma(0, 'book', 30), ma(1, 'mistake', 120), ma(2, 'great', -50), ma(3, 'inaccuracy', 20), ma(4, 'blunder', null, 2)] },
    ...over,
  }
}

describe('evals from White\'s side (ruling 4)', () => {
  it('turns a mover-POV score to White\'s side', () => {
    expect(toWhite(0, 30, null)).toEqual({ cp: 30, mate: null })
    expect(toWhite(1, 30, null)).toEqual({ cp: -30, mate: null })
    expect(toWhite(1, null, 3)).toEqual({ cp: null, mate: -3 })
    expect(evalAfter(ma(67, 'blunder', 420))).toEqual({ cp: -420, mate: null })
  })
  it('formats as the mockups: sign, one decimal, minus sign, mates', () => {
    expect(formatEval({ cp: -420, mate: null })).toBe('\u22124.2')
    expect(formatEval({ cp: 31, mate: null })).toBe('+0.3')
    expect(formatEval({ cp: 4, mate: null })).toBe('0.0')
    expect(formatEval({ cp: null, mate: 3 })).toBe('#3')
    expect(formatEval({ cp: null, mate: -2 })).toBe('#\u22122')
    expect(formatEval({ cp: null, mate: 0 })).toBe('#')
    expect(formatEval({ cp: null, mate: null })).toBe('')
  })
})

describe('move numbering', () => {
  it('labels plies as the mockups', () => {
    expect(moveLabel(66, 'b5')).toBe('34. b5')
    expect(moveLabel(67, 'axb5')).toBe('34… axb5')
  })
  it('numbers a line from either side', () => {
    expect(numberedLine(67, ['Qa1+', 'Kh2', 'Qe5+'])).toBe('34… Qa1+ 35. Kh2 Qe5+')
    expect(numberedLine(66, ['b5', 'axb5'])).toBe('34. b5 axb5')
    expect(lineTokens(67, ['Qa1+', 'Kh2'])).toEqual([{ num: '34…' }, { san: 'Qa1+' }, { num: '35.' }, { san: 'Kh2' }])
  })
})

describe('the move table', () => {
  it('pairs White and Black with icons and evals from White\'s side', () => {
    const rows = moveRows(game())
    expect(rows.map((r) => r.number)).toEqual([1, 2, 3])
    expect(rows[0].white).toMatchObject({ san: 'e4', cls: 'book', eval: '+0.3' })
    expect(rows[0].black).toMatchObject({ san: 'e5', cls: 'mistake', eval: '\u22121.2' })
    expect(rows[2].white).toMatchObject({ san: 'Bc4', cls: 'blunder', eval: '#2' })
    expect(rows[2].black).toBeNull()
  })
  it('leaves icons and evals out of an unanalysed game', () => {
    const rows = moveRows(game({ analysis: null }))
    expect(rows[0].white).toMatchObject({ cls: null, eval: '' })
  })
})

describe('charts', () => {
  it('counts material from White\'s side', () => {
    expect(materialBalance('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1')).toBe(0)
    expect(materialBalance('4k3/8/8/8/8/8/8/3QK3 w - - 0 1')).toBe(9)
    expect(materialBalance('3qk3/8/8/8/8/8/8/R3K3 w - - 0 1')).toBe(-4)
  })
  it('dots only brilliant, great, miss, mistake and blunder (ruling 5), after the move', () => {
    expect(notableDots(game()).map((d) => [d.ply, d.position, d.cls])).toEqual([
      [1, 2, 'mistake'], [2, 3, 'great'], [4, 5, 'blunder'],
    ])
  })
  it('bands the phases from the game\'s own division', () => {
    expect(phaseBands(25, 46, 91)).toEqual([
      { phase: 'Opening', from: 0, to: 25 },
      { phase: 'Middlegame', from: 25, to: 46 },
      { phase: 'Endgame', from: 46, to: 90 },
    ])
    expect(phaseBands(null, null, 8)).toEqual([{ phase: 'Opening', from: 0, to: 7 }])
    expect(phaseBands(null, 30, 61).map((b) => b.phase)).toEqual(['Opening', 'Endgame'])
  })
})

describe('moments', () => {
  it('say the swing in the reader\'s words', () => {
    expect(swingWords({ bandBefore: 'balanced', bandAfter: 'winning' })).toBe('Level to winning')
    expect(swingWords({ bandBefore: 'winning', bandAfter: 'balanced' })).toBe('Winning to level')
    expect(swingWords({ bandBefore: 'losing', bandAfter: 'losing' })).toBe('Losing')
  })
})

describe('strips', () => {
  it('read each side\'s last clock at a position, the base before a side has moved', () => {
    const clocks = [180.8, 181.2, 170.0, 150.5]
    expect(clocksAt(clocks, 180, 0)).toEqual({ white: 180, black: 180 })
    expect(clocksAt(clocks, 180, 1)).toEqual({ white: 180.8, black: 180 })
    expect(clocksAt(clocks, 180, 4)).toEqual({ white: 170.0, black: 150.5 })
    expect(clocksAt([], null, 3)).toEqual({ white: null, black: null })
  })
  it('name players "Name (rating)", the rating only when stored (ruling 6)', () => {
    const p = players(game())
    expect(p.white).toEqual({ name: 'Opp', rating: 999, you: false })
    expect(p.black).toEqual({ name: 'Me', rating: 1034, you: true })
    expect(players(game({ whiteElo: null })).white.rating).toBeNull()
  })
  it('show the engine\'s level in a local game', () => {
    const p = players(game({ source: 'local', skillLevel: 10, playerColor: 'white' }))
    expect(p.black).toEqual({ name: 'Stockfish', rating: 'Level 10', you: false })
  })
  it('name Humanlike and the coach as the PGN does, with no level (COACH-3)', () => {
    expect(players(game({ source: 'local', skillLevel: 10, playerColor: 'white', black: 'Humanlike', blackElo: null })).black).toEqual({
      name: 'Humanlike', rating: null, you: false,
    })
    expect(players(game({ source: 'coach', skillLevel: 10, playerColor: 'white', black: 'Coach', blackElo: null })).black).toEqual({
      name: 'Coach', rating: null, you: false,
    })
  })
})

describe('the report\'s patterns at one ply (FIX-B7, ruling HF1)', () => {
  // the case BETA.md "FIX-B7" names: one move (15. Qd2) missed a chance (cxb4 took a loose piece) and caught a threat (Nxd3)
  const pat = (ply: number, kind: 'chance' | 'threat', outcome: 'caught' | 'missed', theme = 'hangingPiece'): ReportPattern => ({
    ply, kind, outcome, theme, name: 'Loose piece', focus: true, sentence: `${kind} ${outcome}`, history: null, move: '15. Qd2',
  })
  const both = [pat(28, 'chance', 'missed'), pat(28, 'threat', 'caught'), pat(40, 'threat', 'missed', 'fork')]

  it('keys both items of a ply apart, and every item of the list', () => {
    const keys = both.map(patternKey)
    expect(keys).toEqual(['28:chance', '28:threat', '40:threat'])
    expect(new Set(keys).size).toBe(both.length)
  })

  it('gives a key moment the missed item where a move has both, whichever comes first', () => {
    expect(patternsByPly(both).get(28)?.outcome).toBe('missed')
    expect(patternsByPly(both).get(28)?.kind).toBe('chance')
    const caughtFirst = [pat(28, 'threat', 'caught'), pat(28, 'chance', 'missed')]
    expect(patternsByPly(caughtFirst).get(28)?.kind).toBe('chance')
  })

  it('keeps the only item of a ply, caught or missed', () => {
    const m = patternsByPly([pat(10, 'threat', 'caught'), pat(40, 'threat', 'missed', 'fork')])
    expect(m.get(10)?.outcome).toBe('caught')
    expect(m.get(40)?.theme).toBe('fork')
    expect(m.size).toBe(2)
  })
})

describe("Review's running state from analysis_ply (FIX-B8 B, ruling CB1)", () => {
  it("takes the event's own depth first: Review opened mid-run at depth 24 reads 24", () => {
    expect(runFromPly({ ply: 9, total: 80, depth: 24 }, null)).toEqual({ state: 'running', done: 10, total: 80, depth: 24 })
    expect(runFromPly({ ply: 9, total: 80, depth: 24 }, { depth: 14 }).depth).toBe(24)
    // BOARD-2 E1: a brilliant ply sent again with M1's proof after the last ply does not take the count back
    expect(runFromPly({ ply: 32, total: 80 }, { depth: 14, done: 80, total: 80 }).done).toBe(80)
  })
  it('falls back to the depth Review knew, then 14', () => {
    expect(runFromPly({ ply: 0, total: 80, depth: null }, { depth: 18 }).depth).toBe(18)
    expect(runFromPly({ ply: 0, total: 80 }, null).depth).toBe(14)
  })
})

import { storedEvalAt as _storedEvalAt } from './reviewModel'
describe('the eval bar reads the depth-14 after-score of the move that reached the position (BOARD-1 B7)', () => {
  const ma = (ply: number, after: number | null, before: number | null = null) =>
    ({ ply, playedUci: '', bestUci: null, pvUci: '', scoreBeforeCp: before, scoreBeforeMate: null, scoreAfterCp: after, scoreAfterMate: null, classification: 'good', isBook: false, lines: [] }) as never
  it("from White's side, after Black's move too", () => {
    const by = new Map([[0, ma(0, 30, 20)], [1, ma(1, -50)]])
    expect(_storedEvalAt(by, 0)).toEqual({ cp: 20, mate: null })
    expect(_storedEvalAt(by, 1)).toEqual({ cp: 30, mate: null })
    expect(_storedEvalAt(by, 2)).toEqual({ cp: 50, mate: null })
    expect(_storedEvalAt(by, 3)).toBeNull()
  })
})

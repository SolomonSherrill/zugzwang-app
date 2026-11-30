import { describe, expect, it } from 'vitest'
import {
  familyMovesText, finishesLine,
  ACCEPT_DEFAULT, ACCEPT_OPTIONS, ACCEPT_THRESHOLD, REPLIES_OPTIONS, fullMoves, lineTail, movesText,
  plyLabel, progressWord, shortName, summaryLine,
} from './trainerModel'

const rec = (attempts: number, completions: number, distinctLines: number, mastered = false) => ({
  attempts, completions, distinctLines, bestAccuracy: null, mastered,
})

describe('trainer words and options', () => {
  it('offers ruling 9\'s three Accept options, Popular moves by default, no Strict', () => {
    expect(ACCEPT_OPTIONS.map((o) => o.label)).toEqual(['This line only', 'Popular moves', 'Any book move'])
    expect(ACCEPT_DEFAULT).toBe('popular')
    expect(ACCEPT_THRESHOLD).toEqual({ popular: 0.1, any: 0.02 })
  })
  it('maps Replies to the book reply modes (ruling 21)', () => {
    expect(REPLIES_OPTIONS.map((o) => [o.label, o.value])).toEqual([
      ['Popular', 'varied'], ['Any book move', 'random'], ['Main line', 'pinned'],
    ])
  })
  it('words the record and claims nothing more (ruling 18)', () => {
    expect(progressWord(null).word).toBe('Not tried')
    expect(progressWord(rec(0, 0, 0)).word).toBe('Not tried')
    expect(progressWord(rec(2, 0, 0)).word).toBe('Tried')
    expect(progressWord(rec(3, 1, 1))).toEqual({ word: 'Finished', detail: null })
    expect(progressWord(rec(5, 4, 2))).toEqual({ word: 'Finished', detail: '2 ends' })
    expect(progressWord(rec(5, 4, 3, true))).toEqual({ word: 'Mastered', detail: '3 ends' })
    for (const r of [null, rec(1, 0, 0), rec(5, 4, 3, true)]) {
      expect(JSON.stringify(progressWord(r))).not.toMatch(/learn|due/i)
    }
  })
  it('folds the options into one line', () => {
    expect(summaryLine('black', 'varied', 'line', true)).toBe('As Black, this line only, from move 1')
    expect(summaryLine('white', 'pinned', 'popular', false)).toBe('As White, main-line replies, popular moves, from the line start')
  })
  it('names lines without the family', () => {
    expect(shortName('Scandinavian Defense', 'Scandinavian Defense: Valencian Variation')).toBe('Valencian Variation')
    expect(shortName('Scandinavian Defense', 'Scandinavian Defense')).toBe('Main line')
  })
  it('writes moves in SAN, numbered', () => {
    const uci = ['e2e4', 'd7d5', 'e4d5', 'd8d5', 'b1c3', 'd5d8']
    expect(movesText(uci)).toBe('1. e4 d5 2. exd5 Qxd5 3. Nc3 Qd8')
    expect(lineTail(uci)).toBe('3. Nc3 Qd8')
    expect(fullMoves(uci.length)).toBe(3)
    expect(fullMoves(7)).toBe(4)
    expect(plyLabel(4, false, 'Nf6')).toBe('4… Nf6')
  })
})

describe('families list moves (UI-BUILD-3 B2)', () => {
  it('shows the shared moves, not the top line', () => {
    expect(familyMovesText({ sharedMoves: '1. e4 e5 2. Nf3 Nc6 3. Bc4' })).toBe('1. e4 e5 2. Nf3 Nc6 3. Bc4')
    expect(familyMovesText({ sharedMoves: '1. e4 c5' })).toBe('1. e4 c5')
  })
  it('says so when the lines share no first move', () => {
    expect(familyMovesText({ sharedMoves: '' })).toBe('Several move orders')
    expect(familyMovesText({})).toBe('Several move orders')
  })
})

describe('movesText from a line start (FIX-B7)', () => {
  // the run's moves from the line's own position: a promotion there is illegal from the standard start
  const PROMO_FEN = 'r1bqkb1r/pP1npppp/5n2/8/8/8/PPPP1PPP/RNBQKBNR w KQkq - 1 5'
  it('numbers the moves from the given position, a promotion included', () => {
    expect(movesText(['b7a8n'], PROMO_FEN)).toBe('5. bxa8=N')
  })
  it('throws from the standard start, which is why the run passes its first position', () => {
    expect(() => movesText(['b7a8n'])).toThrow()
  })
})

describe('the "right" sound finishes a line (FIX-B11 D)', () => {
  it('"This line only": the user\'s last move of the line, whether the line ends on it or on the reply', () => {
    // 1. e4 e5 2. Nf3 Nc6 3. Bc4 as White: e4 (0), Nf3 (2), Bc4 (4) the last
    expect([0, 2, 4].map((i) => finishesLine(true, 'line', 5, i))).toEqual([false, false, true])
    // as Black in a 5-ply line: e5 (1) no, Nc6 (3) yes (only White's Bc4 is left)
    expect([1, 3].map((i) => finishesLine(true, 'line', 5, i))).toEqual([false, true])
    // the book takes over after the line: not known at the move
    expect(finishesLine(true, 'popular', 5, 4)).toBe(false)
    expect(finishesLine(false, 'popular', 0, 0)).toBe(false)
  })
})

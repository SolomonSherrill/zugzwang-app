import { describe, expect, it } from 'vitest'
import type { ExploreOpening } from '../api'
import {
  coverText, dueText, exploreShown, exploreSort, gamesText, gapLine, gapSub, initialTab, levelScore, matches, moreText,
  passesThrough, stateText, yourScore,
} from './repertoireModel'

const P = { lines: 19, learned: 0, learning: 1, due: 0, covered: 0, coveredLearning: 0.053 }
const card = (o = {}) => ({ progress: P, nextDue: '2026-12-03', ...o })

function op(name: string, side: 'white' | 'black', o: Partial<ExploreOpening> = {}): ExploreOpening {
  return {
    name, ecoLo: 'C60', ecoHi: 'C99', firstMove: 'e4', popularity: 1, available: true, side, uci: ['e2e4'], moves: '1. e4',
    lines: 5, level: null, you: { white: { games: 0, wins: 0, draws: 0 }, black: { games: 0, wins: 0, draws: 0 } },
    saved: { white: false, black: false }, ...o,
  }
}

describe('OPEN-6 C: Your repertoire', () => {
  it('opens on Your repertoire once one is saved, on Explore while it is empty', () => {
    expect(initialTab({ saved: { white: [], black: [] } })).toBe('explore')
    expect(initialTab(null)).toBe('explore')
    expect(initialTab({ saved: { white: [card() as never], black: [] } })).toBe('repertoire')
  })
  it('writes coverage and what is learning and due', () => {
    expect(coverText(card())).toBe('0% covered · 0 of 19 lines learned')
    expect(stateText(card(), '2026-12-01')).toEqual({ learning: '1 learning', due: 'due 3 Dec' })
    expect(stateText(card({ progress: { ...P, learning: 3, due: 3 } }), '2026-12-01')).toEqual({ learning: '3 learning', due: '3 due' })
  })
  it('lists the lines due today by opening', () => {
    expect(dueText({ count: 3, lines: [
      { family: "Queen's Gambit Declined", name: "Queen's Gambit Declined: Austrian Defense", eco: 'D06', color: 'white' },
      { family: "Queen's Gambit Declined", name: "Queen's Gambit Declined: Normal Defense", eco: 'D30', color: 'white' },
      { family: "Queen's Gambit Declined", name: "Queen's Gambit Declined: Three Knights Variation", eco: 'D35', color: 'white' },
    ] })).toBe("lines: Queen's Gambit Declined (Austrian Defense, Normal Defense, Three Knights Variation)")
  })
  it('writes a gap row, the Black hint and the one line of more', () => {
    expect(gapSub({ uci: ['e2e4', 'd7d5'], move: '1…d5', after: 'after 1.e4', opening: 'Scandinavian Defense', games: 207, replies: [] }))
      .toBe('after 1.e4 · 207 of your games')
    expect(gapSub({ uci: ['e2e4'], move: '1.e4', after: null, opening: null, games: 1109, replies: [
      { uci: 'e7e5', move: '1…e5', games: 650 }, { uci: 'c7c5', move: '1…c5', games: 215 }] }))
      .toBe('1,109 of your games · you usually reply 1…e5 (650) or 1…c5 (215)')
    expect(moreText([{ uci: [], move: '1…d6', after: 'after 1.e4', opening: null, games: 81, replies: [] }]))
      .toBe('1 more: 1…d6 after 1.e4 (81 games)')
    expect(moreText([])).toBeNull()
  })
  it("gives Find one the gap's position as one line of moves", () => {
    expect(gapLine({ move: '1…c6', after: 'after 1.e4' })).toBe('1.e4 c6')
    expect(gapLine({ move: '2…Nf6', after: 'after 1.e4 e5 2.Nf3' })).toBe('1.e4 e5 2.Nf3 Nf6')
    expect(gapLine({ move: '2.Nf3', after: 'after 1.e4 e5' })).toBe('1.e4 e5 2.Nf3')
    expect(gapLine({ move: '1.e4', after: null })).toBe('1.e4')
  })
})

describe('OPEN-6 C: Explore', () => {
  const caro = op('Caro-Kann Defense', 'black', { uci: ['e2e4', 'c7c6'], moves: '1. e4 c6', popularity: 50,
    level: { games: 100000, white: 45000, draws: 10000 }, you: { white: { games: 40, wins: 20, draws: 10 }, black: { games: 12, wins: 9, draws: 0 } } })
  const french = op('French Defense', 'black', { uci: ['e2e4', 'e7e6'], moves: '1. e4 e6', ecoLo: 'C00', ecoHi: 'C19', popularity: 80,
    level: { games: 100000, white: 47000, draws: 8000 }, you: { white: { games: 0, wins: 0, draws: 0 }, black: { games: 31, wins: 10, draws: 2 } } })
  const ruy = op('Ruy Lopez', 'white', { uci: ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5'], moves: '1. e4 e5 2. Nf3 Nc6 3. Bb5', popularity: 90 })
  const qpg = op("Queen's Pawn Game", 'white', { uci: ['d2d4'], moves: '1. d4', firstMove: 'd4', ecoLo: 'A40', ecoHi: 'D05', popularity: 99 })
  const all = [caro, french, ruy, qpg, op('Thin', 'black', { available: false })]

  it("scores the colour played: wins plus half the draws, at your level and yours from 30 games", () => {
    expect(levelScore(caro, 'white')).toBeCloseTo(0.5)
    expect(levelScore(caro, 'black')).toBeCloseTo(0.5)
    expect(levelScore(french, 'black')).toBeCloseTo(1 - 0.51)
    expect(levelScore(ruy, 'white')).toBeNull()                                   // Your level not downloaded
    expect(yourScore(caro, 'white', 30)).toBeCloseTo(0.625)
    expect(yourScore(caro, 'black', 30)).toBeNull()                               // 12 games: under 30
    expect(gamesText(2350501)).toBe('2.35M games')
    expect(gamesText(417321)).toBe('417k games')
  })
  it("shows the colour's own openings, or with Find one those passing through the position", () => {
    expect(exploreShown(all, { color: 'black', first: 'all', query: '' }).map((o) => o.name)).toEqual(['Caro-Kann Defense', 'French Defense'])
    expect(exploreShown(all, { color: 'white', first: 'd4', query: '' }).map((o) => o.name)).toEqual(["Queen's Pawn Game"])
    // Find one after 1.e4 c6 as White: the Caro-Kann, learned as White
    expect(exploreShown(all, { color: 'white', first: 'all', query: '', at: ['e2e4', 'c7c6'] }).map((o) => o.name)).toEqual(['Caro-Kann Defense'])
    expect(passesThrough(ruy, ['e2e4'])).toBe(true)
    expect(passesThrough(qpg, ['e2e4'])).toBe(false)
  })
  it('searches the name, the ECO code and the moves', () => {
    expect(matches(french, 'fren')).toBe(true)
    expect(matches(french, 'c01')).toBe(true)
    expect(matches(french, 'b10')).toBe(false)
    expect(matches(ruy, '1. e4 e5 2. Nf3')).toBe(true)
    expect(matches(ruy, 'e4 e5 nf3 nc6 bb5')).toBe(true)
  })
  it('sorts by most played, best score, your results (under 30 games last) and name', () => {
    const b = [caro, french]
    expect(exploreSort(b, 'played', 'black', 30).map((o) => o.name)).toEqual(['French Defense', 'Caro-Kann Defense'])
    expect(exploreSort(b, 'score', 'black', 30).map((o) => o.name)).toEqual(['Caro-Kann Defense', 'French Defense'])
    expect(exploreSort(b, 'yours', 'black', 30).map((o) => o.name)).toEqual(['French Defense', 'Caro-Kann Defense'])
    expect(exploreSort([french, caro], 'name', 'black', 30).map((o) => o.name)).toEqual(['Caro-Kann Defense', 'French Defense'])
    expect(exploreSort([ruy, caro], 'score', 'white', 30).map((o) => o.name)).toEqual(['Caro-Kann Defense', 'Ruy Lopez']) // no score last
    // Best score ranks openings from 10,000 games at your level; a higher score from fewer follows
    const rare = op('Rare Gambit', 'black', { level: { games: 3488, white: 1000, draws: 400 } })
    expect(exploreSort([rare, caro, french], 'score', 'black', 30).map((o) => o.name)).toEqual(['Caro-Kann Defense', 'French Defense', 'Rare Gambit'])
  })
})

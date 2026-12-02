import { describe, expect, it } from 'vitest'
import type { SparGame, SparLevel, SparMoment, SparPlan } from '../api'
import { PLAY_TIME_CONTROLS, tcLabel } from '../play/playModel'
import {
  SPAR_TCS, SPAR_TC_DEFAULT, aimLabel, aimWords, ratingText, fallbackLine, humanlikeStrengthLine, momentRows, sparCrumb, sparGameRow, sparSub,
  strengthLine, tcValue, readHumanPrefs, hereOpponent } from './sparModel'

const level: SparLevel = {
  lichess: 1447, shown: 1034, approx: false, source: 'chesscom', speed: 'blitz', platformSpeed: 'blitz',
  sentence: 'your Chess.com blitz is 1034',
}
const plan = (games: number): SparPlan => ({ target: 1547, label: 1900, shown: 1200, delta: 0, since: games, games, lastMove: 0 })

describe('Spar model', () => {
  it("reads Play's Humanlike settings, Random and A little stronger by default, a rating on Maia's scale", () => {
    expect(readHumanPrefs(null)).toEqual({ opponent: 'stockfish', color: 'random', option: 'stronger', rating: null })
    expect(readHumanPrefs('{"opponent":"humanlike","color":"black","option":"rating","rating":3333}')).toEqual({
      opponent: 'humanlike', color: 'black', option: 'rating', rating: 2600,
    })
    expect(readHumanPrefs('{"rating":1449}').rating).toBe(1400)
    expect(readHumanPrefs('not json').option).toBe('stronger')
  })
  it('offers 3+2, 5+0, 10+0 and 15+10, 5+0 first chosen', () => {
    expect(SPAR_TCS.map((i) => tcLabel(PLAY_TIME_CONTROLS[i]))).toEqual(['3+2', '5+0', '10+0', '15+10'])
    expect(tcValue(SPAR_TC_DEFAULT)).toBe('300+0')
  })
  it('says where the strength starts and that it adjusts', () => {
    expect(strengthLine(plan(0), level)).toBe('Starts at ≈1200 (your Chess.com blitz is 1034) and adjusts to your results.')
    expect(strengthLine(plan(4), level)).toBe('Starts at ≈1200 (your Chess.com blitz is 1034) and adjusts to your results.')
    expect(humanlikeStrengthLine(plan(0), level)).toBe('≈1200 to start (your Chess.com blitz is 1034); it adjusts to your results.')
    expect(strengthLine(null, null)).toBe('Adjusts to your results.')
  })
  it('puts "≈" before a rating converted from Lichess, and none before a Chess.com one', () => {
    expect(ratingText(level)).toBe(1034)
    expect(ratingText({ ...level, approx: true, source: 'lichess', shown: 1180 })).toBe('≈1180')
    expect(ratingText({ ...level, shown: null, source: 'none' })).toBeNull()
  })
  it("labels Aim at's items as C3Coach does", () => {
    expect(aimLabel('Hanging pieces against you')).toBe('Hanging pieces')
    expect(aimLabel('Your own loose pieces')).toBe('Your own loose pieces')
  })
  it('names the aim and the game', () => {
    expect(aimWords(null)).toBe('all your weak spots')
    expect(aimWords('Hanging pieces against you')).toBe('hanging pieces against you')
    expect(sparSub('C60', null)).toBe('C60 · Spar, aiming at all your weak spots')
    expect(sparSub(null, null)).toBe('Spar, aiming at all your weak spots')
    expect(sparCrumb(SPAR_TC_DEFAULT)).toBe('Spar 5+0')
  })
  it('says why Stockfish plays, and nothing when Maia does', () => {
    expect(fallbackLine({ engine: 'maia', model: 'maia3-23m', reason: null })).toBeNull()
    expect(fallbackLine({ engine: 'stockfish', model: null, reason: 'The humanlike model is not downloaded.' })).toBe(
      "Stockfish plays this game in the humanlike model's place, at the same strength. The humanlike model is not downloaded.",
    )
  })
  it('draws the moments as C3Over does', () => {
    const m = (outcome: 'caught' | 'missed', practice: boolean): SparMoment => ({
      ply: 30, move: 'd6d4', san: 'Qd4', item: 'threat:hangingPiece', theme: 'hangingPiece', name: 'Hanging piece',
      label: '16. Qd4', moveNumber: 16, what: 'a loose knight on g5', outcome, practice,
    })
    expect(momentRows([m('caught', false), m('missed', true), m('missed', false)]).map((r) => [r.move, r.what, r.outcome])).toEqual([
      ['Move 16', 'a loose knight on g5', 'caught'],
      ['Move 16', 'a loose knight on g5', 'missed, now in Practice'],
      ['Move 16', 'a loose knight on g5', 'missed'],
    ])
    expect(momentRows(undefined)).toEqual([])
  })
  it('lists a Spar game', () => {
    const g: SparGame = {
      gameId: 1, playedAt: '2026-12-01 10:00:00', result: '1-0', playerColor: 'white', score: 1, shown: 1200, label: 1900,
      option: 'stronger', engine: 'maia', aim: 'all', speed: 'blitz', moments: 3, caught: 2,
    }
    expect(sparGameRow(g)).toEqual({ date: '1 Dec', result: 'Won', strength: '≈1200', moments: '2 of 3 caught' })
    expect(sparGameRow({ ...g, score: 0.5, moments: 0, option: 'rating' })).toMatchObject({ result: 'Drawn', strength: 'Maia 1900', moments: 'No moments' })
  })
})

describe('hereOpponent (the sidebar\'s recent games)', () => {
  it('names Humanlike and the coach from the PGN, Stockfish otherwise, and leaves imported games to their own names', () => {
    expect(hereOpponent('local', 'Humanlike')).toBe('Humanlike')
    expect(hereOpponent('local', 'Stockfish')).toBe('Stockfish')
    expect(hereOpponent('local', null)).toBe('Stockfish')
    expect(hereOpponent('coach', 'Coach')).toBe('Coach')
    expect(hereOpponent('coach', 'x')).toBe('Coach')
    expect(hereOpponent('chesscom', 'someone_else')).toBeNull()
    expect(hereOpponent('lichess', 'Humanlike')).toBeNull()
  })
})

import { describe, expect, it } from 'vitest'
import type { TrainerSchedule } from '../api'
import { barTitle, coverParts, linesInfo, moveRows, nextParts, rowState, trainHeader } from './open6Model'

const S = (state: TrainerSchedule['state'], dueOn: string | null = null, dueInDays: number | null = null): TrainerSchedule =>
  ({ state, dueOn, dueInDays, intervalDays: dueOn ? 3 : null }) as TrainerSchedule

describe('OPEN-6 D1: the opening page', () => {
  it('the headline, the bar\'s tooltip and the ⓘ by the lines', () => {
    expect(coverParts({ covered: 0 })).toEqual({ head: '0% covered', rest: 'of games at your level' })
    expect(coverParts({ covered: 0.5 }, false).rest).toBe("of strong players' games")
    expect(barTitle({ covered: 0, coveredLearning: 0.053 })).toBe('0% covered, 5.3% being learned')
    expect(barTitle({ covered: 0.12, coveredLearning: 0 })).toBe('12% covered')
    expect(linesInfo('white')).toContain("Black's are the most common at your level")
    expect(linesInfo('black', 'elite')).toContain("White's are what strong players play")
  })
  it('a row shows its state only when not new', () => {
    expect(rowState(S('new'))).toBeNull()
    expect(rowState(S('learning', '2026-12-04', 3))).toEqual({ word: 'Learning', when: '' })
    expect(rowState(S('learned', '2026-12-15', 14))).toEqual({ word: 'Learned', when: '' })
    expect(rowState(S('due', '2026-11-30', -1))?.word).toBe('Due')
    expect(rowState(S('due', '2026-11-30', -1))?.when).toMatch(/^since 30 Nov$/)
  })
  it('Next: the line and what it is', () => {
    const lines = [{ eco: 'C65', name: 'Ruy Lopez: Berlin Defense', schedule: { white: S('learning', '2026-12-04', 3) } }]
    expect(nextParts({ eco: 'C65', name: 'Ruy Lopez: Berlin Defense', mode: 'review' }, lines as never, 'Ruy Lopez', 'white')).toEqual({ name: 'Berlin Defense', tag: 'due' })
    expect(nextParts({ eco: 'C65', name: 'Ruy Lopez: Berlin Defense', mode: 'learn' }, lines as never, 'Ruy Lopez', 'white').tag).toBe('learning')
    expect(nextParts({ eco: 'C60', name: 'Ruy Lopez', mode: 'learn' }, lines as never, 'Ruy Lopez', 'white')).toEqual({ name: 'Main line', tag: 'new' })
  })
})

describe('OPEN-6 D2: training', () => {
  it('the header per mode', () => {
    expect(trainHeader('review', 'Ruy Lopez', 'Berlin Defense', S('due', '2026-11-30', -1))).toEqual(
      { title: 'Reviewing the Ruy Lopez', name: 'Berlin Defense', state: 'due since 30 Nov' })
    expect(trainHeader('learn', 'Ruy Lopez', 'Main line', S('new')).title).toBe('Learning the Ruy Lopez')
    expect(trainHeader('test', 'Ruy Lopez', 'Main line', S('learning', '2026-12-04', 3))).toEqual(
      { title: 'Testing the Ruy Lopez', name: 'Main line', state: 'learning' })
  })
  it('the moves in rows, numbered from the run\'s start, with their marks', () => {
    const r = moveRows(['e4', 'e5', 'Nf3'], undefined, { 2: { wrong: 'Bc4' }, 1: { hint: true } })
    expect(r).toEqual([
      { number: 1, white: { ply: 0, san: 'e4' }, black: { ply: 1, san: 'e5', hint: true } },
      { number: 2, white: { ply: 2, san: 'Nf3', wrong: 'Bc4' }, black: null },
    ])
    // a run from a set-up position with Black to move, at move 3
    const b = moveRows(['Qa5', 'd4'], '8/8/8/8/8/8/8/8 b - - 0 3', {})
    expect(b).toEqual([{ number: 3, white: null, black: { ply: 0, san: 'Qa5' } }, { number: 4, white: { ply: 1, san: 'd4' }, black: null }])
  })
})

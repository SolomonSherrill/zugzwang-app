/** OPEN-2 C (DESIGN.md "OPEN-2"): the schedule's words and Learn's two passes. */
import { describe, expect, it } from 'vitest'
import type { TrainerSchedule } from '../api'
import {
  LearnRun, NEW_SCHEDULE, daysBetween, dueWhen, familyStatus, nextDue, runSentence, scheduleSentence, stateWord,
} from './trainerModel'

const S = (state: TrainerSchedule['state'], dueOn: string, intervalDays: number, dueInDays: number): TrainerSchedule => ({
  state, dueOn, intervalDays, dueInDays,
})

describe('the schedule\'s words (ruling 18\'s replaced)', () => {
  it('names the four states', () => {
    expect(['new', 'learning', 'due', 'learned'].map((s) => stateWord(s as TrainerSchedule['state']))).toEqual(['New', 'Learning', 'Due', 'Learned'])
  })
  it('says when a line is next due', () => {
    expect(dueWhen(NEW_SCHEDULE)).toBe('')
    expect(dueWhen(S('due', '2026-12-01', 1, 0))).toBe('today')
    expect(dueWhen(S('due', '2026-11-28', 1, -3))).toBe('since 28 Nov')
    expect(dueWhen(S('learning', '2026-12-02', 1, 1))).toBe('tomorrow')
    expect(dueWhen(S('learning', '2026-12-04', 3, 3))).toBe('in 3 days')
    expect(dueWhen(S('learned', '2026-12-15', 14, 14))).toBe('15 Dec')
    expect(nextDue(S('learning', '2026-12-04', 3, 3))).toBe('in 3 days (4 Dec)')
    expect(nextDue(S('learned', '2026-12-15', 14, 14))).toBe('on 15 Dec')
  })
  it('words the selected line', () => {
    expect(scheduleSentence(NEW_SCHEDULE)).toBe('New: not learned or tested yet')
    expect(scheduleSentence(S('due', '2026-12-01', 3, 0))).toBe('Due today')
    expect(scheduleSentence(S('learning', '2026-12-08', 7, 7))).toBe('Learning, next due on 8 Dec')
    expect(scheduleSentence(S('learned', '2026-12-15', 14, 14))).toBe('Learned, next due on 15 Dec')
  })
  it('puts a family\'s due count first', () => {
    expect(familyStatus({ available: true, due: 2, learned: 3, learning: 1 })).toBe('2 due · 3 learned · 1 learning')
    expect(familyStatus({ available: true, due: 0, learned: 0, learning: 0 })).toBe('Not started')
    expect(familyStatus({ available: true })).toBe('Not started')
    expect(familyStatus({ available: false, due: 1 })).toBe('Too few book lines')
  })
  it('counts calendar days', () => {
    expect(daysBetween('2026-12-01', '2026-11-28')).toBe(-3)
    expect(daysBetween('2026-12-31', '2027-01-01')).toBe(1)
    expect(daysBetween('2026-03-28', '2026-03-30')).toBe(2)            // across a clock change
  })
})

describe('what a run did, in one sentence', () => {
  const tomorrow = S('learning', '2026-12-02', 1, 1)
  it('Learn: a new line is Learning, due tomorrow', () => {
    expect(runSentence('learn', NEW_SCHEDULE, tomorrow, 0, 0)).toBe('Learning, due tomorrow: its first test shows whether it stuck.')
    expect(runSentence('learn', S('learned', '2026-12-20', 30, 19), S('learned', '2026-12-02', 30, 1), 0, 0)).toBe(
      'Learned, next review tomorrow. Learn never moves a line\'s date later.')
  })
  it('a miss brings the line back tomorrow', () => {
    expect(runSentence('test', S('due', '2026-12-01', 7, 0), tomorrow, 1, 0)).toBe('1 wrong move: the line comes back tomorrow.')
    expect(runSentence('review', S('due', '2026-12-01', 7, 0), tomorrow, 2, 1)).toBe('2 wrong moves and 1 hint: the line comes back tomorrow.')
    // TRAINER-2 E1: a hint alone is "hard": the interval stays, the line is not sent back to tomorrow
    expect(runSentence('test', S('due', '2026-12-01', 7, 0), S('learning', '2026-12-08', 7, 7), 0, 1)).toBe(
      '1 hint: counted as hard, the interval stays; next review on 8 Dec.')
  })
  it('a clean run on its date lengthens; to 14 days it is Learned', () => {
    expect(runSentence('test', S('due', '2026-12-01', 1, 0), S('learning', '2026-12-04', 3, 3), 0, 0)).toBe('Clean: next review in 3 days (4 Dec).')
    expect(runSentence('review', S('due', '2026-12-01', 7, 0), S('learned', '2026-12-15', 14, 14), 0, 0)).toBe('Clean: next review on 15 Dec. Learned.')
  })
  it('a clean run before its date keeps the interval', () => {
    expect(runSentence('test', S('learning', '2026-12-04', 3, 3), S('learning', '2026-12-04', 3, 3), 0, 0)).toBe(
      'Clean, before its date: the interval stays; next review in 3 days (4 Dec).')
  })
})

describe('Learn: two passes', () => {
  // 1. e4 d5 2. exd5 Qxd5, learned as Black
  const LINE = ['e2e4', 'd7d5', 'e4d5', 'd8d5']
  it('pass 1 shows each of your moves and takes only the line\'s', () => {
    const r = new LearnRun(LINE, 'black')
    expect(r.yourTurn()).toBe(false)
    expect(r.shown()).toBeNull()
    expect(r.opponent()).toBe('e2e4')
    expect(r.shown()).toBe('d7d5')
    expect(r.play('e7e5')).toBe('wrong')
    expect(r.errors).toBe(0)                                        // unscored, and pass 1 is shown anyway
    expect(r.play('d7d5')).toBe('right')
    r.opponent()
    expect(r.shown()).toBe('d8d5')
    r.play('d8d5')
    expect(r.passEnded).toBe(true)
    expect(r.done).toBe(false)
  })
  it('pass 2 starts only after pass 1 ends, from the start, with nothing shown', () => {
    const r = new LearnRun(LINE, 'black')
    expect(() => r.startPassTwo()).toThrow('pass 2 starts only after pass 1 ends')
    r.opponent()
    r.play('d7d5')
    expect(() => r.startPassTwo()).toThrow()
    r.opponent()
    r.play('d8d5')
    r.startPassTwo()
    expect([r.pass, r.idx]).toEqual([2, 0])
    r.opponent()
    expect(r.yourTurn()).toBe(true)
    expect(r.shown()).toBeNull()
  })
  it('in pass 2 a wrong move is shown, then the line\'s move is played', () => {
    const r = new LearnRun(LINE, 'black')
    r.opponent(); r.play('d7d5'); r.opponent(); r.play('d8d5'); r.startPassTwo()
    r.opponent()
    expect(r.play('e7e5')).toBe('wrong')
    expect(r.shown()).toBe('d7d5')
    expect(r.play('c7c5')).toBe('wrong')                           // the same position: one error
    expect(r.errors).toBe(1)
    expect(r.play('d7d5')).toBe('right')
    r.opponent()
    expect(r.shown()).toBeNull()                                   // shown only after a wrong move
    r.play('d8d5')
    expect(r.done).toBe(true)
    expect([r.moves, r.errors]).toEqual([2, 1])
  })
  it('as White, your first move is shown at once', () => {
    const r = new LearnRun(LINE, 'white')
    expect(r.yourTurn()).toBe(true)
    expect(r.shown()).toBe('e2e4')
    expect(() => r.opponent()).toThrow()
  })
})

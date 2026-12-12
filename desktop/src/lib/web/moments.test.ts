import { describe, expect, it } from 'vitest'
import { MOMENTS, findLine, moverSwing, pickMoment, type Moment } from './moments'

const m = (id: string): Moment => ({ id, source: 'A public Lichess game', fenBefore: '', fenAfter: '', san: 'Nc3', moveText: '16... Nc3',
  uci: 'd5c3', label: 'great', sentence: 's', line: [], evalBefore: 0, evalAfter: -2, find: { '1100': 0.04, '1500': 0.14, '1900': 0.31 } })

describe('WEB-1 E: the first screen\'s moments', () => {
  it('an empty set shows none (the prompt: "until he has read it, the first screen shows none")', () => {
    expect(pickMoment([], null)).toBeNull()
  })
  it('Show another never repeats the moment just shown', () => {
    const list = [m('a'), m('b')]
    for (const r of [0, 0.4, 0.99]) expect(pickMoment(list, 'a', () => r)!.id).toBe('b')
    expect(pickMoment([m('a')], 'a')!.id).toBe('a')
  })
  it('says how many players at the nearest rating find the move', () => {
    expect(findLine(m('a'))).toBe('In the app: how many players at your level find this: 4 in 100 at 1100, 14 in 100 at 1500, 31 in 100 at 1900')
    expect(findLine(m('a'), 1850)).toBe('In the app: 31 in 100 players at your level (1900) find this')
    expect(findLine({ find: {} })).toBeNull()
  })
  it("ships his 20 picks (2026-12-12), each complete and without a player's name", () => {
    expect(MOMENTS).toHaveLength(20)
    expect(new Set(MOMENTS.map((x) => x.id)).size).toBe(20)
    for (const x of MOMENTS) {
      expect(x.sentence.length).toBeGreaterThan(0)
      expect(x.fenBefore.split(' ')).toHaveLength(6)
      expect(x.moveText.endsWith(x.san)).toBe(true)
      expect(Object.keys(x.find).sort()).toEqual(['1100', '1500', '1900'])
      expect(x.source).toMatch(/^A public Lichess game|^A queen sacrifice/)
      expect((x.evalBefore === null) === (x.evalAfter === null)).toBe(true)
      // addendum point 6: the app card's why-now marks, squares by name
      expect(x.marks).toBeDefined()
      for (const s of [...x.marks!.red, ...(x.marks!.yellow ? [x.marks!.yellow] : []), ...x.marks!.check.flat()]) expect(s).toMatch(/^[a-h][1-8]$/)
      if (x.marks!.their) expect(x.marks!.their).toMatch(/^[a-h][1-8][a-h][1-8]/)
    }
  })
  it("shows the swing from the mover's side, as the card's board faces the mover (addendum point 6)", () => {
    const black = { fenBefore: '8/8/8/8/8/8/8/8 b - - 0 30', evalBefore: -1.24, evalAfter: -1.59 }
    expect(moverSwing(black)).toEqual([1.24, 1.59])
    expect(moverSwing({ ...black, fenBefore: '8/8/8/8/8/8/8/8 w - - 0 30' })).toEqual([-1.24, -1.59])
    expect(moverSwing({ ...black, evalAfter: null })).toBeNull()
  })
})

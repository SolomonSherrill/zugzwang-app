import { describe, expect, it } from 'vitest'
import { itemText, nextText, openingQueue, countLine, coverHeadline, levelText, lineNote, lobbyProgress, mistakeBadge, moveOfPly, namedParts, pctText, replyInfo, stepLabel } from './trainerModel'

// TRAINER-2 B (DESIGN.md "TRAINER-2"): the words of the extended lines
describe('trainer2 words', () => {
  it('shares read as the mockups write them', () => {
    expect(pctText(0.179)).toBe('18%')
    expect(pctText(0.055)).toBe('5.5%')
    expect(pctText(0.0049)).toBe('0.5%')
    expect(pctText(null)).toBe('')
  })
  it('plies are numbered from the start', () => {
    expect(moveOfPly(7)).toBe(4)
    expect(stepLabel(7, 'Bc5')).toBe('4… Bc5')
    expect(stepLabel(8, 'c3')).toBe('5. c3')
    expect(mistakeBadge({ mistakePly: 11 })).toBe('Common mistake at move 6')
    expect(mistakeBadge({ mistakePly: null })).toBeNull()
  })
  it('the name\'s moves and the rest are apart', () => {
    const l = { uci: ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'g8f6', 'e1g1', 'f8c5'], named: 6 }
    expect(namedParts(l)).toEqual({ named: '1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6', rest: '4. O-O Bc5' })
    expect(namedParts({ uci: l.uci, named: 8 })).toEqual({ named: '1. e4 e5 2. Nf3 Nc6 3. Bb5 Nf6 4. O-O Bc5', rest: '' })
  })
  it('the line note says where the moves come from', () => {
    const steps = [
      ...Array(6).fill({ side: 'x', part: 'name', source: 'name' }),
      { side: 'you', part: 'line', source: 'elite' }, { side: 'opp', part: 'line', source: 'level' },
    ]
    const l = { uci: Array(19).fill('e2e4'), named: 6, steps }
    expect(lineNote(l, 'white')).toBe(
      "10 moves. The name covers 3; after that, your moves are what elite players play and Black's are the most common at your level.")
    expect(lineNote(l, 'white', 'elite')).toContain("Black's are what strong players play")
  })
  it('Learn says what the reply was, the others, the strong players\' and a mistake (T2Learn)', () => {
    const step = {
      san: 'Bc5', side: 'opp', source: 'level', share: 0.31, mistake: false,
      others: [{ san: 'd6', share: 0.25 }, { san: 'Nxe4', share: 0.17 }, { san: 'a6', share: 0.124 }],
      strong: { san: 'Nxe4', share: 0.92 },
    }
    expect(replyInfo(step, 7, 'white')).toEqual({
      lead: '4… Bc5 is the most common reply at your level (31%).',
      also: 'Also at your level: 4… d6 25% · 4… Nxe4 17% · 4… a6 12%.',
      strong: 'Strong players: 4… Nxe4 92%.',
      mistake: '',
    })
    expect(replyInfo({ ...step, mistake: true }, 7, 'white')!.mistake).toBe(
      "Black's most common reply here is a mistake; this is how to punish it.")
    expect(replyInfo({ ...step, side: 'you' }, 7, 'white')).toBeNull()
  })
})

// TRAINER-2 C: the opening's progress, as T2Lobby and T2Opening write it
describe('trainer2 progress words', () => {
  const p = { lines: 25, learned: 0, learning: 1, due: 1, covered: 0, coveredLearning: 0.0526 }
  it('the headline, the count and the lobby cell', () => {
    expect(coverHeadline(p)).toBe('Covers 0% of games at your level')
    expect(coverHeadline({ covered: 0.623 }, false)).toBe("Covers 62% of strong players' games")
    expect(countLine(p)).toBe('0 of 25 lines learned · 1 learning')
    expect(countLine({ ...p, learning: 0, learned: 12, lines: 31 })).toBe('12 of 31 lines learned')
    expect(lobbyProgress(p)).toBe('0% covered · 0 of 25 learned · 1 due')
  })
  it('the level, to 50 points', () => {
    expect(levelText({ label: 'Lichess blitz games 1200–1799', installed: true, rating: 1447 })).toBe('Your level: Lichess blitz ~1450')
    expect(levelText({ label: 'Lichess blitz games 1200–1799', installed: false, rating: 1447 })).toContain('not downloaded')
  })
})

// TRAINER-2 D: Train this opening's order (due first, oldest first; then not yet learned, New or Learning, most played first)
describe('trainer2 Train this opening', () => {
  const S = (state: 'new' | 'due' | 'learning' | 'learned', dueOn: string | null = null, dueInDays: number | null = null) =>
    ({ state, dueOn, intervalDays: state === 'new' ? null : 1, dueInDays })
  const L = (name: string, weight: number, white: ReturnType<typeof S>) =>
    ({ eco: 'C60', name: `Ruy Lopez: ${name}`, weight, schedule: { white, black: S('new') } })
  const lines = [
    L('Morphy Defense', 0.179, S('new')),
    L('Berlin Defense', 0.169, S('due', '2026-11-30', -1)),
    L('Classical Variation', 0.132, S('learning', '2026-12-04', 3)),
    L('Cozio Defense', 0.068, S('due', '2026-12-01', 0)),
    L('Bird Variation', 0.054, S('new')),
    L('Steinitz Defense', 0.3, S('learned', '2026-12-20', 19)),
  ]
  it('due lines first, the oldest first, then the most played lines not yet learned (new or learning); learned lines wait', () => {
    expect(openingQueue(lines, 'white').map((q) => [q.name.slice(11), q.mode])).toEqual([
      ['Berlin Defense', 'review'], ['Cozio Defense', 'review'], ['Morphy Defense', 'learn'], ['Classical Variation', 'learn'],
      ['Bird Variation', 'learn'],
    ])
    expect(itemText(openingQueue(lines, 'white')[3], lines, 'Ruy Lopez', 'white')).toBe('Classical Variation, learning, 13% of games')
    expect(openingQueue(lines, 'white', new Set(['C60|Ruy Lopez: Berlin Defense'])).map((q) => q.name.slice(11))[0]).toBe('Cozio Defense')
  })
  it('the next line in words (T2Opening)', () => {
    const q = openingQueue(lines, 'white')
    expect(itemText(q[2], lines, 'Ruy Lopez', 'white')).toBe('Morphy Defense, new, 18% of games')
    expect(nextText(q, lines, 'Ruy Lopez', 'white')).toBe('Next: Berlin Defense, due since 30 Nov. Then Cozio Defense, due today.')
    expect(nextText([], lines, 'Ruy Lopez', 'white')).toBe('Every line is learned or waiting for its date.')
  })
})

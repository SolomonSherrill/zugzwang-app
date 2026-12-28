import { describe, expect, it } from 'vitest'
import { cardHeight, LINE_ROW_MIN_PX, LINE_ROW_PX, lineRowPx, nextMomentOf, partFits, phoneBoard, replayPosition, restParts, signedChange, verdictOf } from './phoneReviewModel'
import type { GameDetail, MoveAnalysisInfo } from '../../api'

const ma = (ply: number, o: Partial<MoveAnalysisInfo>): MoveAnalysisInfo => ({
  ply, playedUci: '', bestUci: null, pvUci: '', scoreBeforeCp: null, scoreBeforeMate: null, scoreAfterCp: null, scoreAfterMate: null,
  classification: 'best', isBook: false, lines: [], ...o,
})
const game = {
  startFen: 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1',
  plies: [{ san: 'e4', uci: 'e2e4' }, { san: 'f6', uci: 'f7f6' }, { san: 'd4', uci: 'd2d4' }],
} as unknown as GameDetail

describe('the phone Review (WEB-1c C1)', () => {
  it('sizes the card by what the move has to say (WB9)', () => {
    expect(cardHeight(false, false)).toBe('line')
    expect(cardHeight(true, false)).toBe('part')
    expect(cardHeight(false, true)).toBe('full')
    expect(cardHeight(true, true)).toBe('full')
  })
  it('gives a mistake its better move and the score change from White\'s side', () => {
    const by = new Map([
      [0, ma(0, { playedUci: 'e2e4', scoreBeforeCp: 30, classification: 'best' })],
      [1, ma(1, { playedUci: 'f7f6', bestUci: 'e7e5', scoreBeforeCp: -40, classification: 'mistake' })],
      [2, ma(2, { playedUci: 'd2d4', scoreBeforeCp: 150, classification: 'best' })],
    ])
    const v = verdictOf(game, by, 1, (u) => (u === 'e7e5' ? 'e5' : null))!
    expect(v.label).toBe('1… f6')
    expect(v.name).toBe('Mistake')
    expect(v.change).toBe('+0.4 → +1.5')
    expect(v.better).toEqual({ label: '1… e5', uci: 'e7e5' })
    const b = verdictOf(game, by, 0, () => null)!
    expect(b.better).toBeNull()
  })
  it('names the moment Next moment goes to', () => {
    expect(nextMomentOf([30, 10, 20], 0)).toEqual({ ply: 10, index: 1, total: 3 })
    expect(nextMomentOf([30, 10, 20], 11)).toEqual({ ply: 20, index: 2, total: 3 })
    expect(nextMomentOf([30, 10, 20], 31)).toBeNull()
  })
  it('fits the board to the width, the engine lines giving way first', () => {
    expect(phoneBoard(390, 884, { landscape: false, fixedPx: 300, linesOn: true })).toEqual({ board: 368, rows: 3 })   // 40 px taller than with 30 px rows
    expect(phoneBoard(390, 700, { landscape: false, fixedPx: 300, linesOn: true }).rows).toBe(1)
    const short = phoneBoard(390, 560, { landscape: false, fixedPx: 300, linesOn: true })
    expect(short.board).toBeLessThan(368)
    expect(short.board % 8).toBe(0)
    expect(phoneBoard(844, 390, { landscape: true, fixedPx: 0, linesOn: true }).board).toBe(368)
  })
  // DESIGN-1b (his yes on t-line-rows): 44 px rows, the board the size it had with 30 px rows. SHIP-3 D (his ruling): where 44 px hides something
  // 30 px rows left room for (an engine line, the graph, the move strip), the tallest row that brings it back. ACC-FIX's 16 sizes and WB8's 4
  const PORTRAIT: [number, number][] = [[320, 460], [320, 548], [360, 560], [360, 640], [360, 740], [375, 553], [375, 628], [390, 664], [390, 750],
    [390, 844], [412, 732], [412, 800], [412, 915], [430, 740], [430, 830], [430, 932]]
  const LAND: [number, number][] = [[568, 320], [640, 360], [667, 375], [844, 390]]
  const sized = (w: number, h: number) => ({ landscape: w > h, fixedPx: w > h ? 220 : 230, linesOn: true, minRest: 44 })
  const under = (w: number, h: number, rows: number, px: number) =>
    restParts(h - sized(w, h).fixedPx - (w > h ? 0 : phoneBoard(w, h, sized(w, h)).board) - rows * px - 8, { graph: true, strip: w < h })
  const seen = (r: { graph: number; strip: boolean }) => (r.graph ? 'graph' : '-') + (r.strip ? ' strip' : '')
  it('the board is the size it had with 30 px rows, and three lines show only where three 44 px rows fit', () => {
    for (const [w, h] of PORTRAIT) {
      const full = Math.floor((w - 22) / 8) * 8, left = (rows: number) => h - 230 - rows * 30 - 8 - 44
      const b = phoneBoard(w, h, sized(w, h))
      expect([w, h, b.board]).toEqual([w, h, left(1) >= full ? full : Math.max(160, Math.floor(left(1) / 8) * 8)])
    }
    const three = [...PORTRAIT, ...LAND, [932, 430] as [number, number]].filter(([w, h]) => phoneBoard(w, h, sized(w, h)).rows === 3)
    expect(three.map((s) => s.join('x'))).toEqual(['390x844', '412x800', '412x915', '430x830', '430x932', '932x430'])
    expect(phoneBoard(932, 430, { landscape: true, fixedPx: 220, linesOn: false }).rows).toBe(0)
  })
  it('a row is 44 px where that hides nothing, else the tallest that brings back what 30 px rows showed', () => {
    for (const [w, h] of [...PORTRAIT, ...LAND]) {
      for (const rows of new Set([1, phoneBoard(w, h, sized(w, h)).rows])) {
        const px = lineRowPx(h, sized(w, h), phoneBoard(w, h, sized(w, h)).board, rows, { graph: true, strip: w < h })
        expect(px).toBeGreaterThanOrEqual(LINE_ROW_MIN_PX)
        expect(px).toBeLessThanOrEqual(LINE_ROW_PX)
        expect([w, h, rows, seen(under(w, h, rows, px))]).toEqual([w, h, rows, seen(under(w, h, rows, 30))])
        if (px < LINE_ROW_PX) expect(seen(under(w, h, rows, px + 1))).not.toBe(seen(under(w, h, rows, 30)))
      }
    }
  })
  it('in landscape the board beside the lines takes none of the room under them', () => {
    const land = (h: number) => ({ landscape: true, fixedPx: 220, linesOn: true, minRest: 44 })
    expect(lineRowPx(311, land(311), 280, 1, { graph: true, strip: false })).toBe(39)   // 311 - 220 - 8 - 39 = 44, the graph's least
    expect(lineRowPx(390, land(390), 368, 1, { graph: true, strip: false })).toBe(44)
  })
  it('the sizes his ruling names: the graph on one-line moves, the strip at 390x844', () => {
    const px = (w: number, h: number, rows: number) => lineRowPx(h, sized(w, h), phoneBoard(w, h, sized(w, h)).board, rows, { graph: true, strip: w < h })
    for (const [w, h] of [[320, 548], [360, 560], [360, 640], [375, 553], [375, 628], [390, 664]] as [number, number][]) {
      expect(under(w, h, 1, 44).graph).toBe(0)
      expect(under(w, h, 1, px(w, h, 1)).graph).toBeGreaterThanOrEqual(44)
    }
    expect(under(390, 844, 3, 44).strip).toBe(false)
    expect(under(390, 844, 3, px(390, 844, 3)).strip).toBe(true)
    expect(px(412, 915, 3)).toBe(44)
  })
  it('plays the game in step with the review, never past its end', () => {
    expect(replayPosition(5, 40)).toBe(5)
    expect(replayPosition(45, 40)).toBe(40)
    expect(replayPosition(-1, 40)).toBe(0)
  })
  it('writes the rating change with its sign', () => {
    expect(signedChange(8)).toBe('+8')
    expect(signedChange(-12)).toBe('\u221212')
    expect(signedChange(null)).toBeNull()
  })
})

describe('ACC-FIX C5: under the verdict line, nothing cut', () => {
  const both = { graph: true, strip: true }
  it('shows the graph at 64 px and the strip when both fit whole', () => {
    expect(restParts(64 + 4 + 46, both)).toEqual({ graph: 64, strip: true })
    expect(restParts(400, both)).toEqual({ graph: 64, strip: true })
  })
  it('drops the strip first, then shortens the graph to the room down to 44 px, then hides it', () => {
    expect(restParts(64 + 4 + 45, both)).toEqual({ graph: 64, strip: false })
    expect(restParts(64, both)).toEqual({ graph: 64, strip: false })
    expect(restParts(45, both)).toEqual({ graph: 45, strip: false })        // 390 x 664, a book move: the room B4 measured
    expect(restParts(44, both)).toEqual({ graph: 44, strip: false })
    expect(restParts(43, both)).toEqual({ graph: 0, strip: false })
    expect(restParts(0, both)).toEqual({ graph: 0, strip: false })
  })
  it('shows the strip alone where there is no graph', () => {
    expect(restParts(46, { graph: false, strip: true })).toEqual({ graph: 0, strip: true })
    expect(restParts(45, { graph: false, strip: true })).toEqual({ graph: 0, strip: false })
    expect(restParts(400, { graph: true, strip: false })).toEqual({ graph: 64, strip: false })
  })
})

describe('ACC-FIX C5: the card partway only whole', () => {
  it('stays partway where the verdict line and its body fit, else gives way to one line', () => {
    expect(partFits('part', 100, 58, 158)).toBe(true)
    expect(partFits('part', 101, 58, 158)).toBe(false)
    expect(partFits('part', 114, 44, 158)).toBe(true)       // a verdict line without "was better" is shorter
    expect(partFits('part', 0, 58, 50)).toBe(true)          // not measured yet: drawn, then measured
    expect(partFits('full', 500, 58, 50)).toBe(true)        // the whole card has its own scroll
    expect(partFits('line', 500, 58, 50)).toBe(true)
  })
})

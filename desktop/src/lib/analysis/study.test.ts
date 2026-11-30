import { describe, expect, it } from 'vitest'
import { addMove, emptyTree } from '../variations'
import { hasContent, labelPhrase, mainKey, nodeKey, packStudy, sameBoard, START_FEN, toPgn, unpackStudy } from './study'

const mv = (uci: string, san: string) => ({ uci, san, fen: 'x' })
const MAIN = [mv('e2e4', 'e4'), mv('e7e5', 'e5'), mv('g1f3', 'Nf3'), mv('b8c6', 'Nc6')]

describe('the move line and the kept board (ANALYSIS-2 B2, B4)', () => {
  it('names the label as the owner put it', () => {
    expect(labelPhrase('book')).toBe('is a book move')
    expect(labelPhrase('mistake')).toBe('is a mistake')
    expect(labelPhrase('inaccuracy')).toBe('is an inaccuracy')
    expect(labelPhrase('best')).toBe('is best')
  })
  it('knows a board with something to lose, and the same board asked for again', () => {
    const tree = emptyTree()
    expect(hasContent({ main: [], tree, notes: {} })).toBe(false)
    expect(hasContent({ main: [], tree, notes: { m0: { glyph: '!', comment: '' } } })).toBe(true)
    const main = [{ uci: 'e2e4', san: 'e4', fen: 'x' }, { uci: 'e7e5', san: 'e5', fen: 'y' }]
    expect(sameBoard({ fen: START_FEN, main }, START_FEN, ['e2e4'])).toBe(true)
    expect(sameBoard({ fen: START_FEN, main }, START_FEN, ['d2d4'])).toBe(false)
  })
  it('keeps the labels and searches with the board', () => {
    const labels = { lines: { 'a:main': { sig: 's', final: true } }, byMove: { [START_FEN + '|e2e4']: { index: 0, label: 'book', checking: false } } }
    const s = unpackStudy(JSON.stringify(packStudy(START_FEN, [], emptyTree(), {}, 0, { labels, searches: {} })))
    expect(s?.labels).toEqual(labels)
    expect(s?.searches).toEqual({})
  })
})

describe('Copy PGN (ruling 7)', () => {
  it('writes the main line, variations, glyphs as NAGs and comments', () => {
    let tree = emptyTree()
    const a = addMove(tree, null, 2, mv('f1c4', 'Bc4'))      // an alternative to 2. Nf3
    tree = a.tree
    const b = addMove(tree, a.id, 2, mv('g8f6', 'Nf6'))
    tree = b.tree
    const c = addMove(tree, a.id, 2, mv('f8c5', 'Bc5'))      // an alternative to 2... Nf6 inside it
    tree = c.tree
    const notes = { [mainKey(2)]: { glyph: '!' as const, comment: '' }, [nodeKey(b.id)]: { glyph: '?' as const, comment: 'Gives up {the} centre.' } }
    const pgn = toPgn(START_FEN, MAIN, tree, notes, new Date(2026, 10, 30))
    expect(pgn).toContain('[Event "Analysis"]')
    expect(pgn).toContain('[Date "2026.11.30"]')
    expect(pgn).not.toContain('[FEN')
    const body = pgn.split('\n\n')[1].trim().replace(/\n/g, ' ')
    expect(body).toBe('1. e4 e5 2. Nf3 $1 (2. Bc4 Nf6 $2 { Gives up the centre. } (2... Bc5)) 2... Nc6 *')
  })
  it('numbers from the FEN and names it', () => {
    const fen = 'r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3'
    const pgn = toPgn(fen, [mv('f1b5', 'Bb5'), mv('a7a6', 'a6')], emptyTree(), {}, new Date(2026, 0, 1))
    expect(pgn).toContain('[SetUp "1"]')
    expect(pgn).toContain(`[FEN "${fen}"]`)
    expect(pgn.trim().endsWith('3. Bb5 a6 *')).toBe(true)
    const black = toPgn('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1', [mv('e7e5', 'e5'), mv('g1f3', 'Nf3')], emptyTree(), {})
    expect(black.trim().endsWith('1... e5 2. Nf3 *')).toBe(true)
  })
})

describe('the board kept between visits', () => {
  it('round-trips and drops malformed notes', () => {
    let tree = emptyTree()
    tree = addMove(tree, null, 1, mv('c7c5', 'c5')).tree
    const s = packStudy(START_FEN, MAIN, tree, { m0: { glyph: '!!', comment: 'x' } }, 3)
    const back = unpackStudy(JSON.stringify(s))!
    expect(back.main).toEqual(MAIN)
    expect([...back.tree.nodes.values()].map((n) => n.san)).toEqual(['c5'])
    expect(back.notes).toEqual({ m0: { glyph: '!!', comment: 'x' } })
    expect(back.cur).toBe(3)
    const bad = unpackStudy(JSON.stringify({ ...s, notes: { m1: { glyph: '?!?', comment: 7 } }, cur: 99 }))!
    expect(bad.notes).toEqual({})
    expect(bad.cur).toBe(0)
    expect(unpackStudy('nope')).toBeNull()
    expect(unpackStudy(null)).toBeNull()
  })
})

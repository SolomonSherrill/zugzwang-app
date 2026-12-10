/** UX-2 C, "This is my game": the dialogs' name match (games/mineModel.ts) and the whole game Analyse a position offers. */
import { describe, expect, it } from 'vitest'
import { asksSide, choiceOf, initialMine, linkedUsernames, nameMatch, pgnPlayers } from './mineModel'
import { readPosition, wholeGame } from './positionModel'

const pgn = (white: string, black: string, moves = '1. e4 e5 2. Nf3 Nc6 *') =>
  `[Event "Live Chess"]\n[White "${white}"]\n[Black "${black}"]\n[Result "*"]\n\n${moves}\n`

describe('the name match', () => {
  it('reads the White and Black headers of the first game', () => {
    expect(pgnPlayers(pgn('Solo', 'Opponent 2661'))).toEqual({ white: 'Solo', black: 'Opponent 2661' })
    expect(pgnPlayers(pgn('Solo', 'Other') + '\n' + pgn('Third', 'Fourth'))).toEqual({ white: 'Solo', black: 'Other' })
    expect(pgnPlayers('1. e4 e5 *')).toEqual({ white: null, black: null })
    expect(pgnPlayers(pgn('?', 'x')).white).toBeNull()
  })
  it('matches either header, without case, spaces trimmed', () => {
    expect(nameMatch(pgn('Solo', 'Other'), ['sOLO'])).toBe('white')
    expect(nameMatch(pgn('Other', 'SOLO'), [' solo '])).toBe('black')
    expect(nameMatch(pgn('Other', 'Solo'), ['', 'nobody', 'solo'])).toBe('black')
  })
  it('no linked username, no match, or both sides his: no side', () => {
    expect(nameMatch(pgn('Solo', 'Other'), [])).toBeNull()
    expect(nameMatch(pgn('Solo', 'Other'), ['', '  '])).toBeNull()
    expect(nameMatch(pgn('Carlsen', 'Other'), ['solo'])).toBeNull()
    expect(nameMatch(pgn('Solo', 'Alt'), ['solo', 'alt'])).toBeNull()
  })
  it('his linked usernames, the empty ones left out', () => {
    expect(linkedUsernames({ lichess: '', chesscom: ' Solo ' })).toEqual(['Solo'])
    expect(linkedUsernames({ lichess: 'a', chesscom: 'b' })).toEqual(['a', 'b'])
  })
})

describe('the switch in a dialog', () => {
  it('is on by itself on a name match, off otherwise', () => {
    expect(initialMine(pgn('Solo', 'Other'), ['solo'])).toEqual({ mine: true, side: 'white', matched: 'white' })
    expect(initialMine(pgn('Carlsen', 'Other'), ['solo'])).toEqual({ mine: false, side: null, matched: null })
    expect(initialMine(pgn('Carlsen', 'Other'), [])).toEqual({ mine: false, side: null, matched: null })
  })
  it('turned on with no match, it asks which side was his; the import is told the side chosen', () => {
    const on = { mine: true, side: null, matched: null }
    expect(asksSide(on)).toBe(true)
    expect(asksSide({ ...on, side: 'black' as const })).toBe(false)
    expect(asksSide({ mine: false, side: null, matched: null })).toBe(false)
    expect(choiceOf({ ...on, side: 'black' })).toEqual({ mine: true, side: 'black' })
    expect(choiceOf({ mine: false, side: 'white', matched: 'white' })).toEqual({ mine: false, side: null })
  })
})

describe('a whole game pasted into Analyse a position', () => {
  it('a PGN with moves from the start, or from a SetUp FEN, is a whole game', () => {
    expect(wholeGame(readPosition(pgn('a', 'b')))).toBe(true)
    const setUp = '[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"]\n\n1. e4 Kd7 *'
    expect(wholeGame(readPosition(setUp))).toBe(true)
    expect(readPosition(setUp)).toMatchObject({ ok: true, from: 'pgn', moves: 2 })
  })
  it('a FEN, nothing, a SetUp FEN with no move, or an illegal PGN is not', () => {
    expect(wholeGame(readPosition(''))).toBe(false)
    expect(wholeGame(readPosition('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1'))).toBe(false)
    expect(wholeGame(readPosition('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"]\n\n*'))).toBe(false)
    expect(wholeGame(readPosition('1. e4 e5 2. Qh9 *'))).toBe(false)
  })
})

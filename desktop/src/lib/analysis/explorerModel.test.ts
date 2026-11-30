import { describe, expect, it } from 'vitest'
import type { ExplorerResult, ExplorerStatus } from '../api'
import { bandOptions, needed, pctRound, shape, share } from './explorerModel'

const row = (uci: string, san: string, games: number, white: number, draws: number) => ({
  uci, san, games, white, draws, black: games - white - draws,
})
// the elite index after 1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 (A1Explore's figures, from the built file)
const ELITE: ExplorerResult = {
  source: 'elite',
  rows: [row('e1g1', 'O-O', 278280, 122663, 49009), row('d2d3', 'd3', 57260, 26457, 5459), row('d2d4', 'd4', 11385, 6236, 1000),
    row('d1e2', 'Qe2', 10313, 4759, 843), row('a4c6', 'Bxc6', 6036, 2881, 661), row('b1c3', 'Nc3', 5850, 2941, 617),
    row('e1f1', 'Kf1', 199, 79, 27), row('c2c3', 'c3', 192, 90, 30)],
  total: 369515, white: 166106, draws: 57646, black: 145763,
}

describe('explorer figures', () => {
  it('rounds to whole percentages that add up to 100', () => {
    expect(pctRound([122663, 49009, 106608])).toEqual([44, 18, 38])
    expect(pctRound([1, 1, 1])).toEqual([34, 33, 33])
    expect(pctRound([0, 0, 5])).toEqual([0, 0, 100])
    expect(pctRound([0, 0, 0])).toEqual([0, 0, 0])
    expect(share(150, 369515)).toBe('<1%')
    expect(share(278280, 369515)).toBe('75%')
  })
  it('shows the top six, the rest as "N more moves", and the All row', () => {
    const s = shape(ELITE)
    expect(s.rows.map((r) => r.san)).toEqual(['O-O', 'd3', 'd4', 'Qe2', 'Bxc6', 'Nc3'])
    expect(s.rows[0]).toMatchObject({ games: '278,280', share: '75%', wdb: [44, 18, 38], mark: false })
    expect(s.more).toBe('2 more moves, 391 games')
    expect(s.all?.games).toBe('369,515')
    expect(shape(ELITE, null, 6, true).more).toBeNull()
  })
  it('marks the move this game played next, and keeps it among the rows (ruling 8)', () => {
    const s = shape(ELITE, 'e1f1')
    expect(s.rows.map((r) => r.san)).toEqual(['O-O', 'd3', 'd4', 'Qe2', 'Bxc6', 'Nc3', 'Kf1'])
    expect(s.rows.filter((r) => r.mark).map((r) => r.san)).toEqual(['Kf1'])
    expect(s.more).toBe('1 more move, 192 games')
    expect(shape(ELITE, 'b1c3').rows.find((r) => r.mark)?.san).toBe('Nc3')
  })
  it('names the files a source still needs', () => {
    const st = {
      files: [{ id: 'elite', kind: 'elite', band: null, speed: null, bytes: 22875339, installed: false },
        { id: 'level-blitz-4', kind: 'level', band: 4, speed: 'blitz', bytes: 30e6, installed: true },
        { id: 'level-blitz-5', kind: 'level', band: 5, speed: 'blitz', bytes: 31e6, installed: false }],
    } as unknown as ExplorerStatus
    expect(needed('elite', st, null)).toEqual({ ids: ['elite'], bytes: 22875339 })
    const placement = { files: ['level-blitz-4', 'level-blitz-5'] } as never
    expect(needed('level', st, placement)).toEqual({ ids: ['level-blitz-5'], bytes: 31e6 })
    expect(needed('games', st, placement).ids).toEqual([])
    expect(bandOptions()[0]).toEqual({ band: -1, label: 'From your rating' })
    expect(bandOptions().at(-1)?.label).toBe('Around 2600+')
  })
})

import { describe, expect, it } from 'vitest'
import { DEFAULT_SECONDS_PER_GAME, durationText, picked, summaryText, weekStart } from './severalModel'

const games = Array.from({ length: 30 }, (_, i) => ({ id: 100 - i, playedAt: new Date(Date.UTC(2026, 11, 12 - Math.floor(i / 3), 12)).toISOString() }))

describe('WEB-1 E: Review several…', () => {
  it('ticks the newest 5 or 20, the week, or all', () => {
    expect(picked('last5', games)).toEqual([100, 99, 98, 97, 96])
    expect(picked('last20', games)).toHaveLength(20)
    expect(picked('all', games)).toHaveLength(30)
    // Saturday 12 December 2026: the week from Monday the 7th
    const week = picked('week', games, new Date(2026, 11, 12, 18))
    expect(week.length).toBeGreaterThan(0)
    expect(week.every((id) => Date.parse(games.find((g) => g.id === id)!.playedAt) >= weekStart(new Date(2026, 11, 12)).getTime())).toBe(true)
    expect(weekStart(new Date(2026, 11, 12, 18)).getDate()).toBe(7)
  })
  it('says the time, and for All that the tab stays open', () => {
    expect(durationText(30)).toBe('under a minute')
    expect(durationText(600)).toBe('about 10 minutes')
    expect(durationText(7800)).toBe('about 2 hours 10 minutes')
    expect(summaryText(5, DEFAULT_SECONDS_PER_GAME, false)).toBe('5 games, newest first: about 1 minute')
    expect(summaryText(340, 10, true)).toBe('340 games, newest first: about 57 minutes in this tab, which stays open while they run')
    expect(summaryText(0, 10, false)).toBe('No games picked')
  })
})

import { describe, expect, it } from 'vitest'
import { capabilitiesFor, offers, PLATFORM } from './platform'

describe('the capabilities layer (WEB-0 B1)', () => {
  it('is the desktop in every build but --mode web', () => {
    expect(PLATFORM).toBe('desktop')
  })

  it("keeps the desktop's sidebar and Settings exactly as they were", () => {
    const d = capabilitiesFor('desktop')
    expect(d.nav.map((n) => n.label)).toEqual(['Home', 'Play', 'Puzzles', 'Openings', 'Coach', 'Games', 'Analysis', 'Insights'])
    expect(d.friends).toBe(true)
    expect(d.settings).toEqual(['accounts', 'sync', 'engine', 'book', 'appearance', 'boardPlay', 'review', 'sound', 'friends', 'maia',
      'backups', 'tour', 'about'])
    expect(d.engine).toBe('full')
  })

  it("gives the website the design's four sections and no engine, book, Friends, model or backups settings", () => {
    const w = capabilitiesFor('web')
    expect(w.nav.map((n) => [n.route, n.label])).toEqual([['home', 'Home'], ['games', 'Games'], ['coach', 'Practice'],
      ['puzzles', 'Puzzles']])
    expect(w.friends).toBe(false)
    for (const s of ['engine', 'book', 'friends', 'maia', 'backups'] as const) expect(w.settings).not.toContain(s)
    expect(w.settings).toContain('library') // WEB-1 D: download, import, delete everything on this browser
    // WEB-1 E: the prompt's order
    expect(w.settings).toEqual(['accounts', 'sync', 'appearance', 'boardPlay', 'review', 'sound', 'tour', 'library', 'about'])
    expect(w.engine).toBe('lite')
    expect(offers(w, 'play')).toBe(false)
    expect(offers(w, 'review')).toBe(true)
    expect(offers(w, 'settings')).toBe(true)
  })
})

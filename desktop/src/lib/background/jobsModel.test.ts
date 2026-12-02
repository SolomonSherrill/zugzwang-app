import { describe, expect, it } from 'vitest'
import { EMPTY, analysisFor, applyEvent, fromSnapshot, jobLines, type Jobs, type JobsSnapshot } from './jobsModel'

const run = (j: Jobs, ...evs: [string, Record<string, unknown>][]) => evs.reduce((a, [e, d]) => applyEvent(a, e, d), j)
const snap = (over: Partial<JobsSnapshot> = {}): JobsSnapshot => ({
  sync: { running: false, run: 0, kind: null, progress: null },
  analysis: null,
  coach: null,
  puzzles: { running: false, run: 0, kind: null, progress: null },
  ...over,
})

describe('the background jobs store (COACH-2 D, ruling CB1)', () => {
  it('shows a deeper analysis as the ruling words it, with a bar', () => {
    const j = run(EMPTY, ['analysis_ply', { gameId: 7, runId: 40, depth: 24, ply: 37, total: 90 }])
    const [line] = jobLines(j)
    expect(line).toEqual({ key: 'analysis', text: 'Analysing at depth 24: 38 of 90 moves', fraction: 38 / 90, target: { route: 'review', gameId: 7 } })
    expect(analysisFor(j, 7)?.done).toBe(38)
    expect(analysisFor(j, 8)).toBeNull()
  })
  it('a cancelled earlier run does not end the one that replaced it', () => {
    const j = run(
      EMPTY,
      ['analysis_ply', { gameId: 7, runId: 41, depth: 14, ply: 0, total: 80 }],
      ['analysis_cancelled', { gameId: 6, runId: 40, depth: 24 }],
      ['analysis_ply', { gameId: 6, runId: 40, depth: 24, ply: 5, total: 90 }], // late, from the ended run
    )
    expect(j.analysis?.runId).toBe(41)
    expect(run(j, ['analysis_done', { gameId: 7, runId: 41 }]).analysis).toBeNull()
  })
  it('a live position failing is not a game analysis ending', () => {
    const j = run(EMPTY, ['analysis_ply', { gameId: 7, runId: 41, depth: 14, ply: 0, total: 80 }], ['analysis_error', { fen: 'x', message: 'no' }])
    expect(j.analysis?.runId).toBe(41)
  })
  it('the sync: from progress to its end, and a snapshot taken on sync_finished does not revive it', () => {
    let j = run(EMPTY, ['sync_progress', { phase: 'fetching', done: 0, total: 0, run: 3 }])
    expect(jobLines(j).map((l) => l.text)).toEqual(['Syncing: fetching your games…'])
    j = run(j, ['sync_progress', { phase: 'analyzing', done: 4, total: 10, run: 3 }])
    expect(jobLines(j)[0].text).toBe('Syncing: analysing 4 of 10 games')
    j = run(j, ['sync_done', { source: 'lichess', run: 3 }], ['sync_finished', { run: 3 }])
    expect(j.sync).toBeNull()
    // the order of the bug: the status asked on sync_finished still said running (the thread was alive)
    j = fromSnapshot(j, snap({ sync: { running: true, run: 3, kind: 'sync', progress: null } }))
    expect(j.sync).toBeNull()
    // a later run shows
    j = fromSnapshot(j, snap({ sync: { running: true, run: 4, kind: 'analyse', progress: { phase: 'analyzing', done: 1, total: 5 } } }))
    expect(jobLines(j)[0].text).toBe('Analysing your games: 1 of 5')
  })
  it('a snapshot saying nothing runs closes a sync still shown', () => {
    const j = run(EMPTY, ['sync_progress', { phase: 'fetching', done: 0, total: 0, run: 3 }])
    expect(fromSnapshot(j, snap({ sync: { running: false, run: 3, kind: 'sync', progress: null } })).sync).toBeNull()
  })
  it('the brilliant backfill (BRIL-3 C): its line, its end, the snapshot', () => {
    let j = run(EMPTY, ['brilliant_progress', { done: 120, total: 3722 }])
    expect(jobLines(j)[0]).toEqual({ key: 'brilliant', text: 'Checking brilliant moves: 120 of 3,722 games', fraction: 120 / 3722, target: { route: 'games' } })
    j = run(j, ['brilliant_progress', { done: 3722, total: 3722, finished: true }])
    expect(j.brilliant).toBeNull()
    expect(fromSnapshot(EMPTY, snap({ brilliant: { done: 5, total: 9 } })).brilliant).toEqual({ done: 5, total: 9 })
    expect(fromSnapshot(EMPTY, snap()).brilliant).toBeNull()        // a sidecar older than BRIL-3 sends none
    // BOARD-2 E1: a brilliant ply sent again with M1's proof does not take the count back
    let a = run(EMPTY, ['analysis_ply', { gameId: 7, runId: 3, ply: 79, total: 80, depth: 14 }])
    a = run(a, ['analysis_ply', { gameId: 7, runId: 3, ply: 32, total: 80, depth: 14 }])
    expect(a.analysis!.done).toBe(80)
    // BOARD-2 E1: paused while an interactive screen is open, then going on
    j = run(EMPTY, ['brilliant_progress', { done: 4, total: 9, paused: 'Review' }])
    expect(jobLines(j)[0].text).toBe('Brilliant checks paused while Review is open')
    j = run(j, ['brilliant_progress', { done: 4, total: 9 }])
    expect(jobLines(j)[0].text).toBe('Checking brilliant moves: 4 of 9 games')
    expect(fromSnapshot(EMPTY, snap({ brilliant: { done: 5, total: 9, paused: 'Play' } })).brilliant).toEqual({ done: 5, total: 9, paused: 'Play' })
  })
  it('the coach reading, and a puzzle download', () => {
    let j = run(EMPTY, ['coach_progress', { done: 10, total: 412 }])
    expect(jobLines(j)[0].text).toBe('The coach is reading your games: 10 of 412')
    j = run(j, ['coach_progress', { done: 412, total: 412, finished: true }])
    expect(j.coach).toBeNull()
    j = run(j, ['puzzle_import_progress', { kind: 'lichess', bytes: 120_000_000, totalBytes: 310_000_000, imported: 5, run: 2 }])
    expect(jobLines(j)[0]).toMatchObject({ text: 'Downloading puzzles: 120 of 310 MB', target: { route: 'puzzles' } })
    j = run(j, ['puzzle_import_done', { run: 2 }])
    expect(j.puzzles).toBeNull()
    expect(fromSnapshot(j, snap({ puzzles: { running: true, run: 2, kind: 'lichess', progress: null } })).puzzles).toBeNull()
  })
  it('lists the jobs most specific first', () => {
    const j = run(
      EMPTY,
      ['coach_progress', { done: 1, total: 3 }],
      ['sync_progress', { phase: 'fetching', done: 0, total: 0, run: 1 }],
      ['analysis_ply', { gameId: 2, runId: 9, depth: 24, ply: 1, total: 50 }],
    )
    expect(jobLines(j).map((l) => l.key)).toEqual(['analysis', 'sync', 'coach'])
  })
})

import { applyEvent as _apply, jobLines as _lines, EMPTY as _EMPTY, bookText } from './jobsModel'
describe('a book switch in the activity line (BOARD-1 C11)', () => {
  it('its relabel reads "Updating move labels", with a bar when the total is known', () => {
    let j = _apply(_EMPTY, 'book_progress', { id: 'elite-10', phase: 'relabel', done: 120, total: 3722 })
    const l = _lines(j).find((x) => x.key === 'book')!
    expect(l.text).toBe('Updating move labels: 120 of 3,722 games')
    expect(l.fraction).toBeCloseTo(120 / 3722)
    expect(l.target).toEqual({ route: 'settings' })
    expect(bookText({ id: 'x', phase: 'backup', done: 0, total: 0 })).toBe('Updating move labels: backing up first…')
    expect(_lines(_apply(j, 'book_progress', { id: 'x', phase: 'backup', done: 0, total: 0 })).find((x) => x.key === 'book')!.fraction).toBeNull()
    j = _apply(j, 'book_done', {})
    expect(_lines(j).find((x) => x.key === 'book')).toBeUndefined()
  })
})

import { maiaText } from './jobsModel'
describe('a Maia model download in the activity line (MAIA-1B D)', () => {
  it('shows MB of MB with a bar, and goes when the download ends', () => {
    let j = _apply(_EMPTY, 'maia_progress', { id: '23m', done: 45_370_109, total: 90_740_218 })
    const l = _lines(j).find((x) => x.key === 'maia')!
    expect(l.text).toBe('Downloading Maia (23M): 45 of 91 MB')
    expect(l.fraction).toBeCloseTo(0.5, 5)
    expect(l.target).toEqual({ route: 'settings' })
    expect(maiaText({ id: '79m', done: 0, total: 0 })).toBe('Downloading Maia (79M)…')
    j = _apply(j, 'maia_error', { id: '23m', message: 'x' })
    expect(_lines(j).find((x) => x.key === 'maia')).toBeUndefined()
    j = _apply(_apply(j, 'maia_progress', { id: '23m', done: 1, total: 2 }), 'maia_done', { id: '23m' })
    expect(j.maia).toBeNull()
  })
})

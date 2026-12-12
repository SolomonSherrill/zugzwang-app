import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  BACKUP_KIND,
  HINTS,
  backupDate,
  dismiss,
  hintFor,
  isNewInstall,
  readHints,
  sizeText,
  tourCards,
  tourProgressText,
} from './welcomeModel'
import { installAfterBackup } from '../updateFlow'

describe('the welcome (FIX-1 E1)', () => {
  it('shows on a new install only: no account, no games, never answered', () => {
    expect(isNewInstall({ hasAccount: false, games: 0, welcomed: false })).toBe(true)
    expect(isNewInstall({ hasAccount: true, games: 0, welcomed: false })).toBe(false)
    expect(isNewInstall({ hasAccount: false, games: 3, welcomed: false })).toBe(false)
    expect(isNewInstall({ hasAccount: false, games: 0, welcomed: true })).toBe(false)
  })
})

describe('the walkthrough (FIX-1 E2)', () => {
  it('has three or four cards: reports, the coach, openings where shown, playing', () => {
    expect(tourCards({ trainer: true, friends: true }).map((c) => c.id)).toEqual(['reports', 'coach', 'openings', 'play'])
    expect(tourCards({ trainer: false, friends: false }).map((c) => c.id)).toEqual(['reports', 'coach', 'play'])
    expect(tourCards({ trainer: true, friends: true })[3].text).toMatch(/Stockfish.*Humanlike.*friends/)
    expect(tourCards({ trainer: true, friends: false })[3].text).not.toMatch(/friends/)
    const coach = tourCards({ trainer: true, friends: true })[1].text
    for (const w of ['Focus', 'Practice', 'Spar']) expect(coach).toContain(w)
  })
  it("says the sync's progress", () => {
    expect(tourProgressText(null, ['chesscom'])).toBe('Bringing in your games from Chess.com…')
    expect(tourProgressText(null, ['chesscom', 'lichess'])).toBe('Bringing in your games…')
    expect(tourProgressText({ phase: 'fetching', source: 'lichess', done: 0, total: 0 }, [])).toBe('Bringing in your games from Lichess…')
    expect(tourProgressText({ phase: 'analyzing', done: 0, total: 0 }, [])).toBe('Analysing your games…')
    expect(tourProgressText({ phase: 'analyzing', done: 3, total: 1200 }, [])).toBe('Analysing 3 of 1,200 games')
    expect(tourProgressText({ phase: 'analyzing', done: 0, total: 1 }, [])).toBe('Analysing 0 of 1 game')
  })
})

describe('the one-time hints (FIX-1 E3)', () => {
  it('cover Coach, Openings, Analysis, Insights and Puzzles, each a line and one thing to try', () => {
    expect(Object.keys(HINTS).sort()).toEqual(['analysis', 'coach', 'insights', 'puzzles', 'trainer'])
    for (const h of Object.values(HINTS)) {
      expect(h.text.length).toBeGreaterThan(10)
      expect(h.tryText.length).toBeGreaterThan(5)
    }
  })
  it('show only when on, on a section that has one, until dismissed', () => {
    const on = { on: true, seen: [] }
    expect(hintFor('coach', { on: false, seen: [] })).toBeNull()
    expect(hintFor('home', on)).toBeNull()
    expect(hintFor('coach', on)?.route).toBe('coach')
    const after = dismiss(on, 'coach')
    expect(hintFor('coach', after)).toBeNull()
    expect(hintFor('puzzles', after)?.route).toBe('puzzles')
    expect(dismiss(after, 'coach')).toBe(after)
  })
  it('read what was stored, and nothing else', () => {
    expect(readHints(null)).toEqual({ on: false, seen: [] })
    expect(readHints('not json')).toEqual({ on: false, seen: [] })
    expect(readHints(JSON.stringify({ on: true, seen: ['coach', 'nowhere', 3] }))).toEqual({ on: true, seen: ['coach'] })
  })
})

describe('Settings → Backups words (FIX-1 E4)', () => {
  it('names each kind, the size, and reads the local time', () => {
    expect(BACKUP_KIND.update).toBe('before an update')
    expect(sizeText(324_325_376)).toBe('324 MB')
    expect(sizeText(1_250_000_000)).toBe('1.3 GB')
    expect(sizeText(4_096)).toBe('4 KB')
    const d = backupDate('2026-12-01T20:14:03')!
    expect([d.getFullYear(), d.getMonth(), d.getDate(), d.getHours(), d.getMinutes()]).toEqual([2026, 11, 1, 20, 14])
    expect(backupDate('yesterday')).toBeNull()
  })
})

describe('the backup before an update installs (FIX-1 E4, updateFlow.ts)', () => {
  it('backs up first, and installs only after the backup answered', async () => {
    const log: string[] = []
    const r = await installAfterBackup({
      backup: async () => void log.push('backup'),
      install: async () => void log.push('install'),
      phase: (p) => log.push(p),
    })
    expect(r).toBe('installing')
    expect(log).toEqual(['backing-up', 'backup', 'install'])
  })
  it('stops and says why when the backup fails; nothing is installed', async () => {
    const log: string[] = []
    const r = await installAfterBackup({
      backup: async () => {
        throw new Error('disk full')
      },
      install: async () => void log.push('install'),
      phase: (p, e) => log.push(e ? `${p}: ${e}` : p),
    })
    expect(r).toBe('backup-failed')
    expect(log).toEqual(['backing-up', 'backup-failed: disk full'])
  })
  // UpdateCheck runs only in a beta build with the updater plugin: that it goes through the flow, read from its source
  const src = readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), '..', 'UpdateCheck.svelte'), 'utf8')
  it('UpdateCheck installs through it, with the backup of kind update, and "Update anyway" goes straight to the download', () => {
    const install = src.slice(src.indexOf('async function install()'), src.indexOf('async function download()'))
    expect(install).toMatch(/installAfterBackup\(\{[\s\S]*backup: \(\) => api\.backupNow\('update'\)[\s\S]*install: download/)
    expect(install).not.toMatch(/downloadAndInstall/)
    // UPDATE-1 D: a failed required update's "Update anyway" reruns it without the backup; otherwise straight to the download
    expect(src).toMatch(/onanyway=\{phase === 'required-failed' \? \(\) => runRequiredUpdate\(true\) : download\}/)
    const notice = readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), '..', 'UpdateNotice.svelte'), 'utf8')
    expect(notice).toMatch(/onclick=\{onanyway\}>Update anyway</)
  })
  it("the website's walkthrough and hints are its own (WEB-1 E, the checker's round 8)", () => {
    const web = tourCards({ trainer: false, friends: false, web: true })
    expect(web.map((c) => c.route)).toEqual(['games', 'coach', 'puzzles'])
    expect(web.map((c) => c.text).join(' ')).not.toMatch(/Focus|Spar|Stockfish|analysed/)
    const on = { on: true, seen: [] }
    expect(hintFor('coach', on, true)?.text).toBe('Practice brings back the moments you missed in your reviewed games.')
    expect(hintFor('analysis', on, true)).toBeNull()
    expect(hintFor('coach', on, false)?.text).toBe('The coach reads your analysed games and picks what to work on.')
  })
})

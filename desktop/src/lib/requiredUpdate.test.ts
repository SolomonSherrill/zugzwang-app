/**
 * UPDATE-1 D (UPDATES.md U9, U16): the required update's order and its limits, apart from the updater plugin; the offer's line of
 * notes; the notices' lines from the rules file.
 */
import { describe, expect, it } from 'vitest'
import { CHECK_EVERY_MS, REQUIRED_DEFAULT_REASON, notesLine, runRequired, withLimit, withStall } from './requiredUpdate'
import { rulesLines } from './rulesState.svelte'
import type { RulesStatus } from './api'

function steps(over: Partial<Parameters<typeof runRequired>[0]> = {}) {
  const calls: string[] = []
  const phases: string[] = []
  const o: Parameters<typeof runRequired>[0] = {
    check: async () => (calls.push('check'), { version: '0.1.0-beta.38' }),
    backup: async () => calls.push('backup'),
    download: async (p) => {
      calls.push('download')
      p(5, 10)
      p(10, 10)
    },
    install: async () => void calls.push('install'),
    relaunch: async () => void calls.push('relaunch'),
    phase: (ph) => phases.push(ph),
    limits: { check: 200, backup: 200, stall: 200, install: 200 },
    ...over,
  }
  return { o, calls, phases }
}
const never = () => new Promise<never>(() => {})
type Opts = Parameters<typeof runRequired>[0]
const FAILS: Array<[string, Partial<Opts>, string]> = [
  ['check', { check: () => Promise.reject(new Error('offline')) }, 'could not reach its update server (offline)'],
  ['none', { check: async () => null }, 'No newer version'],
  ['backup', { backup: () => Promise.reject(new Error('disk full')) }, 'The backup before the update failed (disk full)'],
  ['download', { download: () => Promise.reject(new Error('reset')) }, 'The download of 0.1.0-beta.38 failed (reset)'],
  ['install', { install: () => Promise.reject(new Error('denied')) }, 'Installing 0.1.0-beta.38 failed (denied)'],
]
const HANGS: Array<[string, Partial<Opts>, string]> = [
  ['check', { check: never }, 'the update check took longer than'],
  ['backup', { backup: never }, 'the backup took longer than'],
  ['download', { download: never }, 'the download stopped moving for'],
  ['install', { install: never }, 'the install took longer than'],
]

describe('the required update (U9)', () => {
  it('backs up, downloads, installs and restarts, in that order', async () => {
    const { o, calls, phases } = steps()
    expect(await runRequired(o)).toEqual({ ok: true })
    expect(calls).toEqual(['check', 'backup', 'download', 'install', 'relaunch'])
    expect(phases).toEqual(['checking', 'backing-up', 'downloading', 'downloading', 'downloading', 'installing', 'restarting'])
  })

  it('skips the backup only when told to (Update anyway after a failed backup)', async () => {
    const { o, calls } = steps({ skipBackup: true })
    await runRequired(o)
    expect(calls).toEqual(['check', 'download', 'install', 'relaunch'])
  })

  it.each(FAILS)('a failed %s stops there and says why', async (step, over, why) => {
    const { o, calls } = steps(over)
    const r = await runRequired(o)
    expect(r.ok).toBe(false)
    expect(r.step).toBe(step)
    expect(r.reason).toContain(why)
    expect(calls).not.toContain('relaunch')
  })

  it.each(HANGS)('a %s that never answers is given up on at its limit', async (step, over, why) => {
    const { o } = steps(over)
    const t0 = Date.now()
    const r = await runRequired(o)
    expect(Date.now() - t0).toBeLessThan(1500)
    expect(r).toMatchObject({ ok: false, step })
    expect(r.reason).toContain(why)
  })

  it('a download that keeps moving is not cut off by the stall limit', async () => {
    const r = await withStall(async (tick) => {
      for (let i = 0; i < 6; i++) {
        await new Promise((ok) => setTimeout(ok, 40))
        tick()
      }
    }, 100)
    expect(r).toBeUndefined()
  })

  it('withLimit passes a value through and a rejection on', async () => {
    expect(await withLimit(Promise.resolve(3), 100, 'x')).toBe(3)
    await expect(withLimit(Promise.reject(new Error('no')), 100, 'x')).rejects.toThrow('no')
  })

  it('says why in words when the file gives no banner', () => {
    expect(REQUIRED_DEFAULT_REASON).toMatch(/backed up first/)
  })
})

describe('the offer and the checks (U16)', () => {
  it('reads the first lines of the notes as one plain line', () => {
    expect(notesLine("## What's new\n- **Sync** can pause one site.\n- Old versions update by themselves.\n- Third.")).toBe(
      'Sync can pause one site. Old versions update by themselves.',
    )
    expect(notesLine('See [the notes](https://example.org) now.')).toBe('See the notes now.')
    expect(notesLine('Sync no longer adds copies. Chess.com changed its links.\nCopies are removed. Nothing is lost.')).toBe(
      'Sync no longer adds copies. Copies are removed.',
    )
    expect(notesLine('x'.repeat(300)).length).toBe(200)
    expect(notesLine(undefined)).toBe('')
  })

  it('checks again every 4 hours', () => {
    expect(CHECK_EVERY_MS).toBe(4 * 60 * 60 * 1000)
  })
})

describe("the rules file's lines (U7)", () => {
  const status = (over: Partial<RulesStatus> = {}): RulesStatus => ({
    serial: 6, source: 'kept', key: 'current', issued: '', expires: '', fetch: '', banner: null, minVersion: null, offer: null,
    withdrawn: [], version: '0.1.0-beta.38', beta: true, belowMinimum: false,
    sites: { chesscom: { sync: true, message: '' }, lichess: { sync: true, message: '' } },
    ...over,
  })
  it('shows the banner, and an off message only for a site the user syncs', () => {
    const s = status({ banner: 'B', sites: { chesscom: { sync: false, message: 'C off' }, lichess: { sync: false, message: 'L off' } } })
    expect(rulesLines(s, { chesscom: 'me', lichess: '' }, [])).toEqual(['B', 'C off'])
    expect(rulesLines(s, { chesscom: 'me', lichess: 'me' }, ['B'])).toEqual(['C off', 'L off'])
    expect(rulesLines(null, { chesscom: 'me', lichess: '' }, [])).toEqual([])
    expect(rulesLines(status(), { chesscom: 'me', lichess: 'me' }, [])).toEqual([])
  })
})

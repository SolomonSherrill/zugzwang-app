/**
 * FIX-1 F8 (owner, 2026-12-02: "move sounds happen after a piece reaches a square instead of as soon as the move is
 * played", in the coach's games). The harness did not reproduce the symptom (review/scratch/fix1/f8_sound.out): this test
 * holds what was measured and the fix's mechanism, not the owner's case itself. For the user's move and the bot's,
 * against Stockfish, Humanlike (Maia) and Spar's coach (Maia), with the fake engine's reply after 30 ms (Maia's
 * near-instant reply) and 1500 ms (a fixed stand-in for C3's human move time, which the sidecar computes): the sound is
 * called no later than one frame after the piece starts moving and before it lands; its buffer is started in the same task
 * on a running context (not a media element: the one late sound measured, WebKit, 174 ms after play() against a 224 ms
 * travel); the game holds the sound output open while it is on and lets it go when it ends. An output that stops while the
 * bot thinks (the fix's hypothesis for the real app) cannot be produced in a headless browser and is not exercised. Timed
 * with harness/soundTiming.ts. Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit; skipped without the
 * private fixtures.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { instrumentSound, pairSounds, serveSounds, takeEvents, type Ev } from '../../../harness/soundTiming'
import { createServer, type ViteDevServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..', '..')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json'))

function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = netServer()
    s.once('error', fail)
    s.listen(0, '127.0.0.1', () => {
      const p = (s.address() as { port: number }).port
      s.close(() => ok(p))
    })
  })
}
let server: ViteDevServer | null = null
let browser: Browser | null = null
let base = ''

async function click(p: Page, sq: string) {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const white = (await p.locator('.cg-wrap.orientation-white:visible').count()) > 0
  const f = sq.charCodeAt(0) - 97
  const r = Number(sq[1]) - 1
  const s = box.width / 8
  await p.mouse.click(box.x + ((white ? f : 7 - f) + 0.5) * s, box.y + ((white ? 7 - r : r) + 0.5) * s)
}
const held = (p: Page) => p.evaluate(() => (window as unknown as { __soundHeld?: boolean }).__soundHeld ?? false)

const SCEN = [
  { name: 'Play against Stockfish', url: '/?screen=play', start: async (p: Page) => {
    await p.getByRole('button', { name: /^Start the game/ }).click()
  } },
  { name: 'Play against Humanlike (Maia)', url: '/?screen=play&maia=installed', start: async (p: Page) => {
    const setup = p.locator('aside[aria-label="New game"]')
    await setup.getByRole('radio', { name: 'Humanlike' }).click()
    await setup.getByTestId('humanlike-strength').filter({ hasText: /≈|Maia/ }).waitFor()
    await setup.getByRole('button', { name: /^Start the game/ }).click()
  } },
  { name: "Spar's coach (Maia)", url: '/?screen=coach&maia=installed&spar=games', start: async (p: Page) => {
    await p.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor({ timeout: 15_000 })
    await p.locator('[data-testid="spar"]').getByRole('button', { name: /^Start a game/ }).click()
  } },
]

/** One move's sound against its piece: called by one frame after the piece starts (16 ms) and before it lands, its buffer
 *  started at once (5 ms) on a running context. */
function holds(ev: Ev[], who: string) {
  const ps = pairSounds(ev)
  expect(ps.length, `${who}: a move sound`).toBeGreaterThan(0)
  for (const x of ps) {
    const at = `${who} (${x.sound}, ${x.piece})`
    expect(x.fromStart, `${at}: a piece moved with the sound`).not.toBeNull()
    expect(x.fromStart!, `${at}: the sound's call from the piece's start, ms`).toBeLessThanOrEqual(16)
    expect(x.afterLanding, `${at}: the sound after the piece landed`).toBe(false)
    expect(x.audio?.k, `${at}: the audio path`).toBe('bufStart')
    expect(x.audio!.after, `${at}: the buffer started after the call, ms`).toBeLessThanOrEqual(5)
    expect(x.audio!.e ?? '', `${at}: the context and the hold`).toMatch(/^running held /)
    expect(x.rest.filter((r) => r.k === 'elPlay'), `${at}: a media element played`).toEqual([])
  }
}

describe.skipIf(!ready)(`a move's sound starts with its piece (FIX-1 F8) [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({
      configFile: resolve(desktop, 'vite.harness.config.ts'),
      server: { port, strictPort: true, host: '127.0.0.1' },
      logLevel: 'silent',
    })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  for (const sc of SCEN) {
    for (const reply of [30, 1500]) {
      it(`${sc.name}, the reply after ${reply} ms: the user's move and the bot's`, async () => {
        const p = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
        await serveSounds(p, resolve(desktop, 'public'))
        await instrumentSound(p)
        await p.goto(base + sc.url + '&replyMs=' + reply)
        await sc.start(p)
        const game = p.locator('aside[aria-label="Game"]')
        await game.getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
        await expect.poll(() => held(p)).toBe(true)
        const white = (await p.locator('.cg-wrap.orientation-white:visible').count()) > 0
        if (!white) {
          // the bot's first move (it plays White)
          await expect.poll(async () => p.evaluate(() => (window as unknown as { __soundLog: string[] }).__soundLog.filter((s) => s !== 'start').length)).toBe(1)
          await p.waitForTimeout(400)
          holds(await takeEvents(p), 'the bot, move 1')
        }
        await takeEvents(p)
        const before = await p.evaluate(() => (window as unknown as { __soundLog: string[] }).__soundLog.length)
        const uci = white ? 'e2e4' : 'e7e5'
        await click(p, uci.slice(0, 2))
        await p.waitForTimeout(120)
        await click(p, uci.slice(2, 4))
        // the user's sound, then the bot's reply's
        await expect.poll(async () => p.evaluate(() => (window as unknown as { __soundLog: string[] }).__soundLog.length), { timeout: 15_000 }).toBe(before + 2)
        await p.waitForTimeout(400)
        const ev = await takeEvents(p)
        const sounds = ev.filter((e) => e.k === 'sound')
        // split at the bot's sound: the user's move's events before it, the bot's from it
        const split = sounds[1].t - 1
        holds(ev.filter((e) => e.t < split || (e.k !== 'sound' && e.t < sounds[0].t + 5)), `your ${uci}`)
        holds(ev.filter((e) => e.t >= split), 'the bot')
        await game.getByRole('button', { name: 'Resign' }).click()
        await game.getByRole('button', { name: /Resign|Confirm/ }).first().click().catch(() => {})
        await expect.poll(() => held(p)).toBe(false)
        await p.close()
      }, 60_000)
    }
  }
})

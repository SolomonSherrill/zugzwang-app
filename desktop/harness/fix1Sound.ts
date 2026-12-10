/**
 * FIX-1 F8 (owner, 2026-12-02): when a move's sound plays against the board's animation. In the browser harness (Chromium, or
 * WebKit with ZUGZWANG_HARNESS_BROWSER=webkit): every sound (the sound log, events.ts) and every piece animation's start and
 * end (chessground's "anim" class on the moving piece) with performance.now(), for the user's moves and the bot's, in Play
 * against Stockfish, Play against Humanlike (Maia) and Spar's coach (Maia), with the bot's reply after REPLY ms: near-instant
 * (30) and a person's time (2000, C3). Per move: the sound's time from the piece's start (+ after), and the piece's travel.
 *
 *   cd desktop && node harness/fix1Sound.ts [OUT]
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'
import { describe, instrumentSound as instrument, pairSounds, serveSounds, takeEvents, type Ev } from './soundTiming.ts'

const here = dirname(fileURLToPath(import.meta.url))
const OUT = process.argv[2]
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5321)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${port}`
const browser = await harnessBrowser.launch({ headless: true })
const lines: string[] = []
const say = (s: string) => { lines.push(s); console.log(s) }

async function click(p: Page, sq: string) {
  const box = (await p.locator('cg-board:visible').first().boundingBox())!
  const white = (await p.locator('.cg-wrap.orientation-white:visible').count()) > 0
  const f = sq.charCodeAt(0) - 97, r = Number(sq[1]) - 1, s = box.width / 8
  await p.mouse.click(box.x + ((white ? f : 7 - f) + 0.5) * s, box.y + ((white ? 7 - r : r) + 0.5) * s)
}
async function userMove(p: Page, uci: string) {
  await click(p, uci.slice(0, 2))
  await p.waitForTimeout(120)
  await click(p, uci.slice(2, 4))
}
const evs = takeEvents
const pair = (ev: Ev[], who: string) => describe(who, pairSounds(ev))
const PUBLIC = resolve(here, '..', 'public')

const SCEN = [
  { name: 'Play, Stockfish', url: '/?screen=play', start: async (p: Page) => { await p.getByRole('button', { name: /^Start the game/ }).click() } },
  { name: 'Play, Humanlike (Maia)', url: '/?screen=play&maia=installed', start: async (p: Page) => {
    const setup = p.locator('aside[aria-label="New game"]')
    await setup.getByRole('radio', { name: 'Humanlike' }).click()
    await setup.getByTestId('humanlike-strength').filter({ hasText: /≈|Maia/ }).waitFor()
    await setup.getByRole('button', { name: /^Start the game/ }).click()
  } },
  { name: 'Spar, the coach (Maia)', url: '/?screen=coach&maia=installed&spar=games', start: async (p: Page) => {
    await p.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor({ timeout: 15_000 })
    await p.locator('[data-testid="spar"]').getByRole('button', { name: /^Start a game/ }).click()
  } },
]
say(`# FIX-1 F8, ${new Date().toISOString().slice(0, 10)}, ${harnessBrowserName}: sounds against the board's animation (harness/fix1Sound.ts)`)
for (const reply of (process.env.F8_REPLIES ?? '30,2000,8000').split(',').map(Number)) {
  for (const sc of SCEN) {
    const p = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    // the harness serves the fixtures as its public folder: the app's own sound files are served from public/ here, so
    // the player decodes them ahead and plays buffers as in the app
    await serveSounds(p, PUBLIC)
    await instrument(p)
    await p.goto(base + sc.url + '&replyMs=' + reply)
    await sc.start(p)
    const game = p.locator('aside[aria-label="Game"]')
    await game.getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
    const white = (await p.locator('.cg-wrap.orientation-white:visible').count()) > 0
    say(`\n## ${sc.name}, the reply after ${reply} ms, you play ${white ? 'White' : 'Black'}`)
    if (!white) { await p.waitForTimeout(reply + 800); for (const l of pair(await evs(p), 'bot')) say('  ' + l) }
    for (const uci of white ? ['e2e4', 'g1f3'] : ['e7e5', 'g8f6']) {
      await evs(p)
      await userMove(p, uci)
      await p.waitForTimeout(400)
      for (const l of pair(await evs(p), 'you ' + uci)) say('  ' + l)
      await p.waitForTimeout(reply + 800)
      for (const l of pair(await evs(p), 'bot')) say('  ' + l)
    }
    await p.close()
  }
}
if (process.env.F8_SUSPEND !== '0') {
  // what a stopped output costs: the player's context suspended after the user's move, while the coach thinks (2000 ms)
  const p = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  await serveSounds(p, PUBLIC)
  await instrument(p)
  await p.goto(base + SCEN[2].url + '&replyMs=2000')
  await SCEN[2].start(p)
  await p.locator('aside[aria-label="Game"]').getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
  say('\n## Spar, the reply after 2000 ms, the audio context suspended while the coach thinks (as a stopped output would be)')
  await p.waitForTimeout(2800)
  for (const uci of ['e7e5', 'g8f6']) {
    await evs(p)
    await userMove(p, uci)
    await p.waitForTimeout(300)
    await p.evaluate(() => Promise.all(((window as unknown as { __ctxs?: AudioContext[] }).__ctxs ?? []).map((c) => c.suspend())))
    await evs(p)
    await p.waitForTimeout(2800)
    for (const l of pair(await evs(p), 'bot')) say('  ' + l)
  }
  await p.close()
}
if (OUT) { mkdirSync(dirname(OUT), { recursive: true }); writeFileSync(OUT, lines.join('\n') + '\n') }
await browser.close()
await server.close()
